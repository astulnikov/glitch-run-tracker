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

void steadyTest(Print& out, uint32_t holdMs) {
  struct Step { const char* name; bool red, green, blue; };
  static const Step kSteps[] = {
      {"red", true, false, false},   {"green", false, true, false},
      {"blue", false, false, true},  {"all three (white)", true, true, true},
  };
  for (const Step& step : kSteps) {
    show(step.red, step.green, step.blue);
    delay(5);
    // A pin that does not read the level it is driven to is shorted to something.
    out.print("now: ");
    out.print(step.name);
    out.print("   pins read red ");
    out.print(digitalRead(LED_RED) == LED_ON ? "on" : "off");
    out.print(", green ");
    out.print(digitalRead(LED_GREEN) == LED_ON ? "on" : "off");
    out.print(", blue ");
    out.println(digitalRead(LED_BLUE) == LED_ON ? "on" : "off");
    delay(holdMs);
  }
  show(false, false, false);
  out.println("LED test done.");
}

void set(Mode mode) { g_mode = mode; }

void update() {
  const uint32_t phaseMs = millis() % 2000;
  switch (g_mode) {
    case kStartConfirmed:
      show(true, false, false);
      break;
    case kLogging:
      show(phaseMs < LED_LOGGING_FLASH_MS, false, false);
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
      show(inFlash(phaseMs, 4), false, false);
      break;
    case kOff:
    default:
      show(false, false, false);
      break;
  }
}

}  // namespace led
