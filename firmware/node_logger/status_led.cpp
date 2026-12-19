#include "status_led.h"

#include "config.h"

namespace led {

namespace {

Mode g_mode = kOff;

void show(bool red, bool green, bool blue) {
  digitalWrite(LED_RED, red ? LED_ON : LED_OFF);
  digitalWrite(LED_GREEN, green ? LED_ON : LED_OFF);
  digitalWrite(LED_BLUE, blue ? LED_ON : LED_OFF);
}

// True during the first `count` flashes of the two-second cycle.
bool inFlash(uint32_t phaseMs, uint32_t count) {
  const uint32_t slot = phaseMs / 300;
  return slot < count && (phaseMs % 300) < 120;
}

}  // namespace

void begin() {
  pinMode(LED_RED, OUTPUT);
  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_BLUE, OUTPUT);
  show(false, false, false);
}

void lampTest() {
  show(true, false, false);
  delay(LED_LAMP_TEST_MS);
  show(false, true, false);
  delay(LED_LAMP_TEST_MS);
  show(false, false, true);
  delay(LED_LAMP_TEST_MS);
  show(false, false, false);
}

void set(Mode mode) { g_mode = mode; }

void update() {
  const uint32_t phaseMs = millis() % 2000;
  switch (g_mode) {
    case kStartConfirmed:
      show(false, true, false);
      break;
    case kLogging:
      show(false, phaseMs < LED_LOGGING_FLASH_MS, false);
      break;
    case kDocked:
      show(false, false, phaseMs < 1000);
      break;
    case kErrorCard:
      show(inFlash(phaseMs, 2), false, false);
      break;
    case kErrorImu:
      show(inFlash(phaseMs, 3), false, false);
      break;
    case kErrorNoData:
      show(inFlash(phaseMs, 1), false, false);
      break;
    case kOff:
    default:
      show(false, false, false);
      break;
  }
}

}  // namespace led
