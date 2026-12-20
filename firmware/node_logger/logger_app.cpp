// The node logger's behaviour: start-up, the logging loop and the docked (USB) loop.
// It lives in a plain C++ file, not in the sketch, so the Arduino build does not rewrite it.

#include <Adafruit_TinyUSB.h>
#include <nrf.h>

#include "config.h"
#include "imu_lsm6ds3.h"
#include "log_format.h"
#include "logger_app.h"
#include "status_led.h"
#include "storage.h"
#include "timebase.h"
#include "usb_drive.h"

namespace {

enum Mode : uint8_t { kModeDocked, kModeLogging };
Mode g_mode = kModeLogging;

// Set by the sensor's interrupt: the clock at the moment its buffer reached the watermark.
volatile bool g_edgeSeen = false;
volatile uint32_t g_edgeRaw = 0;

uint8_t g_sets[IMU_MAX_SETS_PER_RECORD * grl::kSetBytes];
uint8_t g_record[grl::kFrameOverhead + grl::kBatchFixedPayload + sizeof(g_sets)];
uint8_t g_small[grl::kFrameOverhead + grl::kHeaderPayload];

bool g_crystalAtStart = false;
bool g_imuOk = false;
bool g_storageOk = false;
bool g_pendingDiscontinuity = false;
uint32_t g_cardSectors = 0;

uint32_t g_setIndex = 0;
uint32_t g_fifoOverruns = 0;
uint32_t g_storageErrors = 0;
uint32_t g_droppedSets = 0;
uint32_t g_patternWarnings = 0;
uint32_t g_consecutiveImuFailures = 0;

uint64_t g_lastReadUs = 0;
// When the sensor's buffer was last read or emptied.
uint64_t g_lastDrainUs = 0;
uint32_t g_lastSyncMs = 0;
uint32_t g_lastHealthMs = 0;
uint32_t g_lastStorageRetryMs = 0;
uint32_t g_lastImuRetryMs = 0;
// What the LED reports: when samples were last stored, and whether the first ones have been
// confirmed on the card.
uint32_t g_lastStoredMs = 0;
bool g_batchStored = false;
bool g_startConfirmed = false;
uint32_t g_confirmStartMs = 0;
#if LOW_BATTERY_MV > 0
uint8_t g_lowBatteryCount = 0;
#endif

uint64_t deviceId() {
  return (static_cast<uint64_t>(NRF_FICR->DEVICEID[1]) << 32) | NRF_FICR->DEVICEID[0];
}

void onImuInterrupt() {
  g_edgeRaw = timebase::captureFromIsr();
  g_edgeSeen = true;
}

// The processor's own supply, normally 3.3 V. Green and blue LEDs need nearly 3 V to light, so a
// low supply shows first as dim green and blue.
uint16_t readSupplyMv() {
  analogReference(AR_INTERNAL);  // 3.6 V full scale: the 3.0 V range used for the battery is too small
  const uint32_t raw = analogReadVDD();
  analogReference(AR_INTERNAL_3_0);
  return static_cast<uint16_t>(raw * 3600UL / 4096UL);
}

uint16_t readBatteryMv() {
  // 12-bit reading against a 3.0 V full scale, taken behind the board's battery divider.
  const uint32_t raw = analogRead(PIN_VBAT);
  const uint32_t pinMv = raw * 3000UL / 4096UL;
  return static_cast<uint16_t>(pinMv * (BATTERY_DIVIDER_TOP_KOHM + BATTERY_DIVIDER_BOTTOM_KOHM) /
                               BATTERY_DIVIDER_BOTTOM_KOHM);
}

// --- Writing records ------------------------------------------------------------------------

void storageFailed() {
  ++g_storageErrors;
  g_storageOk = false;
  g_lastStorageRetryMs = millis();
}

bool writeRecord(const uint8_t* record, size_t length) {
  if (!g_storageOk || length == 0) return false;
  if (!storage::append(record, length)) {
    storageFailed();
    return false;
  }
  return true;
}

void logEvent(grl::EventCode code, uint32_t arg) {
  const size_t length = grl::encodeEvent(g_small, sizeof(g_small), timebase::nowUs(), code, arg);
  writeRecord(g_small, length);
}

void writeHeader() {
  grl::HeaderInfo info{};
  info.firmwareVersion = static_cast<uint16_t>((FW_VERSION_MAJOR << 8) | FW_VERSION_MINOR);
  info.deviceId = deviceId();
  info.imuType = grl::kImuLsm6ds3trc;
  info.odrHzX10 = imu::kOdrHzX10;
  info.accelRangeG = imu::kAccelRangeG;
  info.gyroRangeDps = imu::kGyroRangeDps;
  info.accelNanoGPerLsb = imu::kAccelNanoGPerLsb;
  info.gyroMicroDpsPerLsb = imu::kGyroMicroDpsPerLsb;
  info.tickHz = 1000000;
  info.watermarkSets = IMU_WATERMARK_SETS;
  info.fileIndex = storage::fileIndex();
  info.resetReason = readResetReason();
  const size_t length = grl::encodeHeader(g_small, sizeof(g_small), info);
  writeRecord(g_small, length);
}

void writeHealth() {
  grl::HealthInfo info{};
  info.timeUs = timebase::nowUs();
  info.batteryMv = readBatteryMv();
  int16_t temperature = 0;
  if (g_imuOk) imu::readTemperatureRaw(&temperature);
  info.imuTempRaw = temperature;
  info.fifoOverruns = g_fifoOverruns;
  info.storageErrors = g_storageErrors;
  info.droppedSets = g_droppedSets;
  info.imuBusErrors = imu::busErrors();
  info.flags = timebase::crystalRunning() ? grl::kHealthCrystalClock : 0;
  const size_t length = grl::encodeHealth(g_small, sizeof(g_small), info);
  writeRecord(g_small, length);
}

bool openLog() {
  if (!storage::mount(SD_SPI_MHZ)) return false;
  storage::writeNodeInfo(deviceId());
  if (!storage::openNextLog()) return false;
  g_storageOk = true;
  writeHeader();
  return g_storageOk;
}

// --- The motion sensor ----------------------------------------------------------------------

void clearEdge() {
  noInterrupts();
  g_edgeSeen = false;
  interrupts();
}

void imuFailed() {
  if (++g_consecutiveImuFailures < 20) return;
  g_imuOk = false;
  g_lastImuRetryMs = millis();
  logEvent(grl::kEventImuError, imu::busErrors());
}

bool startImu() {
  if (!imu::begin(IMU_WATERMARK_SETS)) return false;
  // Samples have been piling up since begin(); start from an empty buffer so the first
  // interrupt marks a known sample.
  imu::resetFifo();
  clearEdge();
  g_lastDrainUs = timebase::nowUs();
  g_lastStoredMs = millis();  // gives a restarted sensor time to deliver before "no data" shows
  g_consecutiveImuFailures = 0;
  g_pendingDiscontinuity = true;
  return true;
}

// Reads everything the sensor has buffered and writes it as one or more batch records.
// `edge` says the interrupt fired since the last call; `edgeRaw` is the clock it captured.
void serviceImu(bool edge, uint32_t edgeRaw) {
  // The interrupt fires when the buffer level reaches the watermark. That pins a sample to a
  // time only if nothing was taken out of the buffer between the interrupt and this read, so
  // an interrupt from before the last read is not used.
  uint64_t edgeUs = 0;
  bool anchorPending = false;
  if (edge) {
    edgeUs = timebase::extend(edgeRaw, timebase::nowUs());
    anchorPending = edgeUs > g_lastDrainUs;
  }

  for (int pass = 0; pass < 8; ++pass) {
    const uint64_t readUs = timebase::nowUs();
    imu::FifoStatus status;
    if (!imu::readFifoStatus(&status)) {
      imuFailed();
      break;
    }

    if (status.overrun) {
      // Old samples were overwritten, so how many were lost is unknown. Start again clean.
      ++g_fifoOverruns;
      logEvent(grl::kEventFifoOverrun, g_fifoOverruns);
      imu::resetFifo();
      g_lastDrainUs = timebase::nowUs();
      g_pendingDiscontinuity = true;
      break;
    }

    // Whole sets are always read, so the next word should be the start of a set. If the sensor
    // says otherwise this is recorded, a few times only, and left for analysis: the meaning of
    // this field has not been confirmed on hardware, so it must not be able to stop logging.
    if (status.pattern != 0 && g_patternWarnings < 10) {
      ++g_patternWarnings;
      logEvent(grl::kEventFifoRealign, status.pattern);
    }

    const uint16_t available = status.words / 6;
    if (available == 0) break;
    const uint16_t sets = (available > IMU_MAX_SETS_PER_RECORD) ? IMU_MAX_SETS_PER_RECORD : available;

    const bool readOk = imu::readFifoSets(g_sets, sets);
    if (!readOk) {
      // A transfer broke off part-way, so set alignment is unknown.
      imuFailed();
      imu::resetFifo();
      g_pendingDiscontinuity = true;
    }
    g_lastDrainUs = timebase::nowUs();
    if (!readOk) break;
    g_consecutiveImuFailures = 0;

    grl::BatchInfo info{};
    info.firstSetIndex = g_setIndex;
    info.readUs = readUs;
    if (anchorPending && sets >= IMU_WATERMARK_SETS) {
      // When the interrupt fired the buffer held exactly the watermark number of sets, all of
      // them unread, so the newest of those is set number (watermark - 1) of this batch.
      info.flags |= grl::kBatchAnchorValid;
      info.anchorUs = edgeUs;
      info.anchorIndex = IMU_WATERMARK_SETS - 1;
    }
    anchorPending = false;
    if (g_pendingDiscontinuity) {
      info.flags |= grl::kBatchDiscontinuity;
      g_pendingDiscontinuity = false;
    }

    const size_t length = grl::encodeBatch(g_record, sizeof(g_record), info, g_sets, sets);
    if (writeRecord(g_record, length)) {
      g_lastStoredMs = millis();
      g_batchStored = true;
    } else {
      g_droppedSets += sets;
    }
    // The index counts sets read from the sensor, stored or not, so a gap in the file shows
    // exactly how many are missing.
    g_setIndex += sets;

    if (available == sets) break;
  }

  g_lastReadUs = timebase::nowUs();
}

// --- Modes ----------------------------------------------------------------------------------

void restart() {
  delay(100);
  NVIC_SystemReset();
}

void printReport() {
  Serial.println();
  Serial.print("GlitchRun node logger ");
  Serial.print(FW_VERSION_MAJOR);
  Serial.print(".");
  Serial.println(FW_VERSION_MINOR);

  const uint64_t id = deviceId();
  Serial.print("device id:  ");
  Serial.print(static_cast<uint32_t>(id >> 32), HEX);
  Serial.println(static_cast<uint32_t>(id), HEX);

  Serial.print("clock:      ");
  Serial.println(timebase::crystalRunning() ? "crystal" : "INTERNAL OSCILLATOR (crystal did not start)");

  Serial.print("card:       ");
  if (g_cardSectors > 0) {
    Serial.print(g_cardSectors / 2048);
    Serial.println(" MB");
  } else {
    Serial.println("NOT FOUND (wiring, card seated, FAT32?)");
  }

  uint8_t whoAmI = 0;
  Serial.print("sensor:     ");
  if (imu::begin(IMU_WATERMARK_SETS)) {
    delay(50);
    int16_t accel[3] = {0, 0, 0};
    imu::readAccelRaw(accel);
    Serial.print("ok, accel (g) ");
    for (int axis = 0; axis < 3; ++axis) {
      Serial.print(accel[axis] * (imu::kAccelNanoGPerLsb / 1e9f), 2);
      Serial.print(axis < 2 ? ", " : "\n");
    }
  } else {
    imu::probe(&whoAmI);
    Serial.print("NOT ANSWERING, identity byte 0x");
    Serial.println(whoAmI, HEX);
  }
  imu::powerOff();

  const usbdrive::Stats drive = usbdrive::stats();
  Serial.print("usb drive:  ");
  Serial.print(drive.reads);
  Serial.print(" reads, ");
  Serial.print(drive.writes);
  Serial.print(" writes, ");
  Serial.print(drive.flushes);
  Serial.print(" flushes; errors ");
  Serial.print(drive.readErrors);
  Serial.print(" / ");
  Serial.print(drive.writeErrors);
  Serial.print(" / ");
  Serial.print(drive.flushErrors);
  Serial.print("; card read time ");
  Serial.print(drive.readMicros / 1000);
  Serial.println(" ms");
  if (drive.readErrors + drive.writeErrors + drive.flushErrors > 0) {
    Serial.print("            last error code 0x");
    Serial.print(drive.lastErrorCode, HEX);
    Serial.print(", data 0x");
    Serial.print(drive.lastErrorData, HEX);
    Serial.print(", block ");
    Serial.println(drive.lastErrorLba);
  }

  Serial.print("battery:    ");
  Serial.print(readBatteryMv());
  Serial.println(" mV (unconfirmed divider, see config.h)");
  Serial.print("supply:     ");
  Serial.print(readSupplyMv());
  Serial.println(" mV (the processor's own supply, normally about 3300)");
  Serial.println("keys:       L = LED test; F = erase and format the card (asks first);");
  Serial.println("            any other key = this report");
}

// Erases the card on request from the serial console.
void formatCard() {
  Serial.println("Taking the card away from the computer...");
  usbdrive::takeOffline();
  // Lets a request that was already running finish, and the computer notice the removal.
  delay(1500);

  Serial.println("Formatting. This takes a few seconds; do not unplug.");
  if (!storage::format(SD_SPI_MHZ_DOCKED, &Serial)) {
    g_cardSectors = 0;
    led::set(led::kErrorCard);
    Serial.println("FORMAT FAILED. The card is not offered to the computer. Check the card and wiring.");
    return;
  }
  storage::writeNodeInfo(deviceId());
  g_cardSectors = storage::card().card()->sectorCount();
  usbdrive::bringOnline();
  led::set(led::kDocked);
  Serial.println("Done. The card is empty. If it does not appear on the computer by itself,");
  Serial.println("unplug the node and plug it in again.");
}

// The docked serial console: F starts a card format, which must be confirmed by typing ERASE;
// any other key prints the self-check.
bool g_confirmingFormat = false;
char g_confirmText[8];
uint8_t g_confirmLength = 0;
uint32_t g_confirmStartedMs = 0;

void handleConsole() {
  if (g_confirmingFormat && millis() - g_confirmStartedMs > 30000) {
    g_confirmingFormat = false;
    Serial.println("No confirmation. Format cancelled.");
  }

  bool reportWanted = false;
  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (!g_confirmingFormat) {
      if (c == 'L' || c == 'l') {
        Serial.println();
        Serial.println("LED test: each colour stays on for 3 seconds.");
        led::steadyTest(Serial, 3000);
        continue;
      }
      if (c == 'F' || c == 'f') {
        g_confirmingFormat = true;
        g_confirmLength = 0;
        g_confirmStartedMs = millis();
        Serial.println();
        Serial.println("FORMAT CARD: this erases everything on the card and cannot be undone.");
        Serial.println("Eject the drive on the computer first.");
        Serial.println("Type ERASE and press Enter to go ahead, or just Enter to cancel.");
      } else {
        reportWanted = true;
      }
      continue;
    }

    if (c != '\r' && c != '\n') {
      // One character more than the word is kept, so a longer entry cannot match.
      if (g_confirmLength < sizeof(g_confirmText) - 1) g_confirmText[g_confirmLength++] = c;
      continue;
    }
    g_confirmText[g_confirmLength] = '\0';
    g_confirmingFormat = false;
    // Whatever follows the line end (a second line-end character, say) is dropped.
    while (Serial.available() > 0) Serial.read();
    if (strcmp(g_confirmText, "ERASE") == 0) {
      formatCard();
    } else {
      Serial.println("Format cancelled.");
    }
    return;
  }
  if (reportWanted) printReport();
}

void startDocked() {
  Serial.begin(115200);
  const bool cardReady = storage::mount(SD_SPI_MHZ_DOCKED);
  if (cardReady) g_cardSectors = storage::card().card()->sectorCount();
  usbdrive::begin(cardReady);
  led::set(cardReady ? led::kDocked : led::kErrorCard);
}

void loopDocked() {
  if (!usbdrive::usbPowerPresent()) {
    delay(200);
    if (!usbdrive::usbPowerPresent()) restart();
  }
  handleConsole();
  led::update();
  delay(20);
}

void startLogging() {
  pinMode(PIN_LSM6DS3TR_C_INT1, INPUT_PULLDOWN);
  attachInterrupt(PIN_LSM6DS3TR_C_INT1, onImuInterrupt, RISING);

  openLog();
  g_imuOk = startImu();
  logEvent(grl::kEventLogStart, g_crystalAtStart ? 1 : 0);

  const uint32_t nowMs = millis();
  g_lastSyncMs = nowMs;
  g_lastHealthMs = nowMs;
  g_lastStorageRetryMs = nowMs;
  g_lastImuRetryMs = nowMs;
  g_lastReadUs = timebase::nowUs();
}

void stopLogging(grl::EventCode reason, uint32_t arg) {
  logEvent(reason, arg);
  storage::sync();
  storage::close();
  imu::powerOff();
}

void periodicLogging() {
  const uint32_t nowMs = millis();

  if (g_storageOk && nowMs - g_lastSyncMs >= STORAGE_SYNC_MS) {
    g_lastSyncMs = nowMs;
    if (!storage::sync()) {
      storageFailed();
    } else if (g_batchStored && !g_startConfirmed) {
      g_startConfirmed = true;
      g_confirmStartMs = nowMs;
    }
  }

  if (!g_storageOk && nowMs - g_lastStorageRetryMs >= STORAGE_RETRY_MS) {
    g_lastStorageRetryMs = nowMs;
    storage::close();
    if (openLog()) logEvent(grl::kEventStorageRecovered, g_droppedSets);
  }

  if (!g_imuOk && nowMs - g_lastImuRetryMs >= STORAGE_RETRY_MS) {
    g_lastImuRetryMs = nowMs;
    imu::powerOff();
    delay(50);
    g_imuOk = startImu();
  }

  if (nowMs - g_lastHealthMs >= HEALTH_RECORD_MS) {
    g_lastHealthMs = nowMs;
    if (timebase::ensureCrystal()) logEvent(grl::kEventClockRestart, 0);
    writeHealth();

#if LOW_BATTERY_MV > 0
    const uint16_t batteryMv = readBatteryMv();
    g_lowBatteryCount = (batteryMv < LOW_BATTERY_MV) ? g_lowBatteryCount + 1 : 0;
    if (g_lowBatteryCount >= 3) {
      stopLogging(grl::kEventLowBattery, batteryMv);
      led::set(led::kOff);
      led::update();
      systemOff(PIN_LSM6DS3TR_C_INT1, HIGH);  // deepest sleep; only a power cycle restarts it
    }
#endif
  }

  if (!g_storageOk) {
    led::set(led::kErrorCard);
  } else if (!g_imuOk) {
    led::set(led::kErrorImu);
  } else if (nowMs - g_lastStoredMs > LED_STALL_MS) {
    led::set(led::kErrorNoData);
  } else if (!g_startConfirmed) {
    // Samples are flowing but none is confirmed on the card yet: stay dark until the first
    // flush succeeds, so the steady red always means data that survives a power cut.
    led::set(led::kOff);
  } else if (nowMs - g_confirmStartMs < LED_START_CONFIRM_MS) {
    led::set(led::kStartConfirmed);
  } else {
    led::set(led::kLogging);
  }
}

void loopLogging() {
  if (usbdrive::usbPowerPresent()) {
    stopLogging(grl::kEventUsbAttached, 0);
    restart();
  }

  noInterrupts();
  const bool edge = g_edgeSeen;
  const uint32_t edgeRaw = g_edgeRaw;
  g_edgeSeen = false;
  interrupts();

  bool worked = false;
  if (g_imuOk) {
    const bool pinHigh = digitalRead(PIN_LSM6DS3TR_C_INT1) == HIGH;
    const bool overdue = timebase::nowUs() - g_lastReadUs >= IMU_POLL_TIMEOUT_MS * 1000ULL;
    if (edge || pinHigh || overdue) {
      serviceImu(edge, edgeRaw);
      worked = true;
    }
  }

  periodicLogging();
  led::update();
  if (!worked) delay(2);
}

}  // namespace

void loggerSetup() {
  led::begin();
  led::lampTest();

  // Keep the battery divider connected. Left disconnected, the measuring pin can see the full
  // battery voltage while charging, which is above the processor's limit.
  pinMode(VBAT_ENABLE, OUTPUT);
  digitalWrite(VBAT_ENABLE, LOW);
  analogReference(AR_INTERNAL_3_0);
  analogReadResolution(12);

  g_crystalAtStart = timebase::begin();

  if (usbdrive::usbPowerPresent()) {
    g_mode = kModeDocked;
    startDocked();
  } else {
    g_mode = kModeLogging;
    startLogging();
  }
}

void loggerLoop() {
  if (g_mode == kModeDocked) {
    loopDocked();
  } else {
    loopLogging();
  }
}
