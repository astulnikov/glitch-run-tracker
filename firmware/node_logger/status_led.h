// What the node shows on the XIAO's three-colour LED. Patterns repeat every two seconds.
#pragma once

#include <Arduino.h>

namespace led {

enum Mode : uint8_t {
  kOff,
  kStartConfirmed,  // steady green: the first samples are safely on the card
  kLogging,         // one short green flash: samples were stored within the last second
  kDocked,          // blue, one second on and one off: on USB, card offered as a drive
  kErrorNoData,     // one red flash: card and sensor answer, but no samples are arriving
  kErrorCard,       // two red flashes: no card, card not FAT32, or a write failed
  kErrorImu,        // three red flashes: the motion sensor does not answer
};

void begin();

// Red, green, blue in turn, once. Shown at every start, before anything else can fail, so a
// node that stays dark after power is applied has no power or no working LED. Blocks for
// three times LED_LAMP_TEST_MS.
void lampTest();

// Each colour on its own for `holdMs`, then all three together, telling `out` what should be lit
// and the level each LED pin actually reads. For checking LEDs on the USB console; blocks.
void steadyTest(Print& out, uint32_t holdMs);

void set(Mode mode);

// Call often from the main loop; it never blocks.
void update();

}  // namespace led
