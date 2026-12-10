// PPI FireBot Mission firmware 2.0 - Arduino Uno / Nano and STM32 Blue Pill (STM32duino).
// Open this folder in the Arduino IDE, choose the board, upload.  Settings, side (BLUE/RED) and the mission table
// are edited from PPI FireBot Studio (Mission tab) and saved in the robot with "Save to robot EEPROM".
#include "fb_config.h"
#include "fb_core.h"
#include "fb_comms.h"
#include "fb_hal.h"

extern void hal_init_pins(void);

static uint32_t next_tick_us;
static uint32_t worst_us;
static uint32_t btn_t0;
static bool     btn_prev, btn_fired;

void setup() {
  hal_init_pins();
  fb::init();
  fb::comms_init();
  next_tick_us = micros() + 5000;
}

void loop() {
  uint32_t now = micros();
  if ((int32_t)(now - next_tick_us) >= 0) {
    next_tick_us += 5000;
    if ((int32_t)(now - next_tick_us) > 0) next_tick_us = now + 5000;     // fell behind: do not burst
    fb::tick();
    uint32_t used = micros() - now;
    if (used > worst_us) worst_us = used;
    // START button: press = start, press while running = stop (held 50 ms against bounce)
    bool b = hal_button_start();
    if (b && !btn_prev) { btn_t0 = millis(); btn_fired = false; }
    if (b && !btn_fired && millis() - btn_t0 >= 50) {
      btn_fired = true;
      if (fb::running()) fb::cmd_stop(); else fb::cmd_start(false);
    }
    btn_prev = b;
  }
  fb::comms_poll(worst_us);
  worst_us = 0;
}
