#!/usr/bin/env python3
"""Each node's orientation over time, from its gyroscope and accelerometer.

A first, simple version for looking at the data: a Mahony filter, which integrates the gyroscope
and pulls the tilt back towards gravity whenever the node is not being accelerated hard. Heading
(rotation about the vertical) has nothing to pull it back, so it drifts slowly. The planned
pipeline replaces this with VQF.

Quaternions are (w, x, y, z) and turn a vector in the node's own axes into the world:
    v_world = q * v_node * conjugate(q), with world z pointing up.

Only the Python standard library is used.
"""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decode_log  # noqa: E402

# How hard the tilt is pulled towards gravity, and how fast a constant gyroscope error is learnt.
KP = 1.5
KI = 0.02
# Gravity is trusted only while the measured acceleration is this close to 1 g.
GRAVITY_TOLERANCE_G = 0.15


def qmul(a, b):
    return (a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
            a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
            a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
            a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0])


def qconj(q):
    return (q[0], -q[1], -q[2], -q[3])


def qnorm(q):
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def qrotate(q, v):
    return qmul(qmul(q, (0.0,) + tuple(v)), qconj(q))[1:]


def qangle_deg(a, b):
    """Angle of the rotation that takes orientation a to orientation b."""
    d = abs(sum(x * y for x, y in zip(a, b)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def yaw_only(q):
    """The rotation about the vertical contained in q."""
    w, z = q[0], q[3]
    n = math.hypot(w, z) or 1.0
    return (w / n, 0.0, 0.0, z / n)


def from_gravity(ax, ay, az):
    """An orientation whose tilt matches a measured gravity vector, with heading zero."""
    roll = math.atan2(ay, az)
    pitch = math.atan2(-ax, math.hypot(ay, az))
    cr, sr = math.cos(roll / 2), math.sin(roll / 2)
    cp, sp = math.cos(pitch / 2), math.sin(pitch / 2)
    return (cp * cr, cp * sr, sp * cr, -sp * sr)


def read_samples(path):
    """(time_s, gyro dps tuple, accel g tuple) for every sample of a log, in order."""
    log = decode_log.parse_file(path)
    if log.header is None:
        raise ValueError("%s: not a node log" % path)
    gs, as_ = log.header["gyro_dps_per_lsb"], log.header["accel_g_per_lsb"]
    out = []
    for segment in decode_log.split_segments(log):
        for _, t_us, gx, gy, gz, ax, ay, az in segment.samples():
            out.append((t_us / 1e6, (gx * gs, gy * gs, gz * gs), (ax * as_, ay * as_, az * as_)))
    return log.header, out


def stillest_bias(samples, length_s=4.0):
    """Mean gyroscope reading over the stretch where the node moved least: its resting offset.
    Returns (bias dps, rms rotation in that stretch dps)."""
    if not samples:
        return (0.0, 0.0, 0.0), float("inf")
    best = None
    start = 0
    times = [s[0] for s in samples]
    step = max(1, int(len(samples) / max(1.0, (times[-1] - times[0]) / 0.5)))
    for start in range(0, len(samples), step):
        end = start
        while end < len(samples) and times[end] - times[start] < length_s:
            end += 1
        if end >= len(samples) or end - start < 10:
            break
        part = [s[1] for s in samples[start:end]]
        mean = tuple(sum(g[i] for g in part) / len(part) for i in range(3))
        spread = math.sqrt(sum(sum((g[i] - mean[i]) ** 2 for i in range(3)) for g in part) / len(part))
        if best is None or spread < best[1]:
            best = (mean, spread)
    return best if best else ((0.0, 0.0, 0.0), float("inf"))


def track(samples, bias_dps=(0.0, 0.0, 0.0)):
    """Orientation at every sample, as a list of (time_s, quaternion)."""
    if not samples:
        return []
    q = from_gravity(*samples[0][2])
    integral = [0.0, 0.0, 0.0]
    out = [(samples[0][0], q)]
    for k in range(1, len(samples)):
        t, gyro, acc = samples[k]
        dt = t - samples[k - 1][0]
        if dt <= 0 or dt > 0.1:
            out.append((t, q))
            continue
        w = [math.radians(gyro[i] - bias_dps[i]) for i in range(3)]
        norm = math.sqrt(sum(a * a for a in acc))
        if norm > 0 and abs(norm - 1.0) < GRAVITY_TOLERANCE_G:
            a = [c / norm for c in acc]
            q0, q1, q2, q3 = q
            # The world's "up" as the filter currently sees it, in the node's own axes.
            v = (2 * (q1 * q3 - q0 * q2), 2 * (q0 * q1 + q2 * q3), q0 * q0 - q1 * q1 - q2 * q2 + q3 * q3)
            e = (a[1] * v[2] - a[2] * v[1], a[2] * v[0] - a[0] * v[2], a[0] * v[1] - a[1] * v[0])
            for i in range(3):
                integral[i] += KI * e[i] * dt
                w[i] += KP * e[i] + integral[i]
        else:
            for i in range(3):
                w[i] += integral[i]
        dq = qmul(q, (0.0, w[0], w[1], w[2]))
        q = qnorm(tuple(q[i] + 0.5 * dq[i] * dt for i in range(4)))
        out.append((t, q))
    return out


def rotation_between(pairs):
    """The rotation r that best turns each first vector into its second: second ~ r * first.
    Horn's quaternion method, solved by power iteration."""
    s = [[0.0] * 3 for _ in range(3)]
    for a, b in pairs:
        for i in range(3):
            for j in range(3):
                s[i][j] += a[i] * b[j]
    sxx, sxy, sxz = s[0]
    syx, syy, syz = s[1]
    szx, szy, szz = s[2]
    n = [[sxx + syy + szz, syz - szy, szx - sxz, sxy - syx],
         [syz - szy, sxx - syy - szz, sxy + syx, szx + sxz],
         [szx - sxz, sxy + syx, -sxx + syy - szz, syz + szy],
         [sxy - syx, szx + sxz, syz + szy, -sxx - syy + szz]]
    shift = sum(abs(n[i][j]) for i in range(4) for j in range(4))
    for i in range(4):
        n[i][i] += shift
    q = (1.0, 0.1, 0.1, 0.1)
    for _ in range(500):
        q = qnorm(tuple(sum(n[i][j] * q[j] for j in range(4)) for i in range(4)))
    return q


GRAVITY_M_S2 = 9.80665
# Movement slower than this is dropped: double integration turns any small error into a drift
# that grows with the square of time, and slow true movement cannot be told apart from it.
MOVEMENT_CUTOFF_HZ = 0.4


def _high_pass(values, times, cutoff_hz):
    """First-order high-pass run forwards and then backwards, so nothing is delayed."""
    rc = 1.0 / (2 * math.pi * cutoff_hz)

    def one_way(seq, ts):
        out = [0.0] * len(seq)
        for k in range(1, len(seq)):
            dt = abs(ts[k] - ts[k - 1])
            alpha = rc / (rc + dt)
            out[k] = alpha * (out[k - 1] + seq[k] - seq[k - 1])
        return out

    forward = one_way(values, times)
    return one_way(forward[::-1], times[::-1])[::-1]


def approximate_positions(times, quaternions, accelerations, cutoff_hz=MOVEMENT_CUTOFF_HZ):
    """Rough displacement in metres at each sample, in world axes, from acceleration integrated
    twice. Only movement faster than `cutoff_hz` is kept: shakes and swings, not travel."""
    world = []
    for q, a in zip(quaternions, accelerations):
        x, y, z = qrotate(q, a)
        world.append((x * GRAVITY_M_S2, y * GRAVITY_M_S2, (z - 1.0) * GRAVITY_M_S2))
    positions = [[0.0] * len(times) for _ in range(3)]
    for axis in range(3):
        acc = [w[axis] for w in world]
        velocity = [0.0] * len(times)
        for k in range(1, len(times)):
            velocity[k] = velocity[k - 1] + 0.5 * (acc[k] + acc[k - 1]) * (times[k] - times[k - 1])
        velocity = _high_pass(velocity, times, cutoff_hz)
        position = [0.0] * len(times)
        for k in range(1, len(times)):
            position[k] = position[k - 1] + 0.5 * (velocity[k] + velocity[k - 1]) * (times[k] - times[k - 1])
        positions[axis] = _high_pass(position, times, cutoff_hz)
    return list(zip(*positions))
