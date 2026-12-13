#include "usb_drive.h"

#include <Adafruit_TinyUSB.h>
#include <nrf.h>

#include "storage.h"

// Follows the msc_sdfat example of the Adafruit TinyUSB library that ships with the board
// package, adapted to the SdFat 2 card interface (readSectors / writeSectors / syncDevice).
namespace {

Adafruit_USBD_MSC g_msc;

int32_t readCallback(uint32_t lba, void* buffer, uint32_t bufferSize) {
  return storage::card().card()->readSectors(lba, static_cast<uint8_t*>(buffer), bufferSize / 512)
             ? static_cast<int32_t>(bufferSize)
             : -1;
}

int32_t writeCallback(uint32_t lba, uint8_t* buffer, uint32_t bufferSize) {
  return storage::card().card()->writeSectors(lba, buffer, bufferSize / 512) ? static_cast<int32_t>(bufferSize)
                                                                              : -1;
}

void flushCallback() { storage::card().card()->syncDevice(); }

}  // namespace

namespace usbdrive {

bool usbPowerPresent() { return (NRF_POWER->USBREGSTATUS & POWER_USBREGSTATUS_VBUSDETECT_Msk) != 0; }

void begin(bool cardReady) {
  // The drive's vendor name is limited to 8 characters and its product name to 16.
  g_msc.setID("GRUN", "Node log card", "0.1");
  g_msc.setReadWriteCallback(readCallback, writeCallback, flushCallback);
  g_msc.setUnitReady(false);
  g_msc.begin();

  // The board package starts USB before setup() runs. If the computer has already listed the
  // device, it has to be re-attached for the drive to appear.
  if (TinyUSBDevice.mounted()) {
    TinyUSBDevice.detach();
    delay(10);
    TinyUSBDevice.attach();
  }

  if (cardReady) {
    g_msc.setCapacity(storage::card().card()->sectorCount(), 512);
    g_msc.setUnitReady(true);
  }
}

}  // namespace usbdrive
