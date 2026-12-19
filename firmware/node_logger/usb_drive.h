// Docked mode: with USB power present the node stops logging and shows its card to the
// computer as a drive, so log files can be copied off and deleted without removing the card.
#pragma once

#include <Arduino.h>

namespace usbdrive {

// True while USB power is present on the connector.
bool usbPowerPresent();

// What the computer has asked of the card since start-up, for the self-check.
struct Stats {
  uint32_t reads;
  uint32_t writes;
  uint32_t flushes;
  uint32_t readErrors;
  uint32_t writeErrors;
  uint32_t flushErrors;
  uint32_t readMicros;     // time spent reading the card, in microseconds
  uint8_t lastErrorCode;   // the card library's error code at the last failure
  uint32_t lastErrorData;  // and its detail value
  uint32_t lastErrorLba;   // the first block of the request that failed
};
Stats stats();

// Offers the mounted card to the computer as a drive. `cardReady` false still starts USB, with
// an empty drive, so the serial self-check stays reachable.
void begin(bool cardReady);

// Tells the computer the card has been removed and stops serving its requests, so the node can
// use the card itself. Eject the drive on the computer first.
void takeOffline();

// Offers the mounted card to the computer again, as if it had just been inserted.
void bringOnline();

}  // namespace usbdrive
