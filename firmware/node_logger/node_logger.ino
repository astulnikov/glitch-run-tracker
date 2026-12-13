// GlitchRun sensor node, step 1: a stand-alone motion logger.
//
// Board: Seeed XIAO nRF52840 Sense with a microSD breakout on SPI (see docs/node-hardware.md).
// Board package: "Seeed nRF52 Boards" (not the "mbed-enabled" one).
//
// The node has no buttons. What it does depends on USB power at start-up:
//   - no USB power: it samples the motion sensor at 416 Hz and writes a new LOGnnnnn.GRL file;
//   - USB power:    it does not log, and offers the card to the computer as a drive.
// Plugging or unplugging USB restarts the node into the other mode.
//
// The file format is defined in log_format.h and decoded by tools/decode_log.py.

#include <Adafruit_TinyUSB.h>
#include <SPI.h>
#include <SdFat.h>
#include <Wire.h>

#include "logger_app.h"

void setup() { loggerSetup(); }

void loop() { loggerLoop(); }
