#!/usr/bin/env python3
"""Round-trip test of the log format: the firmware's encoder writes, the laptop decoder reads.

    python3 tools/test_decode_log.py

It compiles tools/gen_test_log.cpp (which includes firmware/node_logger/log_format.h) with the
C++ compiler named by $CXX, or `c++`, runs it, and checks what decode_log.py makes of the file.
This tests the format and the decoder. It does not test the firmware on a board.
"""

import csv
import io
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import decode_log  # noqa: E402

# Keep in step with gen_test_log.cpp.
START_US = 1000000
PERIOD_US = 2407
LOST_SETS = 341
SEGMENT_1_SETS = 59 * 32 + 20 - 32  # 60 batches, one of 20 sets, one damaged
SEGMENT_2_SETS = 20 * 32


def expected_values(index):
    return (index % 30000, -(index % 1000), 7, (index * 3) % 20000 - 10000, 100, 2049)


class DecodeLogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workdir = tempfile.TemporaryDirectory()
        generator = os.path.join(cls.workdir.name, "gen_test_log")
        cls.log_path = os.path.join(cls.workdir.name, "LOG00042.GRL")
        subprocess.run(
            [os.environ.get("CXX", "c++"), "-std=c++11", "-Wall", "-Wextra", "-Werror",
             "-I", os.path.join(HERE, "..", "firmware", "node_logger"),
             os.path.join(HERE, "gen_test_log.cpp"), "-o", generator],
            check=True)
        subprocess.run([generator, cls.log_path], check=True)
        cls.log = decode_log.parse_file(cls.log_path)
        cls.segments = decode_log.split_segments(cls.log)

    @classmethod
    def tearDownClass(cls):
        cls.workdir.cleanup()

    def test_crc_matches_the_published_check_value(self):
        self.assertEqual(decode_log.crc16(b"123456789"), 0x29B1)

    def test_header(self):
        header = self.log.header
        self.assertEqual(header["format_version"], 1)
        self.assertEqual(header["firmware"], "0.1")
        self.assertEqual(header["device_id"], "0123456789ABCDEF")
        self.assertEqual(header["odr_hz"], 416.0)
        self.assertEqual(header["accel_range_g"], 16)
        self.assertEqual(header["gyro_range_dps"], 2000)
        self.assertAlmostEqual(header["accel_g_per_lsb"], 0.000488)
        self.assertAlmostEqual(header["gyro_dps_per_lsb"], 0.07)
        self.assertEqual(header["tick_hz"], 1000000)
        self.assertEqual(header["watermark_sets"], 32)
        self.assertEqual(header["file_index"], 42)
        self.assertEqual(header["reset_reason"], 4)

    def test_damage_is_skipped_and_counted(self):
        # The damaged batch and the stray bytes; the cut-off last record is the tail.
        self.assertEqual(self.log.damaged_stretches, 2)
        self.assertTrue(self.log.truncated_tail)
        self.assertEqual(len(self.log.batches), 59 + 20)

    def test_health_and_events(self):
        self.assertEqual(len(self.log.health), 2)
        first, last = self.log.health
        self.assertEqual(first["battery_mv"], 3987)
        self.assertAlmostEqual(first["imu_temp_c"], 15.0)
        self.assertTrue(first["crystal_clock"])
        self.assertEqual(last["fifo_overruns"], 1)
        self.assertAlmostEqual(last["imu_temp_c"], 14.0)
        self.assertEqual([(code, arg) for _, code, arg in self.log.events], [(1, 1), (2, 1)])
        self.assertEqual(self.log.events[0][0], START_US - 5000)

    def test_segments(self):
        self.assertEqual(len(self.segments), 2)
        first, second = self.segments
        self.assertEqual(first.set_count, SEGMENT_1_SETS)
        self.assertEqual(first.missing_sets, 32)
        self.assertEqual(first.anchor_count, 58)
        self.assertEqual(second.set_count, SEGMENT_2_SETS)
        self.assertEqual(second.missing_sets, 0)
        self.assertEqual(second.anchor_count, 20)
        self.assertEqual(second.first_index, first.last_index + 1)

    def test_sample_values_survive(self):
        seen = 0
        for segment in self.segments:
            for sample in segment.samples():
                self.assertEqual(sample[2:], expected_values(sample[0]))
                seen += 1
        self.assertEqual(seen, SEGMENT_1_SETS + SEGMENT_2_SETS)

    def test_sample_times_are_reconstructed(self):
        # Anchors carry up to 4 us of simulated interrupt delay, so 10 us is the bound.
        for segment, shift in zip(self.segments, (0, LOST_SETS)):
            worst = 0.0
            for sample in segment.samples():
                true_us = START_US + (sample[0] + shift) * PERIOD_US
                worst = max(worst, abs(sample[1] - true_us))
            self.assertLess(worst, 10.0)
            self.assertAlmostEqual(segment.period_us, PERIOD_US, delta=0.05)

    def test_anchor_jitter_and_rate(self):
        for segment in self.segments:
            jitter = segment.anchor_jitter()
            self.assertEqual(len(jitter), segment.anchor_count - 2)
            # Simulated interrupt delay is 0 to 4 us, so neighbours disagree by a few us at most.
            self.assertLess(max(abs(j) for j in jitter), 5.0)
        start, end = self.segments[0].rate_at_ends()
        self.assertAlmostEqual(start, 1e6 / PERIOD_US, delta=0.01)
        self.assertAlmostEqual(end, 1e6 / PERIOD_US, delta=0.01)

    def test_misnumbered_anchor_stands_out(self):
        segment = self.segments[0]
        batch = next(b for b in segment.batches[5:] if b.has_anchor)
        batch.anchor_index -= 1
        try:
            shifted = decode_log.Segment(segment.batches, 1e6 / 416.0)
            self.assertGreater(max(abs(j) for j in shifted.anchor_jitter()), PERIOD_US * 0.4)
        finally:
            batch.anchor_index += 1

    def test_read_lag_diagnostic(self):
        for segment in self.segments:
            lags = segment.read_lags()
            self.assertGreater(min(lags), 250)
            self.assertLess(max(lags), 750)

    def test_segment_without_anchors_uses_read_times(self):
        batches = [b for b in self.segments[1].batches]
        for batch in batches:
            batch.flags &= ~decode_log.BATCH_ANCHOR_VALID
        try:
            segment = decode_log.Segment(batches, 1e6 / 416.0)
            self.assertEqual(segment.anchor_count, 0)
            index = segment.first_index + 100
            true_us = START_US + (index + LOST_SETS) * PERIOD_US
            # Read times trail the newest sample by 300 to 700 us in the synthetic file.
            self.assertLess(abs(segment.time_of(index) - true_us), 800)
        finally:
            for batch in batches:
                batch.flags |= decode_log.BATCH_ANCHOR_VALID

    def test_summary_and_csv(self):
        text = io.StringIO()
        decode_log.summarize(self.log, self.segments, out=text)
        self.assertIn("device 0123456789ABCDEF", text.getvalue())
        self.assertIn("file ends mid-record", text.getvalue())
        self.assertIn("sensor buffer overrun", text.getvalue())

        csv_path = os.path.join(self.workdir.name, "out.csv")
        decode_log.write_csv(self.log, self.segments, csv_path)
        with open(csv_path, newline="") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(len(rows), 1 + SEGMENT_1_SETS + SEGMENT_2_SETS)
        self.assertEqual(rows[1][:3], ["1", "0", "%.1f" % START_US])
        self.assertEqual(rows[1][5], "%.5f" % (2049 * 0.000488))

    def test_empty_and_garbage_input(self):
        self.assertIsNone(decode_log.parse_bytes(b"").header)
        log = decode_log.parse_bytes(bytes([0xA5]) * 50 + b"\x00\x01\x02")
        self.assertEqual(log.batches, [])
        self.assertTrue(log.truncated_tail)
        self.assertEqual(decode_log.split_segments(log), [])


if __name__ == "__main__":
    unittest.main()
