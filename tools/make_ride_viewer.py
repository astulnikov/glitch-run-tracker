#!/usr/bin/env python3
"""Builds a 3D replay of one run: a node's orientation, moving along the GlitchRun app's GPS path.

    python3 tools/make_ride_viewer.py LOG00015.GRL glitchrun-feedback-....json --run 5 --out ride/

Writes ride/index.html and ride/data.json. Open index.html through a web server (for example
`python3 -m http.server` in that folder).

The node has no clock of its own beyond its time since switch-on, so the recording is first put on
the app's clock:
1. Coarse: the node's rotation, second by second, against the GPS speed, over the whole day.
2. Fine: the node's turning rate about the vertical against the GPS heading rate, at every GPS
   fix taken above 4 m/s. On the first ride this gave the same answer on every run to about
   0.2 s.
Then, for the chosen run:
3. The node's orientation comes from orientation.track, with the gyroscope offset taken from the
   stillest 20 seconds of the lift before it.
4. The node rode in a trouser pocket at the right hip and shifted between runs, so its angle
   against the hips is fitted for each run: the hips' "up" is the average direction of gravity
   over the run, and their side-to-side axis is the node axis lying flattest across it. The
   replay shows the hips, not the node.
5. Heading drifts without a compass, so the hips' side-to-side axis is pulled towards the GPS
   direction of travel, averaged over a minute: a snowboarder rides sideways, hips along the
   board. Turns shorter than that keep the node's own detail.
6. Position is the GPS track in metres east and north of the run's start, smoothed over 2 s.
   Height comes from the phone's barometer, which is far smoother than GPS height, shifted to
   match GPS height on average.
"""

import argparse
import array
import bisect
import json
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import decode_log  # noqa: E402
import orientation as orient  # noqa: E402

BLOCK_S = 0.02          # the recording is reduced to 50 Hz block means first
FRAME_HZ = 25           # frames in the replay
FAST_MPS = 4.0          # GPS fixes used for the fine alignment and the heading correction
HEADING_WINDOW_S = 60.0
POSITION_SMOOTH_S = 2.0
EARTH_M = 6371000.0


def reduce(path):
    """50 Hz block means of gyroscope (deg/s) and acceleration (g), and each block's peak |a|."""
    log = decode_log.parse_file(path)
    if log.header is None:
        raise SystemExit("%s: not a node log" % path)
    gs, as_ = log.header["gyro_dps_per_lsb"], log.header["accel_g_per_lsb"]
    times, values, peaks = array.array("d"), array.array("f"), array.array("f")
    current, n, sums, peak = None, 0, [0.0] * 6, 0.0
    for segment in decode_log.split_segments(log):
        for _, t_us, gx, gy, gz, ax, ay, az in segment.samples():
            block = int(t_us / 1e6 / BLOCK_S)
            if current is None:
                current = block
            if block != current:
                times.append((current + 0.5) * BLOCK_S)
                values.extend(s / n for s in sums)
                peaks.append(peak)
                current, n, sums, peak = block, 0, [0.0] * 6, 0.0
            sample = (gx * gs, gy * gs, gz * gs, ax * as_, ay * as_, az * as_)
            for i in range(6):
                sums[i] += sample[i]
            peak = max(peak, math.sqrt(sample[3] ** 2 + sample[4] ** 2 + sample[5] ** 2))
            n += 1
    gyro = [(values[k * 6], values[k * 6 + 1], values[k * 6 + 2]) for k in range(len(times))]
    acc = [(values[k * 6 + 3], values[k * 6 + 4], values[k * 6 + 5]) for k in range(len(times))]
    return log.header, list(times), gyro, acc, list(peaks)


def stillest(gyro, lo, hi, length=1000):
    """Mean gyroscope over the stillest `length` blocks between lo and hi, and its spread."""
    best = None
    for k in range(lo, max(lo + 1, hi - length), 250):
        part = gyro[k:k + length]
        if not part:
            break
        mean = [sum(g[i] for g in part) / len(part) for i in range(3)]
        spread = sum(sum((g[i] - mean[i]) ** 2 for i in range(3)) for g in part) / len(part)
        if best is None or spread < best[1]:
            best = (mean, spread)
    return best[0], math.sqrt(best[1])


def vertical_rate(gyro, acc, bias):
    """Turning rate about the vertical (deg/s, counter-clockwise seen from above) at each block,
    with "up" taken from the acceleration averaged over a second."""
    n, half = len(gyro), 25
    sums = [[0.0] * (n + 1) for _ in range(3)]
    for i in range(3):
        for k in range(n):
            sums[i][k + 1] = sums[i][k] + acc[k][i]
    out = [0.0] * n
    for k in range(n):
        lo, hi = max(0, k - half), min(n, k + half + 1)
        up = [(sums[i][hi] - sums[i][lo]) / (hi - lo) for i in range(3)]
        norm = math.sqrt(sum(c * c for c in up)) or 1.0
        out[k] = sum((gyro[k][i] - bias[i]) * up[i] / norm for i in range(3))
    return out


def bearing(p, q):
    """Compass bearing from fix p to fix q, radians clockwise from north."""
    lat1, lat2 = math.radians(p["latitude"]), math.radians(q["latitude"])
    dl = math.radians(q["longitude"] - p["longitude"])
    return math.atan2(math.sin(dl) * math.cos(lat2),
                      math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dl))


def correlation(xs, ys):
    if len(xs) < 50:
        return -2.0
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxy = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    sx, sy = sum((a - mx) ** 2 for a in xs), sum((b - my) ** 2 for b in ys)
    return sxy / math.sqrt(sx * sy) if sx and sy else -2.0


def find_lag(times, gyro, turn, fixes, t0):
    """Seconds to add to node time to get app time (seconds since the session started)."""
    # Coarse: rotation per second against GPS speed.
    seconds = int(times[-1]) + 1
    rot, count = [0.0] * seconds, [0] * seconds
    for k, g in enumerate(gyro):
        s = int(times[k])
        rot[s] += g[0] ** 2 + g[1] ** 2 + g[2] ** 2
        count[s] += 1
    rot = [math.sqrt(r / c) if c else 0.0 for r, c in zip(rot, count)]
    speed = {}
    for f in fixes:
        if f.get("speedMps") is not None:
            speed[int((f["timestampMs"] - t0) / 1000)] = f["speedMps"]
    def coarse_score(lag):
        pairs = [(rot[s - lag], v) for s, v in speed.items() if s % 3 == 0 and 0 <= s - lag < seconds]
        return correlation([a for a, _ in pairs], [b for _, b in pairs])

    coarse = max(range(-900, 901, 2), key=coarse_score)
    # Fine: turning rate against the GPS heading rate.
    points = []
    for i in range(1, len(fixes) - 1):
        a, m, b = fixes[i - 1], fixes[i], fixes[i + 1]
        if (a.get("speedMps") or 0) < FAST_MPS or (b.get("speedMps") or 0) < FAST_MPS:
            continue
        dt = (b["timestampMs"] - a["timestampMs"]) / 1000
        if not 0.5 < dt < 3:
            continue
        change = (bearing(m, b) - bearing(a, m) + math.pi) % (2 * math.pi) - math.pi
        points.append(((m["timestampMs"] - t0) / 1000, -math.degrees(change) / dt * 2))
    sums = [0.0]
    for value in turn:
        sums.append(sums[-1] + value)

    def node_mean(t, half=1.0):
        lo, hi = bisect.bisect_left(times, t - half), bisect.bisect_left(times, t + half)
        return (sums[hi] - sums[lo]) / (hi - lo) if hi > lo else None

    def score(lag):
        pairs = [(node_mean(t - lag), r) for t, r in points]
        pairs = [(a, b) for a, b in pairs if a is not None]
        return correlation([a for a, _ in pairs], [b for _, b in pairs]) if pairs else -2.0

    lag = max((coarse + d / 10 for d in range(-300, 301, 5)), key=score)
    lag = max((lag + d / 100 for d in range(-60, 61, 2)), key=score)
    return coarse, lag, score(lag), len(points)


def hips_in_node(acc):
    """Rotation from the hips' axes to the node's, from the run's accelerations: z is the average
    direction of gravity (up), x the node axis lying flattest across it (side to side)."""
    mean = [sum(a[i] for a in acc) / len(acc) for i in range(3)]
    norm = math.sqrt(sum(c * c for c in mean))
    up = [c / norm for c in mean]
    axes = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
    e = min(axes, key=lambda a: abs(sum(x * y for x, y in zip(a, up))))
    dot = sum(x * y for x, y in zip(e, up))
    x = [e[i] - dot * up[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in x))
    x = [c / n for c in x]
    y = [up[1] * x[2] - up[2] * x[1], up[2] * x[0] - up[0] * x[2], up[0] * x[1] - up[1] * x[0]]
    # Quaternion from the matrix whose columns are the hips' axes in node coordinates.
    m = [[x[0], y[0], up[0]], [x[1], y[1], up[1]], [x[2], y[2], up[2]]]
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0:
        w = math.sqrt(1 + trace) / 2
        q = (w, (m[2][1] - m[1][2]) / (4 * w), (m[0][2] - m[2][0]) / (4 * w), (m[1][0] - m[0][1]) / (4 * w))
    else:
        i = max(range(3), key=lambda k: m[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        r = math.sqrt(1 + m[i][i] - m[j][j] - m[k][k])
        v = [0.0, 0.0, 0.0]
        v[i] = r / 2
        v[j] = (m[j][i] + m[i][j]) / (2 * r)
        v[k] = (m[k][i] + m[i][k]) / (2 * r)
        q = ((m[k][j] - m[j][k]) / (2 * r), v[0], v[1], v[2])
    return orient.qnorm(q), up


def yaw_of(q):
    """Direction the x axis points in the horizontal plane, radians counter-clockwise."""
    x = orient.qrotate(q, (1.0, 0.0, 0.0))
    return math.atan2(x[1], x[0])


def circular_smooth(times, angles, window):
    """Average of unit vectors over `window` seconds around each time; angles may be None."""
    cs, ss = [0.0], [0.0]
    for a in angles:
        cs.append(cs[-1] + (math.cos(a) if a is not None else 0.0))
        ss.append(ss[-1] + (math.sin(a) if a is not None else 0.0))
    out = []
    for t in times:
        lo, hi = bisect.bisect_left(times, t - window / 2), bisect.bisect_left(times, t + window / 2)
        c, s = cs[hi] - cs[lo], ss[hi] - ss[lo]
        out.append(math.atan2(s, c) if c or s else None)
    # Fill gaps (no fast fixes nearby) from the nearest known value.
    known = [k for k, a in enumerate(out) if a is not None]
    if not known:
        return [0.0] * len(out)
    for k in range(len(out)):
        if out[k] is None:
            j = bisect.bisect_left(known, k)
            out[k] = out[known[min(j, len(known) - 1)] if j < len(known) else known[-1]]
    return out


def interpolate(times, values, t):
    k = bisect.bisect_left(times, t)
    if k <= 0:
        return values[0]
    if k >= len(times):
        return values[-1]
    f = (t - times[k - 1]) / (times[k] - times[k - 1])
    return values[k - 1] + f * (values[k] - values[k - 1])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build a 3D replay of one run.")
    parser.add_argument("log", help="the node's .GRL recording of the day")
    parser.add_argument("app", help="the GlitchRun app's feedback .json for the same day")
    parser.add_argument("--run", type=int, default=1, help="which run, counting from 1 (default 1)")
    parser.add_argument("--lag", type=float, help="app time minus node time in seconds, if already known")
    parser.add_argument("--out", required=True, help="folder to write index.html and data.json to")
    args = parser.parse_args(argv)

    session = json.load(open(args.app))["session"]
    t0 = session["summary"]["startedAtMs"]
    fixes = [o["sample"] for o in session["observations"] if o["kind"] == "Fix"]
    pressure = [o["pressure"] for o in session["observations"] if o["kind"] == "Pressure"]
    segments = session["segments"]
    runs = [k for k, s in enumerate(segments) if s["kind"] == "Run"]
    if not 1 <= args.run <= len(runs):
        parser.error("the day has %d runs" % len(runs))
    run = segments[runs[args.run - 1]]

    print("reading %s ..." % args.log)
    header, times, gyro, acc, peaks = reduce(args.log)
    print("%.0f s of recording, %d blocks" % (times[-1], len(times)))

    if args.lag is None:
        day_bias, _ = stillest(gyro, 0, len(gyro))
        turn = vertical_rate(gyro, acc, day_bias)
        coarse, lag, score, count = find_lag(times, gyro, turn, fixes, t0)
        print("node clock to app clock: coarse %+d s, fine %+.2f s (turn-rate correlation %.2f over %d fixes)" %
              (coarse, lag, score, count))
    else:
        lag = args.lag

    start_app, end_app = (run["startMs"] - t0) / 1000, (run["endMs"] - t0) / 1000
    start, end = start_app - lag, end_app - lag
    lo, hi = bisect.bisect_left(times, start), bisect.bisect_left(times, end)
    if hi - lo < FRAME_HZ * 10:
        raise SystemExit("the node did not record run %d" % args.run)
    # Gyroscope offset from the stillest 20 s of the ten minutes before the run (the lift).
    before = bisect.bisect_left(times, start - 600)
    bias, spread = stillest(gyro, before, lo)
    print("run %d: %.0f s; gyroscope offset %.2f %.2f %.2f deg/s (movement there %.2f deg/s)" %
          ((args.run, end - start) + tuple(bias) + (spread,)))

    # Orientation from a few seconds before the run, so the filter has settled.
    pre = bisect.bisect_left(times, start - 10)
    samples = [(times[k], gyro[k], acc[k]) for k in range(pre, hi)]
    track = orient.track(samples, bias)
    ttimes = [t + lag for t, _ in track]   # app time from here on
    mounting, up = hips_in_node(acc[lo:hi])
    print("hips' up in node axes: %.2f %.2f %.2f" % tuple(up))
    quats = [orient.qmul(q, mounting) for _, q in track]   # the hips' orientation

    # Heading: pull the node's heading towards the direction of travel, averaged over a minute.
    lat0, lon0 = None, None
    run_fixes = [f for f in fixes if start_app - 15 <= (f["timestampMs"] - t0) / 1000 <= end_app + 15]
    lat0, lon0 = run_fixes[0]["latitude"], run_fixes[0]["longitude"]
    coslat = math.cos(math.radians(lat0))
    ftimes = [(f["timestampMs"] - t0) / 1000 for f in run_fixes]
    east = [math.radians(f["longitude"] - lon0) * coslat * EARTH_M for f in run_fixes]
    north = [math.radians(f["latitude"] - lat0) * EARTH_M for f in run_fixes]
    fspeed = [f.get("speedMps") or 0.0 for f in run_fixes]
    course = []
    for k in range(len(run_fixes)):
        a, b = max(0, k - 1), min(len(run_fixes) - 1, k + 1)
        if fspeed[k] >= FAST_MPS and b > a:
            course.append(math.atan2(north[b] - north[a], east[b] - east[a]))
        else:
            course.append(None)
    differences = []
    for t, q in zip(ttimes, quats):
        k = min(len(ftimes) - 1, bisect.bisect_left(ftimes, t))
        c = course[k]
        differences.append(None if c is None else c - yaw_of(q))
    correction = circular_smooth(ttimes, differences, HEADING_WINDOW_S)
    quats = [orient.qmul((math.cos(c / 2), 0.0, 0.0, math.sin(c / 2)), q) for c, q in zip(correction, quats)]

    # Height from the barometer, matched to GPS height on average over the run.
    ptimes = [(p["timestampMs"] - t0) / 1000 for p in pressure]
    p0 = pressure[0]["pressureHpa"]
    baro = [44330.0 * (1 - (p["pressureHpa"] / p0) ** (1 / 5.255)) for p in pressure]
    gps_alt = [f["altitudeM"] for f in run_fixes]
    offset = sum(a - interpolate(ptimes, baro, t) for t, a in zip(ftimes, gps_alt)) / len(gps_alt)

    frames = int((end_app - start_app) * FRAME_HZ)
    sums_e, sums_n = [0.0], [0.0]
    grid = [start_app - POSITION_SMOOTH_S + k / FRAME_HZ for k in range(int((frames / FRAME_HZ + 2 * POSITION_SMOOTH_S) * FRAME_HZ))]
    for t in grid:
        sums_e.append(sums_e[-1] + interpolate(ftimes, east, t))
        sums_n.append(sums_n[-1] + interpolate(ftimes, north, t))
    half = int(POSITION_SMOOTH_S * FRAME_HZ / 2)
    q_out, p_out, speed_out, turn_out, g_out = [], [], [], [], []
    turn_full = vertical_rate(gyro[pre:hi], acc[pre:hi], bias)
    for f in range(frames):
        t = start_app + f / FRAME_HZ
        k = min(len(ttimes) - 1, bisect.bisect_left(ttimes, t))
        q_out.extend(round(c, 4) for c in quats[k])
        j = f + int(POSITION_SMOOTH_S * FRAME_HZ)
        e = (sums_e[j + half + 1] - sums_e[j - half]) / (2 * half + 1)
        n = (sums_n[j + half + 1] - sums_n[j - half]) / (2 * half + 1)
        z = interpolate(ptimes, baro, t) + offset
        p_out.extend((round(e, 2), round(n, 2), round(z, 2)))
        speed_out.append(round(interpolate(ftimes, fspeed, t) * 3.6, 1))
        lo_k = bisect.bisect_left(ttimes, t - 0.25)
        hi_k = max(lo_k + 1, bisect.bisect_left(ttimes, t + 0.25))
        turn_out.append(round(sum(turn_full[lo_k:hi_k]) / (hi_k - lo_k), 1))
        node_lo = bisect.bisect_left(times, t - lag - 0.5 / FRAME_HZ)
        node_hi = max(node_lo + 1, bisect.bisect_left(times, t - lag + 0.5 / FRAME_HZ))
        g_out.append(round(max(peaks[node_lo:node_hi]), 2))

    document = {
        "fps": FRAME_HZ, "frames": frames, "run": args.run, "runs": len(runs),
        "sport": session["summary"].get("sport"), "started_at_ms": run["startMs"],
        "lag_s": round(lag, 3), "device": header["device_id"], "file": os.path.basename(args.log),
        "vertical_m": round(run.get("verticalM", 0)), "distance_m": round(run.get("distanceM", 0)),
        "max_speed_kmh": round(run.get("maxSpeedMps", 0) * 3.6, 1),
        "node_in_hips": [round(c, 4) for c in orient.qconj(mounting)],
        "q": q_out, "pos": p_out, "speed": speed_out, "turn": turn_out, "g": g_out,
    }
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "data.json"), "w") as handle:
        json.dump(document, handle, separators=(",", ":"))
    shutil.copy(os.path.join(HERE, "ride_viewer", "index.html"), os.path.join(args.out, "index.html"))
    print("wrote %d frames (%.0f s) to %s" % (frames, frames / FRAME_HZ, args.out))


if __name__ == "__main__":
    main()
