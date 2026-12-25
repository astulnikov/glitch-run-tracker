#!/usr/bin/env python3
"""Test of align_logs.py on simulated recordings.

    python3 tools/test_align_logs.py

Several simulated nodes record the same session. Each has its own switch-on moment, its own clock
error, its own sample rate and its own orientation. They are shaken together once near the start
and once near the end, and move independently in between. The test checks that the tool recovers
each node's clock offset and drift.

This tests the method on idealised data. It does not show how well real nodes shaken in a real
hand or box agree with each other.
"""

import csv
import json
import math
import os
import random
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import align_logs  # noqa: E402
import decode_log  # noqa: E402

ACCEL_G_PER_LSB = 0.000488
GYRO_DPS_PER_LSB = 0.070
SHAKES = ((20.0, 26.0), (85.0, 91.0))  # in true time, seconds
WINDOW_S = 40.0


class Wobble:
    """A smooth, non-repeating three-axis signal: a sum of sine waves of unrelated frequencies."""

    def __init__(self, seed, amplitude, low_hz, high_hz, parts=5):
        rng = random.Random(seed)
        self.axes = [[(amplitude * rng.uniform(0.3, 1.0), 2 * math.pi * rng.uniform(low_hz, high_hz),
                       rng.uniform(0, 2 * math.pi)) for _ in range(parts)] for _ in range(3)]

    def at(self, t):
        return [sum(a * math.sin(w * t + p) for a, w, p in axis) for axis in self.axes]


SHARED_ROTATION = Wobble(1, 250.0, 1.5, 7.0)
SHARED_ACCELERATION = Wobble(2, 1.2, 1.5, 9.0)


def shake_weight(t):
    """1 inside a shake, 0 outside, with soft edges of 0.3 s."""
    for start, end in SHAKES:
        if start <= t <= end:
            edge = min(t - start, end - t) / 0.3
            return 1.0 if edge >= 1.0 else 0.5 - 0.5 * math.cos(math.pi * edge)
    return 0.0


class SimNode:
    def __init__(self, device_id, on_at_s, off_at_s, clock_error, rate_hz, axes, takes_part=True,
                 knocks=(), knock_g=4.0):
        self.device_id = device_id
        self.on_at_s = on_at_s
        self.off_at_s = off_at_s
        self.clock_error = clock_error  # the node's clock runs fast by this fraction
        self.rate_hz = rate_hz          # sample rate as counted on the node's own clock
        self.axes = axes                # how the node is turned: (source axis, sign) per axis
        self.takes_part = takes_part
        self.knocks = sorted(knocks)  # true times of shared knocks
        self.knock_g = knock_g        # how hard each knock arrives at this node
        self.own_rotation = Wobble(device_id * 10 + 1, 60.0, 0.3, 3.0)
        self.own_acceleration = Wobble(device_id * 10 + 2, 0.3, 0.3, 4.0)
        self.noise = random.Random(device_id * 10 + 3)

    def node_time(self, true_s):
        return (true_s - self.on_at_s) * (1.0 + self.clock_error)

    def true_time(self, node_s):
        return node_s / (1.0 + self.clock_error) + self.on_at_s

    def _turn(self, vector):
        return [sign * vector[source] for source, sign in self.axes]

    def sample(self, true_s):
        weight = shake_weight(true_s) if self.takes_part else 0.0
        rotation = [0.0, 0.0, 0.0]
        force = [0.0, 0.0, 1.0]  # gravity
        if weight > 0.0:
            shared_rotation = SHARED_ROTATION.at(true_s)
            shared_acceleration = SHARED_ACCELERATION.at(true_s)
            rotation = [weight * v for v in shared_rotation]
            force = [f + weight * a for f, a in zip(force, shared_acceleration)]
        if weight < 1.0:
            own_rotation = self.own_rotation.at(true_s)
            own_acceleration = self.own_acceleration.at(true_s)
            rotation = [r + (1.0 - weight) * v for r, v in zip(rotation, own_rotation)]
            force = [f + (1.0 - weight) * a for f, a in zip(force, own_acceleration)]
        gyro = [v + self.noise.gauss(0.0, 0.5) for v in self._turn(rotation)]
        # A knock: an 8 ms triangular jolt along the node's own z axis.
        for k in self.knocks:
            if abs(true_s - k) < 0.004:
                force[2] += self.knock_g * (1.0 - abs(true_s - k) / 0.004)
        accel = [v + self.noise.gauss(0.0, 0.004) for v in self._turn(force)]
        return gyro, accel

    def write_log(self, path):
        def frame(record_type, payload):
            body = bytes([record_type]) + struct.pack("<H", len(payload)) + payload
            return bytes([decode_log.SYNC]) + body + struct.pack("<H", decode_log.crc16(body))

        def clamp(value):
            return max(-32768, min(32767, int(round(value))))

        out = bytearray()
        out += frame(decode_log.REC_HEADER, decode_log.HEADER_STRUCT.pack(
            b"GRL1", 1, 0x0001, self.device_id, 1, 0, 4160, 16, 2000,
            int(round(ACCEL_G_PER_LSB * 1e9)), int(round(GYRO_DPS_PER_LSB * 1e6)), 1000000, 32, 1, 0))
        first_sample_s = 0.08  # on the node's clock
        total = int((self.node_time(self.off_at_s) - first_sample_s) * self.rate_hz)
        per_batch = 32
        for first in range(0, total - per_batch + 1, per_batch):
            body = bytearray()
            for index in range(first, first + per_batch):
                gyro, accel = self.sample(self.true_time(first_sample_s + index / self.rate_hz))
                body += struct.pack("<6h", *[clamp(v / GYRO_DPS_PER_LSB) for v in gyro],
                                    *[clamp(v / ACCEL_G_PER_LSB) for v in accel])
            anchor_us = int(round((first_sample_s + (first + per_batch - 1) / self.rate_hz) * 1e6))
            out += frame(decode_log.REC_BATCH, decode_log.BATCH_STRUCT.pack(
                first, anchor_us + 900, anchor_us, per_batch - 1, per_batch,
                decode_log.BATCH_ANCHOR_VALID, 0) + bytes(body))
        with open(path, "wb") as handle:
            handle.write(out)


def expected_alignment(reference, node):
    """Offset and drift that turn the node's clock into the reference's clock."""
    scale = (1.0 + reference.clock_error) / (1.0 + node.clock_error)
    return (node.on_at_s - reference.on_at_s) * (1.0 + reference.clock_error), scale - 1.0


class AlignLogsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.TemporaryDirectory()
        cls.sims = [
            SimNode(0xA1, on_at_s=0.0, off_at_s=97.0, clock_error=20e-6, rate_hz=432.15,
                    axes=((0, 1), (1, 1), (2, 1))),
            SimNode(0xB2, on_at_s=7.31234, off_at_s=99.0, clock_error=-35e-6, rate_hz=409.70,
                    axes=((1, -1), (2, 1), (0, -1))),
            SimNode(0xC3, on_at_s=12.90071, off_at_s=95.0, clock_error=48e-6, rate_hz=421.03,
                    axes=((2, 1), (0, -1), (1, -1))),
        ]
        cls.outsider = SimNode(0xD4, on_at_s=3.0, off_at_s=96.0, clock_error=5e-6, rate_hz=416.0,
                               axes=((0, 1), (1, 1), (2, 1)), takes_part=False)
        cls.paths = []
        for sim in cls.sims + [cls.outsider]:
            path = os.path.join(cls.workdir.name, "LOG_%02X.GRL" % sim.device_id)
            sim.write_log(path)
            cls.paths.append(path)
        cls.nodes, cls.alignments = align_logs.align_files(cls.paths[:3], WINDOW_S)

    @classmethod
    def tearDownClass(cls):
        cls.workdir.cleanup()

    def test_reference_is_unchanged(self):
        self.assertEqual(self.alignments[0]["offset_s"], 0.0)
        self.assertEqual(self.alignments[0]["drift"], 0.0)

    def test_clock_offset_and_drift_recovered(self):
        reference = self.sims[0]
        for sim, alignment in zip(self.sims[1:], self.alignments[1:]):
            offset, drift = expected_alignment(reference, sim)
            self.assertEqual(alignment["warnings"], [])
            self.assertAlmostEqual(alignment["drift"] * 1e6, drift * 1e6, delta=3.0)
            # What matters in the end: where a moment on the node's clock lands on the common
            # timeline. Checked at both shakes and at both ends of the recording.
            for true_s in (sim.on_at_s + 1.0, 23.0, 55.0, 88.0, sim.off_at_s):
                node_s = sim.node_time(true_s)
                got = align_logs.to_reference_time(alignment, node_s)
                want = node_s * (1.0 + drift) + offset
                self.assertAlmostEqual(got, want, delta=0.0003,
                                       msg="node %X at %.0f s" % (sim.device_id, true_s))

    def test_matches_are_strong_and_located(self):
        for alignment in self.alignments[1:]:
            self.assertGreater(alignment["start"]["score"], 0.9)
            self.assertGreater(alignment["end"]["score"], 0.9)
            # The reference switched on at true time 0 with a nearly exact clock.
            self.assertAlmostEqual(alignment["start"]["ref_time_s"], 23.0, delta=3.0)
            self.assertAlmostEqual(alignment["end"]["ref_time_s"], 88.0, delta=3.0)

    def test_node_that_was_not_shaken_is_flagged(self):
        reference = align_logs.NodeLog(self.paths[0])
        outsider = align_logs.NodeLog(self.paths[3])
        alignment = align_logs.align_pair(reference, outsider, WINDOW_S)
        self.assertTrue(alignment["warnings"])
        self.assertLess(alignment["start"]["score"], align_logs.MIN_SCORE)

    def test_short_recording_has_no_drift_estimate(self):
        short = SimNode(0xE5, on_at_s=15.0, off_at_s=32.0, clock_error=0.0, rate_hz=416.0,
                        axes=((0, 1), (1, 1), (2, 1)))
        path = os.path.join(self.workdir.name, "SHORT.GRL")
        short.write_log(path)
        alignment = align_logs.align_pair(align_logs.NodeLog(self.paths[0]), align_logs.NodeLog(path), WINDOW_S)
        self.assertEqual(alignment["drift"], 0.0)
        self.assertTrue(any("drift" in warning for warning in alignment["warnings"]))
        offset, _ = expected_alignment(self.sims[0], short)
        self.assertAlmostEqual(alignment["offset_s"], offset, delta=0.001)

    def test_command_line_outputs(self):
        out_json = os.path.join(self.workdir.name, "alignment.json")
        csv_dir = os.path.join(self.workdir.name, "aligned")
        stdout = sys.stdout
        sys.stdout = open(os.devnull, "w")
        try:
            code = align_logs.main(self.paths[:2] + ["--window", str(WINDOW_S), "--out", out_json,
                                                     "--csv-dir", csv_dir])
        finally:
            sys.stdout.close()
            sys.stdout = stdout
        self.assertEqual(code, 0)
        with open(out_json) as handle:
            document = json.load(handle)
        self.assertEqual([node["device_id"] for node in document["nodes"]],
                         ["%016X" % sim.device_id for sim in self.sims[:2]])
        files = sorted(os.listdir(csv_dir))
        self.assertEqual(len(files), 2)

        # In the aligned files, the strongest rotation of the shared shake falls at the same
        # common time for both nodes.
        peaks = []
        for name in files:
            best_time, best_value = None, -1.0
            with open(os.path.join(csv_dir, name)) as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    common_s = float(row["t_common_us"]) / 1e6
                    if 20.5 < common_s < 25.5:
                        strength = float(row["gx_dps"]) ** 2 + float(row["gy_dps"]) ** 2 + float(row["gz_dps"]) ** 2
                        if strength > best_value:
                            best_time, best_value = common_s, strength
            peaks.append(best_time)
        self.assertAlmostEqual(peaks[0], peaks[1], delta=0.004)


class KnockAlignTest(unittest.TestCase):
    """Nodes that never move together (one on a board, say), but all feel the same knocks."""

    START_KNOCKS = (9.0, 9.7, 10.9, 11.3, 12.6)
    END_KNOCKS = (84.0, 84.45, 85.6, 86.9)

    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.TemporaryDirectory()
        knocks = cls.START_KNOCKS + cls.END_KNOCKS
        cls.sims = [
            SimNode(0x11, on_at_s=0.0, off_at_s=97.0, clock_error=20e-6, rate_hz=432.15,
                    axes=((0, 1), (1, 1), (2, 1)), takes_part=False, knocks=knocks, knock_g=5.0),
            SimNode(0x22, on_at_s=4.21734, off_at_s=98.0, clock_error=-40e-6, rate_hz=409.70,
                    axes=((1, -1), (2, 1), (0, -1)), takes_part=False, knocks=knocks, knock_g=2.5),
        ]
        cls.paths = []
        for sim in cls.sims:
            path = os.path.join(cls.workdir.name, "KNOCK_%02X.GRL" % sim.device_id)
            sim.write_log(path)
            cls.paths.append(path)

    @classmethod
    def tearDownClass(cls):
        cls.workdir.cleanup()

    def check(self, method):
        nodes, alignments = align_logs.align_files(self.paths, WINDOW_S, method=method)
        alignment = alignments[1]
        offset, drift = expected_alignment(self.sims[0], self.sims[1])
        self.assertEqual(alignment["start"]["method"], "knocks")
        self.assertEqual(alignment["start"]["knocks"], len(self.START_KNOCKS))
        self.assertEqual(alignment["end"]["knocks"], len(self.END_KNOCKS))
        self.assertEqual(alignment["warnings"], [])
        sim = self.sims[1]
        for true_s in (sim.on_at_s + 1.0, 10.0, 50.0, 86.0, sim.off_at_s):
            node_s = sim.node_time(true_s)
            want = node_s * (1.0 + drift) + offset
            self.assertAlmostEqual(align_logs.to_reference_time(alignment, node_s), want, delta=0.0005)

    def test_knocks_method(self):
        self.check("knocks")

    def test_auto_falls_back_to_knocks(self):
        self.check("auto")

    def test_movement_alone_fails(self):
        _, alignments = align_logs.align_files(self.paths, WINDOW_S, method="movement")
        self.assertTrue(alignments[1]["warnings"])


if __name__ == "__main__":
    unittest.main()
