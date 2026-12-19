// The microSD card: one log file per power-on, written append-only.
#pragma once

#include <Arduino.h>
#include <SdFat.h>

namespace storage {

// Mounts the card at the given bus speed. Returns false if there is no card, it is not
// FAT16/FAT32, or the wiring is wrong.
bool mount(uint32_t spiMhz);

// Creates the next LOGnnnnn.GRL file in the card's top folder. Returns false on failure.
bool openNextLog();

// Appends bytes to the open log. Returns false if the write failed.
bool append(const uint8_t* data, size_t length);

// Brings the file's size on the card up to date, so a power cut keeps everything written so far.
bool sync();

void close();

bool isOpen();

uint32_t fileIndex();

// Writes NODE.TXT with the device identifier and firmware version if it is missing, so a card
// can be matched to its node.
void writeNodeInfo(uint64_t deviceId);

// The mounted card, for the USB drive mode.
SdFat& card();

}  // namespace storage
