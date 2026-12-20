#!/usr/bin/env python3
"""Builds a 3D viewer of several nodes' movement on one timeline.

    python3 tools/make_viewer.py NODE1.GRL NODE2.GRL --still OLDER1.GRL --still OLDER2.GRL --out viewer/

Writes viewer/index.html and viewer/data.json. Open index.html through a web server (for example
`python3 -m http.server` in that folder), since browsers do not let a page read files beside it
when opened straight from disk.

Steps:
1. align_logs puts the recordings on one timeline, the first being the reference.
2. Each node's resting gyroscope offset is taken from the stillest few seconds of its own
   recording, or of a --still recording from the same node if that is stiller.
3. orientation.track gives each node's orientation over time.
4. While the nodes were held together, their gyroscopes saw the same rotation in different axes.
   The rotation that best matches them gives each node's mounting relative to the reference, and
   the headings are matched in the middle of that stretch. Every node is then shown in the
   reference node's axes, so nodes that move as one look identical. Each node is fitted over the
   stretch its own clock match came from.
5. The held-together stretch shaded in the viewer is where every node stays close to the
   reference's orientation.
"""

import argparse
import bisect
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import align_logs  # noqa: E402
import orientation as orient  # noqa: E402

FRAME_HZ = 50
FIT_HZ = 200
SHARED_HALF_S = 2.5  # the shared stretch each match stands for: its strongest 5 seconds
# Around the first match, the nodes count as held together while their orientations, averaged
# over a second, stay closer than this.
TOGETHER_DEG = 15.0
# Nodes count as moving together in a second when their mean rotation speeds agree this closely
# (as a share of the reference's, or of STILL_DPS when nearly still).
SPEED_MATCH = 0.3
STILL_DPS = 20.0


def nearest(times, t):
    k = bisect.bisect_left(times, t)
    if k <= 0:
        return 0
    if k >= len(times):
        return len(times) - 1
    return k if times[k] - t < t - times[k - 1] else k - 1


def fit_mounting(track, reference, window):
    """Fits the rotation from `track`'s axes to the reference's over `window` (reference time)
    and matches its heading in the middle; sets track["q"] and track["heading"]."""
    fit_times = [window[0] + k / FIT_HZ for k in range(int((window[1] - window[0]) * FIT_HZ))]
    pairs = []
    for t in fit_times:
        a = track["gyro"][nearest(track["times"], t)]
        b = reference["gyro"][nearest(reference["times"], t)]
        a = [a[i] - track["bias"][i] for i in range(3)]
        b = [b[i] - reference["bias"][i] for i in range(3)]
        pairs.append((a, b))
    r = orient.rotation_between(pairs)
    # How well one fixed rotation explains both gyroscopes: the typical angle between them.
    weights = errors = 0.0
    for a, b in pairs:
        ra = orient.qrotate(r, a)
        na, nb = math.sqrt(sum(c * c for c in ra)), math.sqrt(sum(c * c for c in b))
        if na > 30 and nb > 30:
            cos = sum(x * y for x, y in zip(ra, b)) / (na * nb)
            errors += math.degrees(math.acos(max(-1.0, min(1.0, cos)))) * nb
            weights += nb
    # Shown in the reference node's axes; then the heading matched mid-stretch.
    q_in_ref_axes = [orient.qmul(q, orient.qconj(r)) for q in track["raw_q"]]
    middle = (window[0] + window[1]) / 2
    q_ref = reference["raw_q"][nearest(reference["times"], middle)]
    q_mid = q_in_ref_axes[nearest(track["times"], middle)]
    heading = orient.yaw_only(orient.qmul(q_ref, orient.qconj(q_mid)))
    track["heading"] = heading
    track["q"] = [orient.qmul(heading, q) for q in q_in_ref_axes]
    return {"rotation": r, "fit_deg": errors / weights if weights else float("nan"),
            "seconds": window[1] - window[0]}


def speed_together(tracks, first, last, centre_s):
    """The run of whole seconds around `centre_s` (reference time) in which every node's mean
    rotation speed is within SPEED_MATCH of the reference's, or all of them are nearly still."""
    def mean_speed(track, t0):
        lo, hi = nearest(track["times"], t0), nearest(track["times"], t0 + 1.0)
        part = track["gyro"][lo:max(lo + 1, hi)]
        return sum(math.sqrt(sum((g[i] - track["bias"][i]) ** 2 for i in range(3))) for g in part) / len(part)
    seconds = int(last - first)
    agree = []
    for k in range(seconds):
        speeds = [mean_speed(track, first + k) for track in tracks]
        scale = max(speeds[0], STILL_DPS)
        agree.append(all(abs(v - speeds[0]) <= SPEED_MATCH * scale for v in speeds[1:]))
    centre = max(0, min(seconds - 1, int(centre_s - first)))
    if not agree or not agree[centre]:
        return (centre_s - SHARED_HALF_S, centre_s + SHARED_HALF_S)
    low = high = centre
    while low > 0 and agree[low - 1]:
        low -= 1
    while high < seconds - 1 and agree[high + 1]:
        high += 1
    return (first + low, first + high + 1)


def held_together(tracks, first, last, centre_s):
    """The stretch around `centre_s` (reference time) in which every node's orientation, averaged
    over a second, stays within TOGETHER_DEG of the reference's."""
    frames = int((last - first) * FRAME_HZ)
    worst = []
    for f in range(frames):
        t = first + f / FRAME_HZ
        q0 = tracks[0]["q"][nearest(tracks[0]["times"], t)]
        worst.append(max(orient.qangle_deg(q0, track["q"][nearest(track["times"], t)]) for track in tracks[1:]))
    half = FRAME_HZ // 2
    smooth = [sum(worst[max(0, f - half):f + half + 1]) / len(worst[max(0, f - half):f + half + 1])
              for f in range(frames)]
    low = high = max(0, min(frames - 1, int((centre_s - first) * FRAME_HZ)))
    while low > 0 and smooth[low - 1] < TOGETHER_DEG:
        low -= 1
    while high < frames - 1 and smooth[high + 1] < TOGETHER_DEG:
        high += 1
    return (first + low / FRAME_HZ, first + high / FRAME_HZ)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build a 3D viewer of aligned node recordings.")
    parser.add_argument("logs", nargs="+", help="one .GRL file per node; the first is the reference")
    parser.add_argument("--still", action="append", default=[],
                        help="another recording from one of the nodes that holds a still stretch, "
                             "for that node's resting gyroscope offset; may be repeated")
    parser.add_argument("--window", type=float, default=300.0, help="passed to align_logs")
    parser.add_argument("--out", required=True, help="folder to write index.html and data.json to")
    args = parser.parse_args(argv)
    if len(args.logs) < 2:
        parser.error("give at least two recordings")

    nodes, alignments = align_logs.align_files(args.logs, args.window)
    for node, alignment in zip(nodes[1:], alignments[1:]):
        for warning in alignment["warnings"]:
            print("%s: %s" % (os.path.basename(node.path), warning))

    still_by_device = {}
    for path in args.still:
        header, samples = orient.read_samples(path)
        bias, spread = orient.stillest_bias(samples)
        device = header["device_id"]
        if device not in still_by_device or spread < still_by_device[device][1]:
            still_by_device[device] = (bias, spread, os.path.basename(path))

    tracks = []
    for node, alignment in zip(nodes, alignments):
        header, samples = orient.read_samples(node.path)
        bias, spread = orient.stillest_bias(samples)
        source = os.path.basename(node.path)
        if node.device_id in still_by_device and still_by_device[node.device_id][1] < spread:
            bias, spread, source = still_by_device[node.device_id]
        print("%s: resting gyroscope offset %.2f %.2f %.2f deg/s, from %s (movement there %.2f deg/s)" %
              ((node.device_id,) + tuple(bias) + (source, spread)))
        track = orient.track(samples, bias)
        times = [align_logs.to_reference_time(alignment, t) for t, _ in track]
        gyro = [s[1] for s in samples]
        tracks.append({"node": node, "times": times, "q": [q for _, q in track], "gyro": gyro,
                       "bias": bias, "bias_from": source, "acc": [s[2] for s in samples],
                       "heading": (1.0, 0.0, 0.0, 0.0)})

    # First fit: each node against the reference around its own first match. Then, over the
    # whole stretch where every node stays close to the reference, fit again: a longer stretch
    # with more varied rotation pins the mounting down far better than five seconds.
    start = alignments[1]["start"]
    reference = tracks[0]
    for track in tracks:
        track["raw_q"] = track["q"]
    mounting = [{"rotation": (1.0, 0.0, 0.0, 0.0), "fit_deg": 0.0}]
    for track, alignment in zip(tracks[1:], alignments[1:]):
        own = alignment["start"]["ref_time_s"]
        mounting.append(fit_mounting(track, reference, (own - SHARED_HALF_S, own + SHARED_HALF_S)))
    first = max(track["times"][0] for track in tracks)
    last = min(track["times"][-1] for track in tracks)
    # Rotation speed does not depend on how a node is mounted, so it shows where the nodes moved
    # together before any mounting is known. Fit over that, then let orientation decide.
    stretch = speed_together(tracks, first, last, start["ref_time_s"])
    if stretch[1] - stretch[0] > 2 * SHARED_HALF_S:
        mounting[1:] = [fit_mounting(track, reference, stretch) for track in tracks[1:]]
    # A better fit can show the nodes together for longer, so repeat until the stretch settles.
    for _ in range(4):
        grown = held_together(tracks, first, last, start["ref_time_s"])
        if grown[1] - grown[0] <= 2 * SHARED_HALF_S or grown == stretch:
            break
        stretch = grown
        mounting[1:] = [fit_mounting(track, reference, stretch) for track in tracks[1:]]
    for track, fit in zip(tracks[1:], mounting[1:]):
        print("%s: mounting relative to the reference found over %.1f s; gyroscopes agree to %.1f deg there" %
              (track["node"].device_id, fit["seconds"], fit["fit_deg"]))

    frames = int((last - first) * FRAME_HZ)
    # Approximate movement, in the reference's world (headings matched as for orientation).
    for track in tracks:
        raw = track.get("raw_q", track["q"])
        world_q = [orient.qmul(track["heading"], q) for q in raw]
        track["pos"] = orient.approximate_positions(track["times"], world_q, track["acc"])

    out_nodes = []
    for index, track in enumerate(tracks):
        q_out, rot_out, p_out = [], [], []
        for f in range(frames):
            t = first + f / FRAME_HZ
            k = nearest(track["times"], t)
            q_out.extend(round(c, 4) for c in track["q"][k])
            p_out.extend(round(c, 4) for c in track["pos"][k])
            lo = nearest(track["times"], t - 0.5 / FRAME_HZ)
            hi = max(lo + 1, nearest(track["times"], t + 0.5 / FRAME_HZ))
            part = track["gyro"][lo:hi]
            rot_out.append(round(math.sqrt(sum(sum((g[i] - track["bias"][i]) ** 2 for i in range(3))
                                               for g in part) / len(part)), 1))
        node = track["node"]
        out_nodes.append({
            "device": node.device_id, "file": os.path.basename(node.path),
            "offset_s": round(alignments[index]["offset_s"], 4),
            "drift_ppm": round(alignments[index]["drift"] * 1e6, 1),
            "fit_deg": None if index == 0 else round(mounting[index]["fit_deg"], 1),
            "fit_s": None if index == 0 else round(mounting[index]["seconds"], 1),
            "q": q_out, "rot": rot_out, "pos": p_out,
        })
    # Each node's angle from the reference, and the largest of them, frame by frame.
    for out in out_nodes:
        out["difference_deg"] = [round(orient.qangle_deg(out_nodes[0]["q"][f * 4:f * 4 + 4],
                                                         out["q"][f * 4:f * 4 + 4]), 1)
                                 for f in range(frames)]
    differences = [max(out["difference_deg"][f] for out in out_nodes[1:]) for f in range(frames)]

    # The whole held-together stretch: grow outwards from the first match while every node's
    # orientation stays close to the reference's.
    together = (start["ref_time_s"] - SHARED_HALF_S, start["ref_time_s"] + SHARED_HALF_S)
    half = FRAME_HZ // 2
    smooth = [sum(differences[max(0, f - half):f + half + 1]) / len(differences[max(0, f - half):f + half + 1])
              for f in range(frames)]
    centre = max(0, min(frames - 1, int((start["ref_time_s"] - first) * FRAME_HZ)))
    low = high = centre
    while low > 0 and smooth[low - 1] < TOGETHER_DEG:
        low -= 1
    while high < frames - 1 and smooth[high + 1] < TOGETHER_DEG:
        high += 1
    if high - low > 2 * SHARED_HALF_S * FRAME_HZ:
        together = (first + low / FRAME_HZ, first + high / FRAME_HZ)
    shared = [together]
    print("held together from %.1f to %.1f s" % (together[0] - first, together[1] - first))

    document = {
        "fps": FRAME_HZ, "start_s": round(first, 3), "frames": frames,
        "shared": [[round(a - first, 2), round(b - first, 2)] for a, b in shared],
        "start_score": round(start["score"], 2),
        "nodes": out_nodes, "difference_deg": differences,
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "data.json"), "w") as handle:
        json.dump(document, handle, separators=(",", ":"))
    shutil.copy(os.path.join(HERE, "viewer", "index.html"), os.path.join(args.out, "index.html"))
    inside = [d for f, d in enumerate(differences) if together[0] - first <= f / FRAME_HZ <= together[1] - first]
    outside = [d for f, d in enumerate(differences) if not any(a - first <= f / FRAME_HZ <= b - first for a, b in shared)]
    if inside:
        print("orientations differ by %.1f deg on average while held together" % (sum(inside) / len(inside)))
    # Nodes held together must also move together: compare their approximate movement there.
    frames_in = [f for f in range(frames) if together[0] - first <= f / FRAME_HZ <= together[1] - first]
    if frames_in:
        p0 = out_nodes[0]["pos"]
        size = math.sqrt(sum(p0[f * 3 + i] ** 2 for f in frames_in for i in range(3)) / len(frames_in))
        print("movement while held together: %.1f cm typical" % (size * 100))
        for number, out in enumerate(out_nodes[1:], start=2):
            p1 = out["pos"]
            gap = math.sqrt(sum((p0[f * 3 + i] - p1[f * 3 + i]) ** 2 for f in frames_in for i in range(3)) / len(frames_in))
            print("  node %d differs from the reference by %.1f cm typical" % (number, gap * 100))
    if outside:
        print("and by %.1f deg on average otherwise" % (sum(outside) / len(outside)))
    print("wrote %d frames to %s" % (frames, args.out))


if __name__ == "__main__":
    main()
