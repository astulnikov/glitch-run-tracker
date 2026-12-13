// What the node shows on the XIAO's three-colour LED. Patterns repeat every two seconds.
#pragma once

#include <Arduino.h>

namespace led {

enum Mode : uint8_t {
  kOff,
  kLogging,    // one short green flash: sampling and writing
  kDocked,     // blue, one second on and one off: on USB, card offered as a drive
  kErrorCard,  // two red flashes: no card, card not FAT32, or a write failed
  kErrorImu,   // three red flashes: the motion sensor does not answer
};

void begin();
void set(Mode mode);

// Call often from the main loop; it never blocks.
void update();

}  // namespace led
