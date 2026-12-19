#include "usb_drive.h"

#include <Adafruit_TinyUSB.h>
#include <nrf.h>

#include "storage.h"
#include "timebase.h"

// Follows the msc_sdfat example of the Adafruit TinyUSB library that ships with the board
// package, adapted to the SdFat 2 card interface (readSectors / writeSectors / syncDevice).
namespace {

Adafruit_USBD_MSC g_msc;
volatile usbdrive::Stats g_stats = {};
// True while the node itself is using the card. Requests from the computer are refused then.
volatile bool g_offline = false;

void noteError(uint32_t lba) {
  g_stats.lastErrorCode = storage::card().card()->errorCode();
  g_stats.lastErrorData = storage::card().card()->errorData();
  g_stats.lastErrorLba = lba;
}

int32_t readCallback(uint32_t lba, void* buffer, uint32_t bufferSize) {
  if (g_offline) return -1;
  ++g_stats.reads;
  const uint32_t startedAt = timebase::captureFromIsr();
  const bool ok = storage::card().card()->readSectors(lba, static_cast<uint8_t*>(buffer), bufferSize / 512);
  g_stats.readMicros += timebase::captureFromIsr() - startedAt;
  if (ok) {
    return static_cast<int32_t>(bufferSize);
  }
  ++g_stats.readErrors;
  noteError(lba);
  return -1;
}

int32_t writeCallback(uint32_t lba, uint8_t* buffer, uint32_t bufferSize) {
  if (g_offline) return -1;
  ++g_stats.writes;
  if (storage::card().card()->writeSectors(lba, buffer, bufferSize / 512)) {
    return static_cast<int32_t>(bufferSize);
  }
  ++g_stats.writeErrors;
  noteError(lba);
  return -1;
}

void flushCallback() {
  if (g_offline) return;
  ++g_stats.flushes;
  if (!storage::card().card()->syncDevice()) {
    ++g_stats.flushErrors;
    noteError(0);
  }
}

}  // namespace

namespace usbdrive {

Stats stats() {
  Stats copy;
  noInterrupts();
  copy.reads = g_stats.reads;
  copy.writes = g_stats.writes;
  copy.flushes = g_stats.flushes;
  copy.readErrors = g_stats.readErrors;
  copy.writeErrors = g_stats.writeErrors;
  copy.flushErrors = g_stats.flushErrors;
  copy.readMicros = g_stats.readMicros;
  copy.lastErrorCode = g_stats.lastErrorCode;
  copy.lastErrorData = g_stats.lastErrorData;
  copy.lastErrorLba = g_stats.lastErrorLba;
  interrupts();
  return copy;
}

bool usbPowerPresent() { return (NRF_POWER->USBREGSTATUS & POWER_USBREGSTATUS_VBUSDETECT_Msk) != 0; }

void begin(bool cardReady) {
  // The drive's vendor name is limited to 8 characters and its product name to 16.
  g_msc.setID("GRUN", "Node log card", "0.1");
  g_msc.setReadWriteCallback(readCallback, writeCallback, flushCallback);
  g_msc.setUnitReady(false);
  g_msc.begin();

  // The board package starts USB before setup() runs, so the computer may already have read the
  // list of interfaces, without the drive in it. Re-attach always, so that it reads the list
  // again. Checking mounted() first is not enough: a computer that has read the list but not yet
  // finished setting the device up reports "not mounted", and then never learns of the drive.
  TinyUSBDevice.detach();
  delay(20);
  TinyUSBDevice.attach();

  if (cardReady) {
    g_msc.setCapacity(storage::card().card()->sectorCount(), 512);
    g_msc.setUnitReady(true);
  }
}

void takeOffline() {
  g_offline = true;
  g_msc.setUnitReady(false);
}

void bringOnline() {
  g_msc.setCapacity(storage::card().card()->sectorCount(), 512);
  g_offline = false;
  g_msc.setUnitReady(true);
}

}  // namespace usbdrive
