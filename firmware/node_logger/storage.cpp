#include "storage.h"

#include <SPI.h>
#include <stdio.h>
#include <string.h>

#include "config.h"

namespace storage {

namespace {

SdFat g_sd;
SdFile g_log;
uint32_t g_fileIndex = 0;

// Finds the highest number among existing LOGnnnnn.GRL files in the top folder.
uint32_t highestLogIndex() {
  uint32_t highest = 0;
  SdFile root;
  if (!root.open("/")) return 0;
  SdFile entry;
  while (entry.openNext(&root, O_RDONLY)) {
    char name[16];
    entry.getName(name, sizeof(name));
    entry.close();
    if (strlen(name) != 12) continue;
    if (strncasecmp(name, "LOG", 3) != 0 || strcasecmp(name + 8, ".GRL") != 0) continue;
    uint32_t index = 0;
    bool digits = true;
    for (int i = 3; i < 8; ++i) {
      if (name[i] < '0' || name[i] > '9') {
        digits = false;
        break;
      }
      index = index * 10 + static_cast<uint32_t>(name[i] - '0');
    }
    if (digits && index > highest) highest = index;
  }
  root.close();
  return highest;
}

}  // namespace

bool mount(uint32_t spiMhz) {
  return g_sd.begin(SdSpiConfig(SD_CS_PIN, DEDICATED_SPI, SD_SCK_MHZ(spiMhz)));
}

bool format(uint32_t spiMhz, Print* progress) {
  close();
  // Start the card itself again, without needing a readable file system on it.
  if (!g_sd.cardBegin(SdSpiConfig(SD_CS_PIN, DEDICATED_SPI, SD_SCK_MHZ(spiMhz)))) return false;
  if (!g_sd.format(progress)) return false;
  return g_sd.volumeBegin();
}

bool openNextLog() {
  if (g_log.isOpen()) g_log.close();
  const uint32_t index = highestLogIndex() + 1;
  if (index > 99999) return false;
  char name[16];
  snprintf(name, sizeof(name), "LOG%05lu.GRL", static_cast<unsigned long>(index));
  if (!g_log.open(name, O_WRONLY | O_CREAT | O_EXCL)) return false;
  g_fileIndex = index;
  return true;
}

bool append(const uint8_t* data, size_t length) {
  if (!g_log.isOpen()) return false;
  if (g_log.write(data, length) != length) {
    g_log.clearWriteError();
    return false;
  }
  return true;
}

bool sync() {
  if (!g_log.isOpen()) return false;
  return g_log.sync();
}

void close() {
  if (g_log.isOpen()) g_log.close();
}

bool isOpen() { return g_log.isOpen(); }

uint32_t fileIndex() { return g_fileIndex; }

void writeNodeInfo(uint64_t deviceId) {
  if (g_sd.exists("NODE.TXT")) return;
  SdFile info;
  if (!info.open("NODE.TXT", O_WRONLY | O_CREAT | O_TRUNC)) return;
  char line[64];
  snprintf(line, sizeof(line), "device %08lX%08lX\r\nfirmware %d.%d\r\n",
           static_cast<unsigned long>(deviceId >> 32), static_cast<unsigned long>(deviceId & 0xFFFFFFFFUL),
           FW_VERSION_MAJOR, FW_VERSION_MINOR);
  info.write(reinterpret_cast<const uint8_t*>(line), strlen(line));
  info.close();
}

SdFat& card() { return g_sd; }

}  // namespace storage
