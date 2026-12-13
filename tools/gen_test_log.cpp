// Writes a synthetic log file with the firmware's own encoder (firmware/node_logger/log_format.h),
// for tools/test_decode_log.py to read back. It imitates a node whose sensor really samples every
// 2407 microseconds, and includes the kinds of damage a real card can show.
//
// Keep the constants below in step with test_decode_log.py.
#include <cstdint>
#include <cstdio>
#include <vector>

#include "log_format.h"

namespace {

const uint64_t kStartUs = 1000000;
const uint64_t kPeriodUs = 2407;
const uint32_t kLostSets = 341;  // sets lost in the simulated buffer overrun

std::vector<uint8_t> g_file;

uint64_t trueTimeUs(uint32_t setIndex) { return kStartUs + static_cast<uint64_t>(setIndex) * kPeriodUs; }

void putInt16(std::vector<uint8_t>& out, int value) {
  const uint16_t raw = static_cast<uint16_t>(static_cast<int16_t>(value));
  out.push_back(static_cast<uint8_t>(raw));
  out.push_back(static_cast<uint8_t>(raw >> 8));
}

std::vector<uint8_t> makeSets(uint32_t firstIndex, uint16_t count) {
  std::vector<uint8_t> sets;
  for (uint32_t i = firstIndex; i < firstIndex + count; ++i) {
    putInt16(sets, static_cast<int>(i % 30000));              // gyro x
    putInt16(sets, -static_cast<int>(i % 1000));              // gyro y
    putInt16(sets, 7);                                        // gyro z
    putInt16(sets, static_cast<int>((i * 3) % 20000) - 10000); // accel x
    putInt16(sets, 100);                                      // accel y
    putInt16(sets, 2049);                                     // accel z, about 1 g
  }
  return sets;
}

void append(const uint8_t* record, size_t length) { g_file.insert(g_file.end(), record, record + length); }

// Appends one batch. `timeShiftSets` moves the true sample times, as after lost samples.
std::vector<uint8_t> encodeOneBatch(uint32_t firstIndex, uint16_t count, bool anchor, uint8_t extraFlags,
                                    uint32_t timeShiftSets, uint32_t jitterSeed) {
  grl::BatchInfo info{};
  info.firstSetIndex = firstIndex;
  info.flags = extraFlags;
  if (anchor) {
    info.flags |= grl::kBatchAnchorValid;
    info.anchorIndex = 31;
    // The interrupt is served a few microseconds late, never early.
    info.anchorUs = trueTimeUs(firstIndex + 31 + timeShiftSets) + (jitterSeed * 7) % 5;
    info.readUs = info.anchorUs + 300 + (jitterSeed % 3) * 200;
  } else {
    info.readUs = trueTimeUs(firstIndex + count - 1 + timeShiftSets) + 500;
  }
  const std::vector<uint8_t> sets = makeSets(firstIndex, count);
  std::vector<uint8_t> record(grl::kFrameOverhead + grl::kBatchFixedPayload + sets.size());
  const size_t length = grl::encodeBatch(record.data(), record.size(), info, sets.data(), count);
  record.resize(length);
  return record;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    fprintf(stderr, "usage: gen_test_log OUTPUT_FILE\n");
    return 2;
  }
  uint8_t small[64];

  grl::HeaderInfo header{};
  header.firmwareVersion = (0 << 8) | 1;
  header.deviceId = 0x0123456789ABCDEFULL;
  header.imuType = grl::kImuLsm6ds3trc;
  header.odrHzX10 = 4160;
  header.accelRangeG = 16;
  header.gyroRangeDps = 2000;
  header.accelNanoGPerLsb = 488000;
  header.gyroMicroDpsPerLsb = 70000;
  header.tickHz = 1000000;
  header.watermarkSets = 32;
  header.fileIndex = 42;
  header.resetReason = 0x00000004;
  append(small, grl::encodeHeader(small, sizeof(small), header));
  append(small, grl::encodeEvent(small, sizeof(small), kStartUs - 5000, grl::kEventLogStart, 1));

  // A record that does not fit its buffer must be refused, not written short.
  uint8_t tiny[8];
  if (grl::encodeHeader(tiny, sizeof(tiny), header) != 0) {
    fprintf(stderr, "encodeHeader accepted a buffer that is too small\n");
    return 1;
  }

  // Segment 1: 60 batches. Batch 10 was read on a timeout (20 sets, no anchor). Batch 20 is
  // damaged on the card.
  uint32_t index = 0;
  for (uint32_t k = 0; k < 60; ++k) {
    const bool timeoutRead = (k == 10);
    const uint16_t count = timeoutRead ? 20 : 32;
    std::vector<uint8_t> record = encodeOneBatch(index, count, !timeoutRead, 0, 0, k);
    if (k == 20) record[40] ^= 0x10;
    append(record.data(), record.size());
    index += count;

    if (k == 30) {
      grl::HealthInfo health{};
      health.timeUs = trueTimeUs(index);
      health.batteryMv = 3987;
      health.imuTempRaw = -2560;  // 15 degrees C
      health.flags = grl::kHealthCrystalClock;
      append(small, grl::encodeHealth(small, sizeof(small), health));
    }
    if (k == 40) {
      // Stray bytes between two records, one of them a sync byte.
      const uint8_t garbage[] = {0x00, 0xA5, 0x02, 0xFF, 0x13};
      append(garbage, sizeof(garbage));
    }
  }

  // The sensor's buffer overflows; kLostSets sets are gone and a new segment starts.
  append(small, grl::encodeEvent(small, sizeof(small), trueTimeUs(index + kLostSets), grl::kEventFifoOverrun, 1));
  for (uint32_t k = 0; k < 20; ++k) {
    const uint8_t flags = (k == 0) ? grl::kBatchDiscontinuity : 0;
    const std::vector<uint8_t> record = encodeOneBatch(index, 32, true, flags, kLostSets, k);
    append(record.data(), record.size());
    index += 32;
  }

  grl::HealthInfo health{};
  health.timeUs = trueTimeUs(index + kLostSets);
  health.batteryMv = 3950;
  health.imuTempRaw = -2816;  // 14 degrees C
  health.fifoOverruns = 1;
  health.flags = grl::kHealthCrystalClock;
  append(small, grl::encodeHealth(small, sizeof(small), health));

  // Power is cut half-way through the last record.
  const std::vector<uint8_t> last = encodeOneBatch(index, 32, true, 0, kLostSets, 99);
  append(last.data(), last.size() / 2);

  FILE* out = fopen(argv[1], "wb");
  if (out == nullptr) {
    perror("fopen");
    return 1;
  }
  const bool ok = fwrite(g_file.data(), 1, g_file.size(), out) == g_file.size();
  fclose(out);
  return ok ? 0 : 1;
}
