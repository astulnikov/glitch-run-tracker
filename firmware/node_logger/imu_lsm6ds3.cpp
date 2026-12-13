#include "imu_lsm6ds3.h"

#include <Wire.h>
#include <nrf.h>

#include "config.h"

// Register addresses and field values below were checked against ST's own driver header
// (STMicroelectronics/lsm6ds3tr-c-pid, lsm6ds3tr-c_reg.h).
namespace {

constexpr uint8_t kRegFifoCtrl1 = 0x06;  // watermark, low byte, in words
constexpr uint8_t kRegFifoCtrl2 = 0x07;  // watermark, high bits
constexpr uint8_t kRegFifoCtrl3 = 0x08;  // which sensors go into the buffer
constexpr uint8_t kRegFifoCtrl5 = 0x0A;  // buffer rate and mode
constexpr uint8_t kRegInt1Ctrl = 0x0D;
constexpr uint8_t kRegWhoAmI = 0x0F;
constexpr uint8_t kRegCtrl1Xl = 0x10;
constexpr uint8_t kRegCtrl2G = 0x11;
constexpr uint8_t kRegCtrl3C = 0x12;
constexpr uint8_t kRegOutTempL = 0x20;
constexpr uint8_t kRegOutXLXl = 0x28;
constexpr uint8_t kRegFifoStatus1 = 0x3A;
constexpr uint8_t kRegFifoDataOutL = 0x3E;

constexpr uint8_t kWhoAmIValue = 0x6A;

constexpr uint8_t kOdr416Hz = 6;
constexpr uint8_t kCtrl1Xl = (kOdr416Hz << 4) | (1 << 2);      // 416 Hz, +-16 g
constexpr uint8_t kCtrl2G = (kOdr416Hz << 4) | (6 << 1);       // 416 Hz, +-2000 dps
constexpr uint8_t kCtrl3C = 0x40 | 0x04;                       // block data update, auto-increment
constexpr uint8_t kCtrl3CReset = 0x01;
constexpr uint8_t kFifoCtrl3 = (1 << 3) | 1;                   // gyro and accel, every sample
constexpr uint8_t kFifoCtrl5Bypass = 0x00;
constexpr uint8_t kFifoCtrl5Stream = (kOdr416Hz << 3) | 6;     // 416 Hz, continuous mode
constexpr uint8_t kInt1FifoThreshold = 0x08;

constexpr uint16_t kWordsPerSet = 6;
constexpr uint8_t kSetBytes = 12;
// The core's I2C receive buffer holds 64 bytes, so the buffer is read five sets at a time.
constexpr uint16_t kSetsPerTransfer = 5;

uint32_t g_busErrors = 0;

bool writeRegister(uint8_t reg, uint8_t value) {
  Wire1.beginTransmission(IMU_I2C_ADDRESS);
  Wire1.write(reg);
  Wire1.write(value);
  if (Wire1.endTransmission() != 0) {
    ++g_busErrors;
    return false;
  }
  return true;
}

bool readRegisters(uint8_t reg, uint8_t* destination, uint8_t count) {
  Wire1.beginTransmission(IMU_I2C_ADDRESS);
  Wire1.write(reg);
  if (Wire1.endTransmission(false) != 0) {
    ++g_busErrors;
    return false;
  }
  if (Wire1.requestFrom(static_cast<uint8_t>(IMU_I2C_ADDRESS), static_cast<size_t>(count)) != count) {
    ++g_busErrors;
    return false;
  }
  for (uint8_t i = 0; i < count; ++i) destination[i] = static_cast<uint8_t>(Wire1.read());
  return true;
}

// The sensor is powered from a processor pin. Users of this board report that the pin needs
// high drive strength to supply the sensor reliably (not confirmed here), so it is configured
// through the port registers: the Arduino pinMode() call only offers standard drive.
void setPowerPin(bool on) {
  const uint32_t pin = g_ADigitalPinMap[PIN_LSM6DS3TR_C_POWER];
  NRF_GPIO_Type* port = (pin >= 32) ? NRF_P1 : NRF_P0;
  const uint32_t bit = pin & 31;
  port->PIN_CNF[bit] = (GPIO_PIN_CNF_DIR_Output << GPIO_PIN_CNF_DIR_Pos) |
                       (GPIO_PIN_CNF_INPUT_Disconnect << GPIO_PIN_CNF_INPUT_Pos) |
                       (GPIO_PIN_CNF_PULL_Disabled << GPIO_PIN_CNF_PULL_Pos) |
                       (GPIO_PIN_CNF_DRIVE_H0H1 << GPIO_PIN_CNF_DRIVE_Pos) |
                       (GPIO_PIN_CNF_SENSE_Disabled << GPIO_PIN_CNF_SENSE_Pos);
  if (on) {
    port->OUTSET = 1UL << bit;
  } else {
    port->OUTCLR = 1UL << bit;
  }
}

void powerOnAndStartBus() {
  setPowerPin(true);
  delay(50);  // the sensor needs about 15 ms after power-up before it answers
  Wire1.begin();
  Wire1.setClock(400000);
}

}  // namespace

namespace imu {

bool probe(uint8_t* whoAmI) {
  powerOnAndStartBus();
  uint8_t value = 0;
  if (!readRegisters(kRegWhoAmI, &value, 1)) return false;
  if (whoAmI != nullptr) *whoAmI = value;
  return value == kWhoAmIValue;
}

bool begin(uint16_t watermarkSets) {
  if (!probe(nullptr)) return false;

  // Start from the sensor's power-on state.
  if (!writeRegister(kRegCtrl3C, kCtrl3CReset)) return false;
  delay(20);

  const uint16_t watermarkWords = watermarkSets * kWordsPerSet;
  bool ok = writeRegister(kRegCtrl3C, kCtrl3C);
  ok = ok && writeRegister(kRegFifoCtrl5, kFifoCtrl5Bypass);
  ok = ok && writeRegister(kRegFifoCtrl1, static_cast<uint8_t>(watermarkWords & 0xFF));
  ok = ok && writeRegister(kRegFifoCtrl2, static_cast<uint8_t>((watermarkWords >> 8) & 0x07));
  ok = ok && writeRegister(kRegFifoCtrl3, kFifoCtrl3);
  ok = ok && writeRegister(kRegInt1Ctrl, kInt1FifoThreshold);
  ok = ok && writeRegister(kRegCtrl1Xl, kCtrl1Xl);
  ok = ok && writeRegister(kRegCtrl2G, kCtrl2G);
  ok = ok && writeRegister(kRegFifoCtrl5, kFifoCtrl5Stream);
  return ok;
}

bool readFifoStatus(FifoStatus* status) {
  uint8_t raw[4];
  if (!readRegisters(kRegFifoStatus1, raw, 4)) return false;
  status->words = static_cast<uint16_t>(raw[0] | ((raw[1] & 0x07) << 8));
  status->overrun = (raw[1] & 0x40) != 0;
  status->pattern = static_cast<uint16_t>(raw[2] | ((raw[3] & 0x03) << 8));
  return true;
}

bool readFifoSets(uint8_t* destination, uint16_t setCount) {
  while (setCount > 0) {
    const uint16_t sets = (setCount > kSetsPerTransfer) ? kSetsPerTransfer : setCount;
    // In a multi-byte read the sensor steps between the two buffer output registers by itself,
    // so one transfer returns consecutive words.
    if (!readRegisters(kRegFifoDataOutL, destination, static_cast<uint8_t>(sets * kSetBytes))) return false;
    destination += sets * kSetBytes;
    setCount -= sets;
  }
  return true;
}

bool resetFifo() {
  // Switching to bypass mode empties the buffer; switching back restarts it at a set boundary.
  bool ok = writeRegister(kRegFifoCtrl5, kFifoCtrl5Bypass);
  ok = ok && writeRegister(kRegFifoCtrl5, kFifoCtrl5Stream);
  return ok;
}

bool readTemperatureRaw(int16_t* raw) {
  uint8_t bytes[2];
  if (!readRegisters(kRegOutTempL, bytes, 2)) return false;
  *raw = static_cast<int16_t>(bytes[0] | (bytes[1] << 8));
  return true;
}

bool readAccelRaw(int16_t xyz[3]) {
  uint8_t bytes[6];
  if (!readRegisters(kRegOutXLXl, bytes, 6)) return false;
  for (int axis = 0; axis < 3; ++axis) {
    xyz[axis] = static_cast<int16_t>(bytes[2 * axis] | (bytes[2 * axis + 1] << 8));
  }
  return true;
}

void powerOff() {
  Wire1.end();
  setPowerPin(false);
}

uint32_t busErrors() { return g_busErrors; }

}  // namespace imu
