// The microSD card: one log file per power-on, written append-only.
#pragma once

#include <Arduino.h>
#include <SdFat.h>

namespace storage {

// Mounts the card at the given bus speed. Returns false if there is no card, it is not
// FAT16/FAT32, or the wiring is wrong.
bool mount(uint32_t spiMhz);

// Erases the card and gives it a fresh FAT file system in the SD standard layout (32 KB clusters
// on cards from 1 to 32 GB), then mounts it. Works on a card whose file system is unreadable.
// Progress text goes to `progress` if it is not null.
bool format(uint32_t spiMhz, Print* progress);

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
