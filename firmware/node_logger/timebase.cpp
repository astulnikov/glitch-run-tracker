#include "timebase.h"

#include <nrf.h>
#include <nrf_sdm.h>
#include <nrf_soc.h>

// TIMER0 belongs to the radio stack. Nothing in the Arduino core was found to use TIMER4, but
// that is an observation, not a guarantee: a library that claims TIMER4 would break this clock.
#define TB_TIMER NRF_TIMER4

namespace timebase {

namespace {

uint32_t g_lastLow = 0;
uint32_t g_high = 0;

bool softDeviceEnabled() {
  uint8_t enabled = 0;
  (void)sd_softdevice_is_enabled(&enabled);
  return enabled != 0;
}

bool startCrystal() {
  if (softDeviceEnabled()) {
    // While the radio stack runs it owns the clock controller.
    (void)sd_clock_hfclk_request();
  } else {
    NRF_CLOCK->EVENTS_HFCLKSTARTED = 0;
    NRF_CLOCK->TASKS_HFCLKSTART = 1;
  }
  for (int i = 0; i < 200; ++i) {
    if (crystalRunning()) return true;
    delay(1);
  }
  return false;
}

}  // namespace

bool crystalRunning() {
  if (softDeviceEnabled()) {
    uint32_t running = 0;
    (void)sd_clock_hfclk_is_running(&running);
    return running != 0;
  }
  const uint32_t wanted = (CLOCK_HFCLKSTAT_SRC_Xtal << CLOCK_HFCLKSTAT_SRC_Pos) |
                          (CLOCK_HFCLKSTAT_STATE_Running << CLOCK_HFCLKSTAT_STATE_Pos);
  return (NRF_CLOCK->HFCLKSTAT & wanted) == wanted;
}

bool begin() {
  const bool crystal = startCrystal();

  TB_TIMER->TASKS_STOP = 1;
  TB_TIMER->MODE = TIMER_MODE_MODE_Timer;
  TB_TIMER->BITMODE = TIMER_BITMODE_BITMODE_32Bit;
  TB_TIMER->PRESCALER = 4;  // 16 MHz / 2^4 = 1 MHz, one count per microsecond
  TB_TIMER->TASKS_CLEAR = 1;
  TB_TIMER->TASKS_START = 1;

  g_lastLow = 0;
  g_high = 0;
  return crystal;
}

uint64_t nowUs() {
  TB_TIMER->TASKS_CAPTURE[0] = 1;
  const uint32_t low = TB_TIMER->CC[0];
  if (low < g_lastLow) ++g_high;  // the 32-bit counter wrapped (every 71.6 minutes)
  g_lastLow = low;
  return (static_cast<uint64_t>(g_high) << 32) | low;
}

uint32_t captureFromIsr() {
  // A separate capture register, so an interrupt cannot disturb nowUs().
  TB_TIMER->TASKS_CAPTURE[1] = 1;
  return TB_TIMER->CC[1];
}

uint64_t extend(uint32_t rawCount, uint64_t referenceUs) {
  const uint64_t half = 1ULL << 31;
  const uint64_t wrap = 1ULL << 32;
  uint64_t candidate = (referenceUs & ~(wrap - 1)) | rawCount;
  if (candidate > referenceUs + half && candidate >= wrap) {
    candidate -= wrap;
  } else if (candidate + half < referenceUs) {
    candidate += wrap;
  }
  return candidate;
}

bool ensureCrystal() {
  if (crystalRunning()) return false;
  startCrystal();
  return true;
}

}  // namespace timebase
