// Docked mode: with USB power present the node stops logging and shows its card to the
// computer as a drive, so log files can be copied off and deleted without removing the card.
#pragma once

#include <Arduino.h>

namespace usbdrive {

// True while USB power is present on the connector.
bool usbPowerPresent();

// Offers the mounted card to the computer as a drive. `cardReady` false still starts USB, with
// an empty drive, so the serial self-check stays reachable.
void begin(bool cardReady);

}  // namespace usbdrive
