#!/usr/bin/env python3
"""Reads a node log file (LOGnnnnn.GRL), reports what is in it and writes the samples as CSV.

    python3 tools/decode_log.py LOG00001.GRL              # summary only
    python3 tools/decode_log.py LOG00001.GRL --csv out.csv

The format is defined in firmware/node_logger/log_format.h. Only the Python standard library
is used.

Sample times are not stored per sample. For most batches the node stores the clock value at
which the sensor's buffer reached its watermark; that pins one sample of the batch to a time
(an "anchor"). Times of all other samples are interpolated between anchors.
"""

import argparse
import array
import binascii
import bisect
import csv
import statistics
import struct
import sys

SYNC = 0xA5
REC_HEADER, REC_BATCH, REC_HEALTH, REC_EVENT = 1, 2, 3, 4
BATCH_ANCHOR_VALID = 0x01
BATCH_DISCONTINUITY = 0x02
HEALTH_CRYSTAL_CLOCK = 0x01
SET_BYTES = 12
VALUES_PER_SET = 6

EVENT_NAMES = {
    1: "log start",
    2: "sensor buffer overrun",
    3: "sensor buffer pattern not zero",
    4: "storage error",
    5: "low battery, logging stopped",
    6: "USB attached, logging stopped",
    7: "crystal clock restarted",
    8: "sensor not answering",
    9: "storage recovered",
}

HEADER_STRUCT = struct.Struct("<4sHHQBBHHHIIIHII")
BATCH_STRUCT = struct.Struct("<IQQHHBB")
HEALTH_STRUCT = struct.Struct("<QHhIIIIBB")
EVENT_STRUCT = struct.Struct("<QHI")


def crc16(data):
    """CRC-16/CCITT-FALSE, the same as grl::crc16 in the firmware."""
    return binascii.crc_hqx(data, 0xFFFF)


class Batch:
    __slots__ = ("first_index", "read_us", "anchor_us", "anchor_index", "flags", "count", "values")

    def __init__(self, first_index, read_us, anchor_us, anchor_index, flags, count, values):
        self.first_index = first_index
        self.read_us = read_us
        self.anchor_us = anchor_us
        self.anchor_index = anchor_index
        self.flags = flags
        self.count = count
        self.values = values  # array of int16: gx, gy, gz, ax, ay, az for each set in turn

    @property
    def has_anchor(self):
        return bool(self.flags & BATCH_ANCHOR_VALID) and self.anchor_index < self.count


class Log:
    def __init__(self):
        self.header = None
        self.batches = []
        self.health = []  # dicts
        self.events = []  # (time_us, code, arg)
        self.damaged_stretches = 0  # unreadable stretches that were followed by a good record
        self.skipped_bytes = 0      # bytes inside those stretches and the tail
        self.truncated_tail = False  # the file ends inside a record, as after a power cut


def parse_bytes(data):
    """Parses the content of a log file. Damaged stretches are skipped, never fatal."""
    log = Log()
    position = 0
    size = len(data)
    in_sync = True
    while position < size:
        end = 0
        if data[position] == SYNC and position + 6 <= size:
            length = data[position + 2] | (data[position + 3] << 8)
            end = position + 4 + length + 2
            if end > size or crc16(data[position + 1:end - 2]) != (data[end - 2] | (data[end - 1] << 8)):
                end = 0
        if end:
            if not in_sync:
                log.damaged_stretches += 1
                in_sync = True
            _store_record(log, data[position + 1], data[position + 4:end - 2])
            position = end
            continue
        # Not a record: move to the next byte that could start one.
        in_sync = False
        following = data.find(SYNC, position + 1)
        if following < 0:
            following = size
        log.skipped_bytes += following - position
        position = following
    log.truncated_tail = not in_sync
    return log


def parse_file(path):
    with open(path, "rb") as handle:
        return parse_bytes(handle.read())


def _store_record(log, record_type, payload):
    if record_type == REC_HEADER:
        if len(payload) < HEADER_STRUCT.size:
            return
        fields = HEADER_STRUCT.unpack_from(payload)
        if fields[0] != b"GRL1" or log.header is not None:
            return
        log.header = {
            "format_version": fields[1],
            "firmware": "%d.%d" % (fields[2] >> 8, fields[2] & 0xFF),
            "device_id": "%016X" % fields[3],
            "imu_type": fields[4],
            "odr_hz": fields[6] / 10.0,
            "accel_range_g": fields[7],
            "gyro_range_dps": fields[8],
            "accel_g_per_lsb": fields[9] / 1e9,
            "gyro_dps_per_lsb": fields[10] / 1e6,
            "tick_hz": fields[11],
            "watermark_sets": fields[12],
            "file_index": fields[13],
            "reset_reason": fields[14],
        }
    elif record_type == REC_BATCH:
        if len(payload) < BATCH_STRUCT.size:
            return
        first_index, read_us, anchor_us, anchor_index, count, flags, _ = BATCH_STRUCT.unpack_from(payload)
        body = payload[BATCH_STRUCT.size:]
        if len(body) != count * SET_BYTES:
            return
        values = array.array("h")
        values.frombytes(body)
        if sys.byteorder == "big":
            values.byteswap()
        log.batches.append(Batch(first_index, read_us, anchor_us, anchor_index, flags, count, values))
    elif record_type == REC_HEALTH:
        if len(payload) < HEALTH_STRUCT.size:
            return
        fields = HEALTH_STRUCT.unpack_from(payload)
        log.health.append({
            "time_us": fields[0],
            "battery_mv": fields[1],
            "imu_temp_c": 25.0 + fields[2] / 256.0,
            "fifo_overruns": fields[3],
            "storage_errors": fields[4],
            "dropped_sets": fields[5],
            "imu_bus_errors": fields[6],
            "crystal_clock": bool(fields[7] & HEALTH_CRYSTAL_CLOCK),
        })
    elif record_type == REC_EVENT:
        if len(payload) >= EVENT_STRUCT.size:
            log.events.append(EVENT_STRUCT.unpack_from(payload))
    # Any other type is a record from newer firmware: a valid frame whose content is ignored.


class Segment:
    """A stretch of batches with an unbroken sample count, and the clock that times it.

    The sample index counts every set the node read from the sensor, stored or not, so a hole in
    the indices (a damaged record, a failed write) does not disturb the timing of what follows.
    """

    def __init__(self, batches, nominal_period_us):
        self.batches = batches
        self.set_count = sum(batch.count for batch in batches)
        self.first_index = batches[0].first_index
        self.last_index = batches[-1].first_index + batches[-1].count - 1
        self.missing_sets = (self.last_index - self.first_index + 1) - self.set_count

        anchors = [(b.first_index + b.anchor_index, b.anchor_us) for b in batches if b.has_anchor]
        self.anchor_count = len(anchors)
        if not anchors:
            # No anchor at all: fall back to when each batch was read, which is later than its
            # newest sample by up to one sample period plus the node's reaction time.
            anchors = [(b.first_index + b.count - 1, b.read_us) for b in batches if b.count]
        self._indices = [index for index, _ in anchors]
        self._times = [time for _, time in anchors]
        self.period_us = nominal_period_us
        if len(anchors) >= 2 and self._indices[-1] > self._indices[0]:
            self.period_us = (self._times[-1] - self._times[0]) / (self._indices[-1] - self._indices[0])

    def time_of(self, index):
        """Clock value, in microseconds, at which sample `index` was taken."""
        indices, times = self._indices, self._times
        if not indices:
            return (index - self.first_index) * self.period_us
        k = bisect.bisect_right(indices, index) - 1
        if k < 0:
            return times[0] + (index - indices[0]) * self.period_us
        if k >= len(indices) - 1:
            return times[-1] + (index - indices[-1]) * self.period_us
        span = indices[k + 1] - indices[k]
        return times[k] + (index - indices[k]) * (times[k + 1] - times[k]) / span

    def anchor_jitter(self):
        """How far each anchor lies from the straight line through its two neighbours.

        Slow drift of the sensor's sample rate cancels out here, so what remains is timing noise.
        An anchor tied to the wrong sample would stand out by hundreds of microseconds.
        """
        if self.anchor_count < 3:
            return []
        i, t = self._indices, self._times
        return [t[k] - (t[k - 1] + (i[k] - i[k - 1]) * (t[k + 1] - t[k - 1]) / (i[k + 1] - i[k - 1]))
                for k in range(1, len(i) - 1)]

    def rate_at_ends(self):
        """Sample rate in Hz over the first and the last tenth of the anchors, or None."""
        if self.anchor_count < 20:
            return None
        i, t = self._indices, self._times
        n = len(i) // 10
        return ((i[n] - i[0]) * 1e6 / (t[n] - t[0]), (i[-1] - i[-1 - n]) * 1e6 / (t[-1] - t[-1 - n]))

    def read_lags(self):
        """For each batch, how long after its newest sample the node started reading it."""
        return [b.read_us - self.time_of(b.first_index + b.count - 1) for b in self.batches if b.count]

    def samples(self):
        """Yields (index, time_us, gx, gy, gz, ax, ay, az) with raw sensor counts."""
        for batch in self.batches:
            values = batch.values
            for offset in range(batch.count):
                base = offset * VALUES_PER_SET
                index = batch.first_index + offset
                yield (index, self.time_of(index)) + tuple(values[base:base + VALUES_PER_SET])


def split_segments(log):
    nominal_period_us = 1e6 / log.header["odr_hz"] if log.header and log.header["odr_hz"] else 1e6 / 416.0
    groups = []
    current = []
    for batch in log.batches:
        if batch.count == 0:
            continue
        restart = batch.flags & BATCH_DISCONTINUITY or (current and batch.first_index <= current[-1].first_index)
        if current and restart:
            groups.append(current)
            current = []
        current.append(batch)
    if current:
        groups.append(current)
    return [Segment(group, nominal_period_us) for group in groups]


def summarize(log, segments, out=sys.stdout):
    def line(text=""):
        print(text, file=out)

    if log.header is None:
        line("No valid header record found.")
    else:
        h = log.header
        line("device %s   firmware %s   file index %d" % (h["device_id"], h["firmware"], h["file_index"]))
        line("nominal rate %.1f Hz   accel +-%d g   gyro +-%d dps   watermark %d sets" %
             (h["odr_hz"], h["accel_range_g"], h["gyro_range_dps"], h["watermark_sets"]))

    line("records: %d batches, %d health, %d events" % (len(log.batches), len(log.health), len(log.events)))
    line("damage:  %d damaged stretch(es), %d bytes skipped%s" %
         (log.damaged_stretches, log.skipped_bytes, ", file ends mid-record" if log.truncated_tail else ""))
    line("samples: %d sets in %d segment(s)" % (sum(s.set_count for s in segments), len(segments)))

    for number, segment in enumerate(segments, start=1):
        duration = (segment.time_of(segment.last_index) - segment.time_of(segment.first_index)) / 1e6
        rate = 1e6 / segment.period_us if segment.period_us > 0 else 0.0
        timing = "%d anchors" % segment.anchor_count if segment.anchor_count else "NO ANCHORS (read times used)"
        line("segment %d: %d sets, %.2f s, measured rate %.3f Hz, %d sets missing, %s" %
             (number, segment.set_count, duration, rate, segment.missing_sets, timing))
        jitter = segment.anchor_jitter()
        if jitter:
            line("  time-mark jitter: %.0f us standard deviation, %.0f us worst" %
                 (statistics.pstdev(jitter), max(abs(j) for j in jitter)))
        ends = segment.rate_at_ends()
        if ends:
            line("  sample rate at start %.3f Hz, at end %.3f Hz" % ends)
        if segment.anchor_count:
            # How promptly the node empties the sensor's buffer. It says nothing about whether
            # the anchors are right: for a batch that ends at its anchor sample, it is simply
            # the delay between the sensor's interrupt and the read.
            lags = segment.read_lags()
            line("  buffer read started %.0f to %.0f us after the newest sample (median %.0f)" %
                 (min(lags), max(lags), statistics.median(lags)))

    if log.health:
        batteries = [h["battery_mv"] for h in log.health if h["battery_mv"]]
        temperatures = [h["imu_temp_c"] for h in log.health]
        last = log.health[-1]
        if batteries:
            line("battery: %d to %d mV (scale not confirmed)" % (min(batteries), max(batteries)))
        line("sensor temperature: %.1f to %.1f C" % (min(temperatures), max(temperatures)))
        line("counters at end: %d overruns, %d storage errors, %d dropped sets, %d bus errors" %
             (last["fifo_overruns"], last["storage_errors"], last["dropped_sets"], last["imu_bus_errors"]))
        if not all(h["crystal_clock"] for h in log.health):
            line("WARNING: the clock was not on the crystal for part of this file")
    for time_us, code, arg in log.events:
        line("event at %.3f s: %s (%d)" % (time_us / 1e6, EVENT_NAMES.get(code, "code %d" % code), arg))


def write_csv(log, segments, path):
    accel_scale = log.header["accel_g_per_lsb"] if log.header else 0.000488
    gyro_scale = log.header["gyro_dps_per_lsb"] if log.header else 0.07
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["segment", "set_index", "t_us", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps"])
        for number, segment in enumerate(segments, start=1):
            for index, time_us, gx, gy, gz, ax, ay, az in segment.samples():
                writer.writerow([number, index, "%.1f" % time_us,
                                 "%.5f" % (ax * accel_scale), "%.5f" % (ay * accel_scale), "%.5f" % (az * accel_scale),
                                 "%.4f" % (gx * gyro_scale), "%.4f" % (gy * gyro_scale), "%.4f" % (gz * gyro_scale)])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Decode a GlitchRun node log file.")
    parser.add_argument("log", help="path to a LOGnnnnn.GRL file")
    parser.add_argument("--csv", help="write all samples to this CSV file")
    args = parser.parse_args(argv)

    log = parse_file(args.log)
    segments = split_segments(log)
    summarize(log, segments)
    if args.csv:
        write_csv(log, segments, args.csv)
        print("wrote %s" % args.csv)
    return 0 if log.header is not None else 1


if __name__ == "__main__":
    sys.exit(main())
