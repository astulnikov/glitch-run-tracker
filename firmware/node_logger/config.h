// Build-time settings of the node logger. Everything a first build may need to change is here.
#pragma once

#include <Arduino.h>

#define FW_VERSION_MAJOR 0
#define FW_VERSION_MINOR 1

// --- Wiring -------------------------------------------------------------------------------
// microSD breakout on the XIAO's default SPI pads: D8 = clock, D9 = data from card,
// D10 = data to card. Only the card-select pad is a free choice.
#define SD_CS_PIN 7
// Hand-soldered wires are happier below the card's maximum speed.
#define SD_SPI_MHZ 8
// Bus speed while the card is offered to a computer as a USB drive. Copy speed matters there:
// a computer gives up on a drive that takes too long to read.
#ifndef SD_SPI_MHZ_DOCKED
#define SD_SPI_MHZ_DOCKED 16
#endif

// The motion sensor on the XIAO nRF52840 Sense sits on the board's second I2C bus (Wire1).
// Its power and interrupt pins come from the board definition (PIN_LSM6DS3TR_C_POWER,
// PIN_LSM6DS3TR_C_INT1).
#define IMU_I2C_ADDRESS 0x6A

// The XIAO's LEDs light when the pin is driven low.
#define LED_ON LOW
#define LED_OFF HIGH
// Length of the red "recording" flash. Longer is easier to see in sunlight and costs a
// little more battery.
#define LED_LOGGING_FLASH_MS 100
// At every start the LED shows red, green and blue for this long each.
#define LED_LAMP_TEST_MS 150
// Once the first samples are safely on the card, the LED stays red this long.
#define LED_START_CONFIRM_MS 2000
// With no samples stored for this long, the recording flash is replaced by four red flashes.
#define LED_STALL_MS 1000

// --- Sampling -----------------------------------------------------------------------------
// The sensor buffers samples itself and raises its interrupt at this many sample sets.
// 32 sets at 416 Hz is one batch every 77 ms. The buffer holds 341 sets (0.8 s), which is the
// longest pause in card writes the node rides out without losing samples.
#define IMU_WATERMARK_SETS 32
// Most sets written in one record; a backlog is split over several records.
#define IMU_MAX_SETS_PER_RECORD 120
// With no interrupt for this long, the buffer is read anyway.
#define IMU_POLL_TIMEOUT_MS 200

// --- Storage ------------------------------------------------------------------------------
// How often the file's size on the card is brought up to date. The node is switched off by
// cutting power, so this is the most that a power cut loses.
#define STORAGE_SYNC_MS 2000
#define STORAGE_RETRY_MS 5000
#define HEALTH_RECORD_MS 10000

// --- Battery ------------------------------------------------------------------------------
// The XIAO feeds the battery to an analogue pin through a divider. The resistor values below
// are from memory of Seeed's schematic and are NOT confirmed: check one reading against a
// multimeter before trusting battery figures.
#define BATTERY_DIVIDER_TOP_KOHM 1000
#define BATTERY_DIVIDER_BOTTOM_KOHM 510
// Stop logging below this battery voltage. 0 disables the check; it stays disabled until the
// divider above is confirmed, because a wrong value would stop a healthy node at power-on.
#ifndef LOW_BATTERY_MV
#define LOW_BATTERY_MV 0
#endif
