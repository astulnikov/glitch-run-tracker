// The log file format written by a node, version 1.
//
// This header has no Arduino dependency on purpose: the same code is compiled on a laptop by
// tools/test_decode_log.py, which writes a file with it and reads that file back with
// tools/decode_log.py. Change the format here, in the decoder and in docs/firmware.md together.
//
// A file is a sequence of records. Every record is framed the same way:
//
//   offset  size  field
//   0       1     sync byte 0xA5
//   1       1     record type (RecordType)
//   2       2     payload length in bytes, little-endian
//   4       n     payload
//   4+n     2     CRC-16/CCITT-FALSE over bytes 1 .. 3+n (type, length, payload), little-endian
//
// All multi-byte values are little-endian. A reader that meets a bad sync byte or a bad CRC
// scans forward for the next sync byte, so a power cut costs the last record only.
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <string.h>

namespace grl {

constexpr uint8_t kSync = 0xA5;
constexpr uint16_t kFormatVersion = 1;
constexpr size_t kFrameOverhead = 6;  // sync, type, length, CRC

// One motion sample set as the sensor's buffer delivers it: gyro x, y, z then accel x, y, z,
// each a signed 16-bit value, 12 bytes in all.
constexpr size_t kSetBytes = 12;

enum RecordType : uint8_t {
  kHeader = 0x01,
  kImuBatch = 0x02,
  kHealth = 0x03,
  kEvent = 0x04,
};

enum ImuType : uint8_t {
  kImuLsm6ds3trc = 1,
};

// Flags of an ImuBatch record.
constexpr uint8_t kBatchAnchorValid = 0x01;    // anchorUs and anchorIndex are meaningful
constexpr uint8_t kBatchDiscontinuity = 0x02;  // samples were lost before this batch

// Flags of a Health record.
constexpr uint8_t kHealthCrystalClock = 0x01;  // the timestamp clock runs from the crystal

enum EventCode : uint16_t {
  kEventLogStart = 1,
  kEventFifoOverrun = 2,     // the sensor's buffer overflowed; arg = overruns so far
  kEventFifoRealign = 3,     // the buffer did not report a set boundary where one was expected; arg = pattern
  kEventStorageError = 4,    // reserved: a failed write cannot be logged, see the Health counters
  kEventLowBattery = 5,      // logging stops; arg = millivolts
  kEventUsbAttached = 6,     // logging stops because USB power appeared
  kEventClockRestart = 7,    // the crystal clock had stopped and was restarted
  kEventImuError = 8,        // the sensor stopped answering; arg = bus errors so far
  kEventStorageRecovered = 9,
};

struct HeaderInfo {
  uint16_t firmwareVersion;   // major << 8 | minor
  uint64_t deviceId;          // the chip's factory identifier
  uint8_t imuType;
  uint16_t odrHzX10;          // nominal sample rate, tenths of a hertz
  uint16_t accelRangeG;
  uint16_t gyroRangeDps;
  uint32_t accelNanoGPerLsb;  // scale of one accelerometer count
  uint32_t gyroMicroDpsPerLsb;
  uint32_t tickHz;            // resolution of every timestamp in the file
  uint16_t watermarkSets;     // buffer level that raises the sensor's interrupt
  uint32_t fileIndex;
  uint32_t resetReason;
};

struct BatchInfo {
  uint32_t firstSetIndex;  // count of sample sets logged before this batch, since power-on
  uint64_t readUs;         // clock just before the buffer level was read
  uint64_t anchorUs;       // clock when the buffer reached the watermark
  uint16_t anchorIndex;    // which set of this batch was the newest at anchorUs
  uint8_t flags;
};

struct HealthInfo {
  uint64_t timeUs;
  uint16_t batteryMv;      // 0 when not measured
  int16_t imuTempRaw;      // sensor counts: 256 per degree C, zero at 25 degrees C
  uint32_t fifoOverruns;
  uint32_t storageErrors;
  uint32_t droppedSets;    // sets read from the sensor that could not be stored
  uint32_t imuBusErrors;
  uint8_t flags;
};

constexpr size_t kHeaderPayload = 4 + 2 + 2 + 8 + 1 + 1 + 2 + 2 + 2 + 4 + 4 + 4 + 2 + 4 + 4;
constexpr size_t kBatchFixedPayload = 4 + 8 + 8 + 2 + 2 + 1 + 1;
constexpr size_t kHealthPayload = 8 + 2 + 2 + 4 + 4 + 4 + 4 + 1 + 1;
constexpr size_t kEventPayload = 8 + 2 + 4;

inline uint16_t crc16(const uint8_t* data, size_t length, uint16_t crc = 0xFFFF) {
  for (size_t i = 0; i < length; ++i) {
    crc ^= static_cast<uint16_t>(data[i]) << 8;
    for (int bit = 0; bit < 8; ++bit) {
      crc = (crc & 0x8000) ? static_cast<uint16_t>((crc << 1) ^ 0x1021) : static_cast<uint16_t>(crc << 1);
    }
  }
  return crc;
}

// Builds one framed record in a caller-supplied buffer.
class RecordWriter {
 public:
  RecordWriter(uint8_t* buffer, size_t capacity) : buffer_(buffer), capacity_(capacity) {}

  void begin(RecordType type) {
    length_ = 0;
    overflow_ = false;
    put8(kSync);
    put8(type);
    put16(0);  // the payload length, filled in by finish()
  }

  void put8(uint8_t value) {
    if (length_ + 1 > capacity_) {
      overflow_ = true;
      return;
    }
    buffer_[length_++] = value;
  }

  void put16(uint16_t value) {
    put8(static_cast<uint8_t>(value));
    put8(static_cast<uint8_t>(value >> 8));
  }

  void put32(uint32_t value) {
    put16(static_cast<uint16_t>(value));
    put16(static_cast<uint16_t>(value >> 16));
  }

  void put64(uint64_t value) {
    put32(static_cast<uint32_t>(value));
    put32(static_cast<uint32_t>(value >> 32));
  }

  void putBytes(const uint8_t* data, size_t count) {
    if (length_ + count > capacity_) {
      overflow_ = true;
      return;
    }
    memcpy(buffer_ + length_, data, count);
    length_ += count;
  }

  // Returns the size of the whole record, or 0 if it did not fit in the buffer.
  size_t finish() {
    if (overflow_ || length_ < 4 || length_ + 2 > capacity_) return 0;
    const size_t payload = length_ - 4;
    if (payload > 0xFFFF) return 0;
    buffer_[2] = static_cast<uint8_t>(payload);
    buffer_[3] = static_cast<uint8_t>(payload >> 8);
    const uint16_t crc = crc16(buffer_ + 1, length_ - 1);
    buffer_[length_++] = static_cast<uint8_t>(crc);
    buffer_[length_++] = static_cast<uint8_t>(crc >> 8);
    return length_;
  }

 private:
  uint8_t* buffer_;
  size_t capacity_;
  size_t length_ = 0;
  bool overflow_ = false;
};

inline size_t encodeHeader(uint8_t* out, size_t capacity, const HeaderInfo& info) {
  RecordWriter w(out, capacity);
  w.begin(kHeader);
  w.putBytes(reinterpret_cast<const uint8_t*>("GRL1"), 4);
  w.put16(kFormatVersion);
  w.put16(info.firmwareVersion);
  w.put64(info.deviceId);
  w.put8(info.imuType);
  w.put8(0);  // reserved
  w.put16(info.odrHzX10);
  w.put16(info.accelRangeG);
  w.put16(info.gyroRangeDps);
  w.put32(info.accelNanoGPerLsb);
  w.put32(info.gyroMicroDpsPerLsb);
  w.put32(info.tickHz);
  w.put16(info.watermarkSets);
  w.put32(info.fileIndex);
  w.put32(info.resetReason);
  return w.finish();
}

// `sets` holds setCount sample sets exactly as read from the sensor's buffer.
inline size_t encodeBatch(uint8_t* out, size_t capacity, const BatchInfo& info, const uint8_t* sets,
                          uint16_t setCount) {
  RecordWriter w(out, capacity);
  w.begin(kImuBatch);
  w.put32(info.firstSetIndex);
  w.put64(info.readUs);
  w.put64(info.anchorUs);
  w.put16(info.anchorIndex);
  w.put16(setCount);
  w.put8(info.flags);
  w.put8(0);  // reserved
  w.putBytes(sets, static_cast<size_t>(setCount) * kSetBytes);
  return w.finish();
}

inline size_t encodeHealth(uint8_t* out, size_t capacity, const HealthInfo& info) {
  RecordWriter w(out, capacity);
  w.begin(kHealth);
  w.put64(info.timeUs);
  w.put16(info.batteryMv);
  w.put16(static_cast<uint16_t>(info.imuTempRaw));
  w.put32(info.fifoOverruns);
  w.put32(info.storageErrors);
  w.put32(info.droppedSets);
  w.put32(info.imuBusErrors);
  w.put8(info.flags);
  w.put8(0);  // reserved
  return w.finish();
}

inline size_t encodeEvent(uint8_t* out, size_t capacity, uint64_t timeUs, EventCode code, uint32_t arg) {
  RecordWriter w(out, capacity);
  w.begin(kEvent);
  w.put64(timeUs);
  w.put16(code);
  w.put32(arg);
  return w.finish();
}

}  // namespace grl
