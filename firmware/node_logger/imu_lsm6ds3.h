// Driver for the LSM6DS3TR-C motion sensor on the XIAO nRF52840 Sense, used through its internal
// sample buffer (FIFO): the sensor samples by itself at a fixed rate and the node reads batches.
#pragma once

#include <Arduino.h>

namespace imu {

// Settings this driver programs, recorded in every log file's header.
constexpr uint16_t kOdrHzX10 = 4160;            // 416 Hz
constexpr uint16_t kAccelRangeG = 16;
constexpr uint16_t kGyroRangeDps = 2000;
constexpr uint32_t kAccelNanoGPerLsb = 488000;  // 0.488 mg per count at +-16 g
constexpr uint32_t kGyroMicroDpsPerLsb = 70000; // 70 mdps per count at +-2000 dps

struct FifoStatus {
  uint16_t words;    // unread 16-bit words in the buffer; one sample set is six words
  uint16_t pattern;  // position of the next word within a set; 0 means a set starts next
  bool overrun;      // the buffer overflowed and old samples were overwritten
};

// Powers the sensor, checks its identity and starts buffered sampling. Returns false if the
// sensor does not answer or is not the expected part.
bool begin(uint16_t watermarkSets);

// Powers the sensor and reports whether it identifies itself. Used by the docked self-check.
bool probe(uint8_t* whoAmI);

bool readFifoStatus(FifoStatus* status);

// Reads `setCount` whole sample sets (12 bytes each: gyro x, y, z then accel x, y, z).
bool readFifoSets(uint8_t* destination, uint16_t setCount);

// Empties the buffer and restarts it, which restores set alignment after an overrun.
bool resetFifo();

// Raw temperature: 256 counts per degree C, zero at 25 degrees C.
bool readTemperatureRaw(int16_t* raw);

// One immediate accelerometer reading in counts, for the docked self-check.
bool readAccelRaw(int16_t xyz[3]);

void powerOff();

uint32_t busErrors();

}  // namespace imu
