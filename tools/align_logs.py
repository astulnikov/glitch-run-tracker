#!/usr/bin/env python3
"""Puts the recordings of several nodes on one timeline.

    python3 tools/align_logs.py PELVIS.GRL LEFT.GRL RIGHT.GRL --out alignment.json --csv-dir aligned/

Every node timestamps with its own clock, which starts at zero when the node is switched on and
runs slightly fast or slow. This tool finds, for each node, the offset and drift of its clock
against the first file given (the reference).

It relies on the nodes having been moved together at the start and at the end of the session:
hold all of them as one solid bundle and move it about for a few seconds after switching on, and
again before switching off. The tool looks for that shared movement in the first and last minutes
of each recording.

Only the strength of rotation and of acceleration is compared, never their direction, so it does
not matter how the nodes were turned against each other. It does matter that they moved as one
body: nodes rattling loose in a box rotate differently.

Nodes that cannot be held together, such as one fixed to a snowboard, can be matched by knocks
instead: a few sharp knocks or hard hops, felt by every node at the same moment. Each node's
sharp acceleration peaks are found, and the clock difference at which most of them coincide is
taken. With --method auto (the default) movement is tried first and knocks when it fails.

Only the Python standard library is used.
"""

import argparse
import bisect
import csv
import json
import math
import operator
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decode_log  # noqa: E402

COARSE_HZ = 10
MID_HZ = 100
FINE_HZ = 1000
# A match weaker than this is reported as unreliable.
MIN_SCORE = 0.5
# The score looks only at changes faster than this, in seconds. Two unrelated bursts of movement
# agree in their outline (still, busy, still) but not in their detail.
DETAIL_S = 0.5
# The score is taken over the stretch of this many seconds in which the nodes agree most, so
# that minutes of separate movement around a short shared shake do not count against it.
EVENT_S = 5.0
# Two crystal clocks cannot differ by more than this. A larger figure means a wrong match, or
# matches too close together for their small errors to cancel.
MAX_DRIFT = 100e-6
# How far one match can be off. Two real nodes held together and moved by hand matched to within
# about this in pieces of a few seconds; synthetic data does far better.
MATCH_ERROR_S = 0.003
# The search windows never cover more than this share of the reference recording, so a short
# test recording still has separate start and end windows.
WINDOW_SHARE = 0.4
# A knock: acceleration jumping at least this far above its level over the surrounding 50 ms.
KNOCK_G = 1.5
KNOCK_CONTEXT_S = 0.05
# Knocks closer together than this count as one.
KNOCK_GAP_S = 0.15
# Two nodes' knocks coincide if they are this close, once the clock difference is applied.
KNOCK_TOLERANCE_S = 0.006
# Fewer coinciding knocks than this is not a match.
MIN_KNOCKS = 3
# How far one knock match can be off: a fraction of the 2.3 ms between samples.
KNOCK_ERROR_S = 0.001


class AlignError(Exception):
    pass


class NodeLog:
    """One node's recording, with access to its movement strength over time."""

    def __init__(self, path):
        self.path = path
        log = decode_log.parse_file(path)
        if log.header is None:
            raise AlignError("%s: no valid header, not a node log" % path)
        self.header = log.header
        self.segments = decode_log.split_segments(log)
        if not self.segments:
            raise AlignError("%s: contains no samples" % path)
        self.device_id = log.header["device_id"]
        first, last = self.segments[0], self.segments[-1]
        self.start_s = first.time_of(first.first_index) / 1e6
        self.end_s = last.time_of(last.last_index) / 1e6

    def movement(self, from_s, to_s):
        """Sample times (seconds on this node's clock) between the two limits, with the strength
        of rotation (degrees/s) and of acceleration beyond gravity (g) at each."""
        gyro_scale = self.header["gyro_dps_per_lsb"]
        accel_scale = self.header["accel_g_per_lsb"]
        times, rotation, acceleration = [], [], []
        for segment in self.segments:
            for batch in segment.batches:
                if batch.count == 0:
                    continue
                first_s = segment.time_of(batch.first_index) / 1e6
                last_s = segment.time_of(batch.first_index + batch.count - 1) / 1e6
                if last_s < from_s or first_s > to_s:
                    continue
                values = batch.values
                for offset in range(batch.count):
                    t = segment.time_of(batch.first_index + offset) / 1e6
                    if t < from_s or t > to_s:
                        continue
                    gx, gy, gz, ax, ay, az = values[offset * 6:offset * 6 + 6]
                    times.append(t)
                    rotation.append(math.sqrt(gx * gx + gy * gy + gz * gz) * gyro_scale)
                    acceleration.append(abs(math.sqrt(ax * ax + ay * ay + az * az) * accel_scale - 1.0))
        return times, rotation, acceleration


def _to_grid(times, values, start_s, rate_hz, count):
    """Values resampled onto a uniform grid by linear interpolation, with their mean removed.
    Grid points outside the data are zero."""
    grid = [0.0] * count
    if len(times) < 2:
        return grid
    mean = sum(values) / len(values)
    step = 1.0 / rate_hz
    k = 0
    last = len(times) - 1
    first_point = max(0, int(math.ceil((times[0] - start_s) * rate_hz)))
    for i in range(first_point, count):
        t = start_s + i * step
        if t > times[last]:
            break
        while k < last - 1 and times[k + 1] < t:
            k += 1
        span = times[k + 1] - times[k]
        fraction = (t - times[k]) / span if span > 0 else 0.0
        grid[i] = values[k] + (values[k + 1] - values[k]) * fraction - mean
    return grid


def _to_bins(times, values, start_s, rate_hz, count):
    """Mean of the values in each grid cell, with the overall mean removed. Empty cells are zero."""
    sums = [0.0] * count
    hits = [0] * count
    if not values:
        return sums
    mean = sum(values) / len(values)
    for t, value in zip(times, values):
        i = int((t - start_s) * rate_hz)
        if 0 <= i < count:
            sums[i] += value
            hits[i] += 1
    return [sums[i] / hits[i] - mean if hits[i] else 0.0 for i in range(count)]


def _correlate(a, b, lags):
    """For each lag, the sum of a[i] * b[i - lag] over the overlapping part."""
    result = []
    length_a, length_b = len(a), len(b)
    for lag in lags:
        low = max(0, lag)
        high = min(length_a, length_b + lag)
        if high <= low:
            result.append(0.0)
        else:
            result.append(sum(map(operator.mul, a[low:high], b[low - lag:high - lag])))
    return result


def _energy(values):
    return math.sqrt(sum(v * v for v in values)) or 1.0


def _detail(values, width):
    """The values with their running mean over `width` points taken away."""
    count = len(values)
    sums = [0.0] * (count + 1)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        sums[i + 1] = total
    half = width // 2
    result = [0.0] * count
    for i in range(count):
        low = i - half if i > half else 0
        high = i + half + 1 if i + half + 1 < count else count
        result[i] = values[i] - (sums[high] - sums[low]) / (high - low)
    return result


class _Level:
    """Both nodes' movement on one grid rate, ready for comparing at different lags."""

    def __init__(self, ref_data, node_data, ref_start, node_start, ref_len_s, node_len_s, rate_hz, binned):
        resample = _to_bins if binned else _to_grid
        self.rate_hz = rate_hz
        self.shift_s = ref_start - node_start
        ref_count = int(ref_len_s * rate_hz) + 1
        node_count = int(node_len_s * rate_hz) + 1
        self.pairs = []
        for channel in (1, 2):  # rotation, then acceleration
            a = resample(ref_data[0], ref_data[channel], ref_start, rate_hz, ref_count)
            b = resample(node_data[0], node_data[channel], node_start, rate_hz, node_count)
            self.pairs.append((a, b, _energy(a) * _energy(b)))

    def lag_of(self, delta_s):
        return int(round((delta_s - self.shift_s) * self.rate_hz))

    def delta_of(self, lag):
        return lag / self.rate_hz + self.shift_s

    def scores(self, lags):
        """Agreement of the two nodes at each lag, averaged over rotation and acceleration."""
        total = [0.0] * len(lags)
        for a, b, norm in self.pairs:
            for i, value in enumerate(_correlate(a, b, lags)):
                total[i] += value / norm
        return [value / len(self.pairs) for value in total]

    def detail_score(self, lag, from_s, to_s):
        """Agreement at one lag in the fast detail of the movement, between two moments counted
        from the start of the reference window. Close to 1 for nodes moved as one, close to 0 for
        unrelated movement."""
        width = int(DETAIL_S * self.rate_hz)
        total = 0.0
        for a, b, _ in self.pairs:
            low = max(0, lag, int(from_s * self.rate_hz))
            high = min(len(a), len(b) + lag, int(to_s * self.rate_hz))
            if high - low <= width:
                return 0.0
            part_a = _detail(a[low:high], width)
            part_b = _detail(b[low - lag:high - lag], width)
            total += sum(map(operator.mul, part_a, part_b)) / (_energy(part_a) * _energy(part_b))
        return total / len(self.pairs)

    def strongest_stretch(self, lag, length_s):
        """The stretch of the given length in which the two nodes agree most at this lag.
        Returns its start and end in seconds from the start of the reference window."""
        a0, b0, _ = self.pairs[0]
        low = max(0, lag)
        high = min(len(a0), len(b0) + lag)
        if high <= low:
            return 0.0, 0.0
        sums = [0.0] * (high - low + 1)
        for a, b, norm in self.pairs:
            total = 0.0
            for k, product in enumerate(map(operator.mul, a[low:high], b[low - lag:high - lag])):
                total += product / norm
                sums[k + 1] += total
        width = min(int(length_s * self.rate_hz), high - low)
        best = max(range(high - low - width + 1), key=lambda k: sums[k + width] - sums[k])
        return (low + best) / self.rate_hz, (low + best + width) / self.rate_hz


def find_knocks(node, from_s, to_s, threshold_g=KNOCK_G):
    """Times (node clock, seconds) of sharp acceleration peaks, placed between samples by a
    parabola through each peak, with their height above the surroundings in g."""
    times, _, acceleration = node.movement(from_s, to_s)
    if len(times) < 10:
        return []
    context = max(2, int(KNOCK_CONTEXT_S / max(1e-6, (times[-1] - times[0]) / len(times))))
    sums = [0.0]
    for value in acceleration:
        sums.append(sums[-1] + value)
    knocks = []
    for k in range(1, len(times) - 1):
        value = acceleration[k]
        if value < acceleration[k - 1] or value < acceleration[k + 1]:
            continue
        low, high = max(0, k - context), min(len(times), k + context + 1)
        # The level around the peak, leaving the peak and its neighbours out.
        around = (sums[high] - sums[low] - (sums[k + 2] - sums[k - 1])) / max(1, high - low - 3)
        height = value - around
        if height < threshold_g:
            continue
        left, right = acceleration[k - 1], acceleration[k + 1]
        curve = left - 2 * value + right
        shift = 0.5 * (left - right) / curve if curve < 0 else 0.0
        t = times[k] + shift * (times[k + 1] - times[k - 1]) / 2
        if knocks and t - knocks[-1][0] < KNOCK_GAP_S:
            if height > knocks[-1][1]:
                knocks[-1] = (t, height)
            continue
        knocks.append((t, height))
    return knocks


def match_knocks(ref, node, ref_window, node_window, delta_low, delta_high, threshold_g=KNOCK_G):
    """Finds the clock difference (reference time minus node time) at which most of the two
    nodes' knocks coincide. Returns the same fields as match_event, plus the knock count; the
    score is the share of the node's knocks that found a partner."""
    ref_knocks = [t for t, _ in find_knocks(ref, ref_window[0], ref_window[1], threshold_g)]
    node_knocks = [t for t, _ in find_knocks(node, node_window[0], node_window[1], threshold_g)]
    best = None
    if ref_knocks and node_knocks:
        candidates = sorted({round(r - n, 4) for r in ref_knocks for n in node_knocks
                             if delta_low <= r - n <= delta_high})
        for delta in candidates:
            pairs = []
            for n in node_knocks:
                k = bisect.bisect_left(ref_knocks, n + delta - KNOCK_TOLERANCE_S)
                if k < len(ref_knocks) and abs(ref_knocks[k] - (n + delta)) <= KNOCK_TOLERANCE_S:
                    pairs.append((ref_knocks[k], n))
            if len(pairs) < MIN_KNOCKS:
                continue
            differences = sorted(r - n for r, n in pairs)
            middle = differences[len(differences) // 2]
            spread = max(abs(d - middle) for d in differences)
            if best is None or len(pairs) > len(best[1]) or (len(pairs) == len(best[1]) and spread < best[2]):
                best = (middle, pairs, spread)
    if best is None:
        return {"delta_s": 0.0, "score": 0.0, "ref_time_s": ref_window[0], "node_time_s": node_window[0],
                "method": "knocks", "knocks": 0, "error_s": KNOCK_ERROR_S}
    delta, pairs, spread = best
    # Knocks in the overlap that could have found a partner.
    overlap = [n for n in node_knocks if ref_window[0] <= n + delta <= ref_window[1]]
    ref_time = sum(r for r, _ in pairs) / len(pairs)
    return {
        "delta_s": delta,
        "score": len(pairs) / max(len(pairs), len(overlap)),
        "ref_time_s": ref_time,
        "node_time_s": ref_time - delta,
        "method": "knocks",
        "knocks": len(pairs),
        "spread_ms": round(spread * 1e3, 2),
        "error_s": KNOCK_ERROR_S,
    }


def _match(method, ref, node, ref_window, node_window, delta_low, delta_high, knock_g):
    """One match by the chosen method; with "auto", by movement and else by knocks."""
    if method in ("movement", "auto"):
        try:
            movement = match_event(ref, node, ref_window, node_window, delta_low, delta_high)
        except AlignError:
            movement = None
        if method == "movement":
            if movement is None:
                raise AlignError("not enough samples in the search window")
            return movement
        if movement is not None and movement["score"] >= MIN_SCORE:
            return movement
    knocks = match_knocks(ref, node, ref_window, node_window, delta_low, delta_high, knock_g)
    if method == "knocks" or knocks["knocks"] >= MIN_KNOCKS or movement is None:
        return knocks
    return movement


def match_event(ref, node, ref_window, node_window, delta_low, delta_high):
    """Finds the clock difference (reference time minus node time, in seconds) at which the two
    nodes' movement agrees best, searching between the two given limits.

    Returns a dict with the difference, a score between 0 and 1, and where the shared movement
    sits on each clock.
    """
    ref_data = ref.movement(*ref_window)
    node_data = node.movement(*node_window)
    if len(ref_data[0]) < 10 or len(node_data[0]) < 10:
        raise AlignError("not enough samples in the search window")
    ref_start, node_start = ref_window[0], node_window[0]
    ref_len = ref_window[1] - ref_window[0]
    node_len = node_window[1] - node_window[0]

    def level(rate_hz, binned):
        return _Level(ref_data, node_data, ref_start, node_start, ref_len, node_len, rate_hz, binned)

    def best(lvl, low_s, high_s):
        lags = list(range(lvl.lag_of(low_s), lvl.lag_of(high_s) + 1))
        scores = lvl.scores(lags)
        peak = max(range(len(lags)), key=scores.__getitem__)
        return lags, scores, peak

    # Coarse to fine: each level narrows the search for the next one.
    coarse = level(COARSE_HZ, True)
    lags, scores, peak = best(coarse, delta_low, delta_high)
    delta = coarse.delta_of(lags[peak])

    mid = level(MID_HZ, True)
    lags, scores, peak = best(mid, delta - 2.0 / COARSE_HZ, delta + 2.0 / COARSE_HZ)
    delta = mid.delta_of(lags[peak])
    event_from, event_to = mid.strongest_stretch(lags[peak], EVENT_S)
    centre_ref = ref_start + (event_from + event_to) / 2

    fine = level(FINE_HZ, False)
    lags, scores, peak = best(fine, delta - 2.0 / MID_HZ, delta + 2.0 / MID_HZ)
    delta = fine.delta_of(lags[peak])
    if 0 < peak < len(lags) - 1:
        # A parabola through the peak and its neighbours places it between grid points.
        left, top, right = scores[peak - 1], scores[peak], scores[peak + 1]
        curve = left - 2 * top + right
        if curve < 0:
            delta += 0.5 * (left - right) / curve / FINE_HZ
    return {
        "delta_s": delta,
        "score": fine.detail_score(lags[peak], event_from, event_to),
        "ref_time_s": centre_ref,
        "node_time_s": centre_ref - delta,
        "method": "movement",
        "error_s": MATCH_ERROR_S,
    }


def align_pair(ref, node, window_s, method="auto", knock_g=KNOCK_G):
    """Clock offset and drift of `node` against `ref`, from the shared movement or knocks at
    both ends."""
    window_s = min(window_s, WINDOW_SHARE * (ref.end_s - ref.start_s))
    start_ref = (ref.start_s, min(ref.end_s, ref.start_s + window_s))
    start_node = (node.start_s, min(node.end_s, node.start_s + window_s))
    # The nodes were switched on at unknown moments, so at the start every difference that
    # lets the two windows overlap is tried.
    start = _match(method, ref, node, start_ref, start_node,
                   start_ref[0] - start_node[1], start_ref[1] - start_node[0], knock_g)

    end = None
    end_ref = (max(ref.start_s, ref.end_s - window_s), ref.end_s)
    if end_ref[0] > start_ref[0] + 1.0:
        # By the end the clocks can only have drifted apart a little from the first match.
        margin = 2.0 + 3 * MAX_DRIFT * (ref.end_s - ref.start_s)
        prior = start["delta_s"]
        end_node = (max(node.start_s, end_ref[0] - prior - margin), min(node.end_s, end_ref[1] - prior + margin))
        if end_node[1] - end_node[0] > 1.0:
            end = _match(method, ref, node, end_ref, end_node, prior - margin, prior + margin, knock_g)

    result = {"start": start, "end": end, "warnings": [], "window_s": window_s}
    if start["score"] < MIN_SCORE:
        result["warnings"].append("weak match at the start (score %.2f): were the nodes moved together, "
                                  "or knocked together, within the first %d s?" % (start["score"], window_s))
    usable_end = end is not None and end["node_time_s"] - start["node_time_s"] > 10.0
    if usable_end and end["score"] < MIN_SCORE:
        result["warnings"].append("weak match at the end (score %.2f)" % end["score"])
    if usable_end:
        apart = end["node_time_s"] - start["node_time_s"]
        drift = (end["delta_s"] - start["delta_s"]) / apart
        result["apart_s"] = apart
        result["drift_uncertainty"] = (start["error_s"] + end["error_s"]) / apart
        if abs(drift) > MAX_DRIFT:
            result["warnings"].append(
                "clock drift of %+.0f ppm is more than these clocks can differ: the matches are too "
                "close together, or one is wrong. Drift taken as zero; the offset comes from the "
                "first match" % (drift * 1e6))
            drift = 0.0
    else:
        drift = 0.0
        result["warnings"].append("no second shared movement found far enough from the first: "
                                  "clock drift is not measured and taken as zero")
    result["drift"] = drift
    # Reference time = node time * (1 + drift) + offset.
    result["offset_s"] = start["delta_s"] - drift * start["node_time_s"]
    return result


def to_reference_time(alignment, node_time_s):
    return node_time_s * (1.0 + alignment["drift"]) + alignment["offset_s"]


def write_aligned_csv(node, alignment, path):
    accel_scale = node.header["accel_g_per_lsb"]
    gyro_scale = node.header["gyro_dps_per_lsb"]
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["t_common_us", "t_node_us", "segment", "set_index",
                         "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps"])
        for number, segment in enumerate(node.segments, start=1):
            for index, time_us, gx, gy, gz, ax, ay, az in segment.samples():
                common_us = to_reference_time(alignment, time_us / 1e6) * 1e6
                writer.writerow(["%.1f" % common_us, "%.1f" % time_us, number, index,
                                 "%.5f" % (ax * accel_scale), "%.5f" % (ay * accel_scale), "%.5f" % (az * accel_scale),
                                 "%.4f" % (gx * gyro_scale), "%.4f" % (gy * gyro_scale), "%.4f" % (gz * gyro_scale)])


def align_files(paths, window_s, method="auto", knock_g=KNOCK_G):
    """Aligns every file to the first one. Returns (nodes, alignments), in the order given."""
    nodes = [NodeLog(path) for path in paths]
    reference = nodes[0]
    alignments = [{"offset_s": 0.0, "drift": 0.0, "start": None, "end": None, "warnings": []}]
    for node in nodes[1:]:
        alignments.append(align_pair(reference, node, window_s, method, knock_g))
    return nodes, alignments


def main(argv=None):
    parser = argparse.ArgumentParser(description="Put several nodes' recordings on one timeline.")
    parser.add_argument("logs", nargs="+", help="one .GRL file per node; the first is the reference")
    parser.add_argument("--window", type=float, default=300.0,
                        help="how many seconds at each end of a recording to search for the "
                             "shared movement (default 300)")
    parser.add_argument("--method", choices=("auto", "movement", "knocks"), default="auto",
                        help="match shared movement, shared knocks, or movement and else knocks "
                             "(default auto)")
    parser.add_argument("--knock-g", type=float, default=KNOCK_G,
                        help="how sharp a knock must be, in g above its surroundings (default %.1f)" % KNOCK_G)
    parser.add_argument("--out", help="write the result to this JSON file")
    parser.add_argument("--csv-dir", help="write one CSV per node here, with a common time column")
    args = parser.parse_args(argv)
    if len(args.logs) < 2:
        parser.error("give at least two recordings")

    try:
        nodes, alignments = align_files(args.logs, args.window, args.method, args.knock_g)
    except AlignError as error:
        print("error: %s" % error, file=sys.stderr)
        return 2

    reference = nodes[0]
    print("reference: %s (device %s, %.1f s)" %
          (os.path.basename(reference.path), reference.device_id, reference.end_s - reference.start_s))
    print("common time = node time x (1 + drift) + offset")
    weak = False
    for node, alignment in zip(nodes[1:], alignments[1:]):
        end = alignment["end"]
        print("%s (device %s, %.1f s)" %
              (os.path.basename(node.path), node.device_id, node.end_s - node.start_s))
        print("  offset %+.4f s   drift %+.1f ppm" % (alignment["offset_s"], alignment["drift"] * 1e6))
        for name, match in (("start", alignment["start"]), ("end", end)):
            if match is None:
                continue
            how = ("%d knocks within %.1f ms" % (match["knocks"], match.get("spread_ms", 0.0))
                   if match["method"] == "knocks" else "movement")
            print("  %-5s match: %s, score %.2f, at %.1f s on this node's clock" %
                  (name, how, match["score"], match["node_time_s"]))
        if "apart_s" in alignment:
            # A few milliseconds of error in each match, spread over the time between them.
            print("  matches are %.0f s apart: drift is known to about +-%.0f ppm" %
                  (alignment["apart_s"], alignment["drift_uncertainty"] * 1e6))
        for warning in alignment["warnings"]:
            weak = True
            print("  WARNING: %s" % warning)

    if args.out:
        document = {
            "reference": {"file": os.path.basename(reference.path), "device_id": reference.device_id},
            "model": "common_time_s = node_time_s * (1 + drift) + offset_s",
            "nodes": [
                {"file": os.path.basename(node.path), "device_id": node.device_id,
                 "offset_s": alignment["offset_s"], "drift": alignment["drift"],
                 "start": alignment["start"], "end": alignment["end"], "warnings": alignment["warnings"]}
                for node, alignment in zip(nodes, alignments)
            ],
        }
        with open(args.out, "w") as handle:
            json.dump(document, handle, indent=2)
        print("wrote %s" % args.out)
    if args.csv_dir:
        os.makedirs(args.csv_dir, exist_ok=True)
        for node, alignment in zip(nodes, alignments):
            name = os.path.splitext(os.path.basename(node.path))[0] + "_" + node.device_id[-6:] + ".csv"
            write_aligned_csv(node, alignment, os.path.join(args.csv_dir, name))
        print("wrote %d CSV files to %s" % (len(nodes), args.csv_dir))
    return 1 if weak else 0


if __name__ == "__main__":
    sys.exit(main())
