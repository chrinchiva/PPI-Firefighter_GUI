// Config.h - pins, enums and the parameter table
#pragma once
#include <Arduino.h>
#include <avr/pgmspace.h>

#define FW_VERSION "3.0-mission"

// ---------------- PINS (no pin is used twice) ----------------
const uint8_t PIN_LINE[5] = {A5, A4, A3, A2, A1};   // S1 (left) = A5 ... S5 (right) = A1 : sensor bar mounted reversed
const uint8_t PIN_FLAME = A0;
const uint8_t PIN_ENA = 3,  PIN_IN1 = 2,  PIN_IN2 = 4;    // LEFT motor  (PWM = Timer2)
const uint8_t PIN_ENB = 5,  PIN_IN3 = 10, PIN_IN4 = 12;   // RIGHT motor (PWM = Timer0)
const uint8_t PIN_BUTTON = 7;                             // to GND, INPUT_PULLUP
const uint8_t PIN_PUMP = 8;                               // MOSFET gate
const uint8_t PIN_SERVO = 9;                              // Servo.h uses Timer1

// ---------------- COMPILE-TIME OPTIONS ----------------
#define SERIAL_BAUD       115200
#define CONTROL_PERIOD_US 5000UL   // 200 Hz control loop
#define ENABLE_PUMP_TEST  1        // 1 = GUI may pulse the pump in TEST state only. 0 = pump only in SPRAY
const unsigned long PUMP_TEST_MAX_MS = 500;
const unsigned long PUMP_TEST_COOLDOWN_MS = 3000;
const unsigned long TEST_MOTOR_TIMEOUT_MS = 600;   // test motors stop if not refreshed
const unsigned long HOST_TIMEOUT_MS = 1500;        // PC-started run stops if PC goes silent

// ---------------- STATES / ERRORS ----------------
enum State : uint8_t {
  ST_WAIT_START, ST_FOLLOW_LINE, ST_RECOVER_LINE, ST_SCAN_FIRE, ST_AIM,
  ST_SPRAY, ST_VERIFY_FIRE, ST_COMPLETE, ST_NO_FIRE_FOUND, ST_ERROR, ST_TEST,
  // mission states (appended: the numbers of the older states stay the same)
  ST_ADVANCE, ST_TURN, ST_UTURN, ST_STOP_WAIT, ST_RUN_END
};
enum ErrorCode : uint8_t {
  ERR_NONE, ERR_LINE_LOST, ERR_CROSS_STUCK, ERR_AIM_TIMEOUT, ERR_FIRE_NOT_OUT, ERR_PC_LINK_LOST,
  ERR_TURN_TIMEOUT
};
enum AckCode : uint8_t { ACK_OK, ACK_UNKNOWN, ACK_BAD_ARG, ACK_BAD_STATE, ACK_COOLDOWN, ACK_DISABLED };

// ---------------- PARAMETERS ----------------
// The list comes from fb_params.h, which is GENERATED from firebot/params.py (tools/gen_fb_params.py).
#include "fb_params.h"

enum ParamId : uint8_t {
#define X_ENUM(id, n, d, lo, hi) id,
  PARAM_LIST(X_ENUM)
#undef X_ENUM
  PARAM_COUNT
};

struct ParamInfo { char name[11]; float def, lo, hi; };
const ParamInfo PARAM_INFO[PARAM_COUNT] PROGMEM = {
#define X_INFO(id, n, d, lo, hi) {n, d, lo, hi},
  PARAM_LIST(X_INFO)
#undef X_INFO
};
