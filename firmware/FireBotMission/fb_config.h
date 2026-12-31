// Pins - the same as the wiring diagrams in the app (Wiring tab).  Change here only if you rewired.
#pragma once
#include <Arduino.h>

#if defined(ARDUINO_ARCH_AVR)                 // ---------- Arduino Uno / Nano ----------
  // S1 = far LEFT ... S5 = far RIGHT.  The Uno has no 3 free pins left, so 8 sensors need the STM32.
  #define FB_SENSOR_PINS 5
  static const uint8_t FB_PIN_SENSOR[FB_SENSOR_PINS] = {A5, A4, A3, A2, A1};
  #define FB_PIN_FLAME      A0                // analog module AO (set the setting flame_adc = 1 to use it as analog)
  #define FB_PIN_PUMP       8
  #define FB_PIN_BUTTON     7                 // to GND when pressed
  #define FB_PIN_SIDE_SW    -1                // optional: switch to GND = RED, open = BLUE (e.g. 6); -1 = not fitted
  #define FB_PIN_LED        LED_BUILTIN
  #define FB_L_PWM 3
  #define FB_L_IN1 2
  #define FB_L_IN2 4
  #define FB_R_PWM 5
  #define FB_R_IN1 10
  #define FB_R_IN2 12
  #define FB_SERIAL         Serial
  #define FB_ANALOG_MAX     1023
#else                                         // ---------- STM32F103 Blue Pill (STM32duino) ----------
  // Listed S1 first: S1 = far RIGHT, numbers go up to the LEFT (same as the CubeIDE project STM32_PPI_FireBot_Code).
  // 5 sensors: S1..S5 = PB7, PB14, PB10, PB11, PB12 (S5 far left); 8 sensors: + S6..S8 = PB3, PB4, PB6 (S8 far left).
  #define FB_SENSOR_PINS 8
  #define FB_SENSOR_S1_RIGHT 1
  static const uint8_t FB_PIN_SENSOR[FB_SENSOR_PINS] = {PB7, PB14, PB10, PB11, PB12, PB3, PB4, PB6};
  #define FB_PIN_FLAME      PB13
  #define FB_PIN_PUMP       PB15
  #define FB_PIN_BUTTON     PA8
  #define FB_PIN_SIDE_SW    -1                // e.g. PB5
  #define FB_PIN_LED        PB9
  #define FB_L_PWM PA0
  #define FB_L_IN1 PA10
  #define FB_L_IN2 PA11
  #define FB_R_PWM PA1
  #define FB_R_IN1 PA12
  #define FB_R_IN2 PA15
  #define FB_SERIAL         Serial2           // PA2/PA3 = the ESP8266 bridge in the diagram. For the USB cable use SerialUSB / Serial.
  #define FB_ANALOG_MAX     4095
#endif
#define FB_BAUD 115200
