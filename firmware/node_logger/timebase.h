// The node's clock: microseconds since power-on, from a hardware timer fed by the crystal.
// It is never adjusted. Aligning it with other nodes and with GPS time happens on the laptop.
#pragma once

#include <Arduino.h>

namespace timebase {

// Starts the crystal oscillator and the timer. Returns false if the crystal did not start; the
// clock then runs from the chip's internal oscillator, which is far less accurate.
bool begin();

// Microseconds since begin(). Call from the main loop only, and at least once an hour.
uint64_t nowUs();

// The timer's raw 32-bit count. Safe to call from an interrupt handler.
uint32_t captureFromIsr();

// Turns a raw count taken close to `referenceUs` (within half an hour) into a full timestamp.
uint64_t extend(uint32_t rawCount, uint64_t referenceUs);

// True while the clock runs from the crystal.
bool crystalRunning();

// Restarts the crystal if something stopped it. Returns true if a restart was needed.
bool ensureCrystal();

}  // namespace timebase
