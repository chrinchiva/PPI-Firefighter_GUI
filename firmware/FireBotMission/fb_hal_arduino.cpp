// Hardware layer for Arduino Uno/Nano and STM32 (Arduino core).
#if defined(ARDUINO)
#include <Arduino.h>
#include <EEPROM.h>
#include "fb_config.h"
#include "fb_hal.h"
#include "fb_core.h"

uint32_t hal_millis(void) { return millis(); }
uint32_t hal_micros(void) { return micros(); }

uint8_t hal_sensor_count(void) { return FB_SENSOR_PINS; }
uint8_t hal_read_sensors(void) {            // bit0 = far LEFT
  uint8_t m = 0;
#if defined(FB_SENSOR_S1_RIGHT)
  // the list starts with S1 = far RIGHT: with n sensors S1 -> bit n-1, Sn -> bit 0
  const uint8_t n = (fb::P[P_n_sens] > 6.5f && FB_SENSOR_PINS >= 8) ? 8 : 5;
  for (uint8_t k = 0; k < n; k++) if (digitalRead(FB_PIN_SENSOR[k])) m |= (uint8_t)(1 << (n - 1 - k));
#else
  for (uint8_t i = 0; i < FB_SENSOR_PINS; i++) if (digitalRead(FB_PIN_SENSOR[i])) m |= (uint8_t)(1 << i);
#endif
  return m;
}
bool hal_flame_digital(void) { return digitalRead(FB_PIN_FLAME) != 0; }
uint16_t hal_flame_analog(void) {
  int v = analogRead(FB_PIN_FLAME);
  return (uint16_t)((long)v * 1023L / FB_ANALOG_MAX);
}

static void one_motor(uint8_t pwm, uint8_t in1, uint8_t in2, int16_t v) {
  if (v > 255) v = 255;
  if (v < -255) v = -255;
  if (v > 0)      { digitalWrite(in1, HIGH); digitalWrite(in2, LOW);  analogWrite(pwm, v); }
  else if (v < 0) { digitalWrite(in1, LOW);  digitalWrite(in2, HIGH); analogWrite(pwm, -v); }
  else            { digitalWrite(in1, LOW);  digitalWrite(in2, LOW);  analogWrite(pwm, 0); }
}
void hal_motor(int16_t l, int16_t r) {
  one_motor(FB_L_PWM, FB_L_IN1, FB_L_IN2, l);
  one_motor(FB_R_PWM, FB_R_IN1, FB_R_IN2, r);
}
void hal_pump(bool on) { digitalWrite(FB_PIN_PUMP, on ? HIGH : LOW); }
bool hal_button_start(void) { return digitalRead(FB_PIN_BUTTON) == LOW; }
int8_t hal_side_switch(void) {
#if FB_PIN_SIDE_SW >= 0
  return digitalRead(FB_PIN_SIDE_SW) == LOW ? 1 : 0;
#else
  return -1;
#endif
}
void hal_led(bool on) { digitalWrite(FB_PIN_LED, on ? HIGH : LOW); }

void hal_store_read(uint16_t addr, void* dst, uint16_t n) {
  uint8_t* p = (uint8_t*)dst;
  for (uint16_t i = 0; i < n; i++) p[i] = EEPROM.read(addr + i);
}
void hal_store_write(uint16_t addr, const void* src, uint16_t n) {
  const uint8_t* p = (const uint8_t*)src;
  for (uint16_t i = 0; i < n; i++) EEPROM.update(addr + i, p[i]);     // update() only writes changed bytes
}
void hal_store_commit(void) {
#if defined(ARDUINO_ARCH_STM32)
  eeprom_buffer_flush();                                              // STM32duino: EEPROM is emulated in flash
#endif
}

int hal_serial_read(void) { return FB_SERIAL.available() ? FB_SERIAL.read() : -1; }
uint16_t hal_serial_free(void) { return (uint16_t)FB_SERIAL.availableForWrite(); }
void hal_serial_write(const uint8_t* d, uint16_t n) { FB_SERIAL.write(d, n); }

void hal_init_pins(void) {
#if defined(ARDUINO_ARCH_STM32) && defined(STM32F1xx)
  __HAL_RCC_AFIO_CLK_ENABLE();
  __HAL_AFIO_REMAP_SWJ_NOJTAG();             // PB3 / PB4 (sensors 6, 7) become normal pins; SWD upload still works
#endif
  for (uint8_t i = 0; i < FB_SENSOR_PINS; i++) pinMode(FB_PIN_SENSOR[i], INPUT);
  pinMode(FB_PIN_FLAME, INPUT);
  pinMode(FB_PIN_PUMP, OUTPUT); digitalWrite(FB_PIN_PUMP, LOW);
  pinMode(FB_PIN_BUTTON, INPUT_PULLUP);
#if FB_PIN_SIDE_SW >= 0
  pinMode(FB_PIN_SIDE_SW, INPUT_PULLUP);
#endif
  pinMode(FB_PIN_LED, OUTPUT);
  const uint8_t o[] = {FB_L_PWM, FB_L_IN1, FB_L_IN2, FB_R_PWM, FB_R_IN1, FB_R_IN2};
  for (uint8_t i = 0; i < 6; i++) { pinMode(o[i], OUTPUT); digitalWrite(o[i], LOW); }
  FB_SERIAL.begin(FB_BAUD);
}
#endif
