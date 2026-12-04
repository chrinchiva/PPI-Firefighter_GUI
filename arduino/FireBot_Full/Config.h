// Config.h - pins, enums and the parameter table
#pragma once
#include <Arduino.h>
#include <avr/pgmspace.h>

#define FW_VERSION "2.0"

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
  ST_SPRAY, ST_VERIFY_FIRE, ST_COMPLETE, ST_NO_FIRE_FOUND, ST_ERROR, ST_TEST
};
enum ErrorCode : uint8_t {
  ERR_NONE, ERR_LINE_LOST, ERR_CROSS_STUCK, ERR_AIM_TIMEOUT, ERR_FIRE_NOT_OUT, ERR_PC_LINK_LOST
};
enum AckCode : uint8_t { ACK_OK, ACK_UNKNOWN, ACK_BAD_ARG, ACK_BAD_STATE, ACK_COOLDOWN, ACK_DISABLED };

// ---------------- PARAMETERS ----------------
// X(id, "name", default, min, max)   -- the GUI uses the same names
#define PARAM_LIST(X) \
  X(P_LINE_LEVEL,"line_level",1,0,1)      /* LINE_DETECT_LEVEL: 1=HIGH means line */ \
  X(P_INV_L,"inv_l",0,0,1) \
  X(P_INV_R,"inv_r",0,0,1) \
  X(P_TRIM_L,"trim_l",100,50,120)         /* % */ \
  X(P_TRIM_R,"trim_r",100,50,120) \
  X(P_ADAPT,"adapt",1,0,1)                /* 0 = fixed PID */ \
  X(P_KP,"kp",38,0,150)                   /* KP_BASE */ \
  X(P_KI,"ki",4,0,50)                     /* KI_BASE */ \
  X(P_KD,"kd",5,0,50)                     /* KD_BASE */ \
  X(P_KP_MIN,"kp_min",18,0,150) \
  X(P_KP_MAX,"kp_max",75,0,150) \
  X(P_KI_MIN,"ki_min",0,0,50) \
  X(P_KI_MAX,"ki_max",10,0,50) \
  X(P_KD_MIN,"kd_min",2,0,50) \
  X(P_KD_MAX,"kd_max",14,0,50) \
  X(P_I_LIM,"i_lim",1.0,0,5)              /* integral limit (error*s) */ \
  X(P_D_TAU,"d_tau",40,0,200)             /* D low-pass filter, ms */ \
  X(P_SPD_BASE,"spd_base",120,0,255) \
  X(P_SPD_MAX,"spd_max",155,0,255) \
  X(P_SPD_MIN,"spd_min",75,0,255) \
  X(P_SLOW,"slow_gain",25,0,100)          /* PWM removed per 1.0 of |error| */ \
  X(P_ACCEL,"accel",150,10,1000)          /* PWM per second */ \
  X(P_E_SMALL,"e_small",0.6,0,2) \
  X(P_E_LARGE,"e_large",1.0,0.1,2) \
  X(P_STABLE_MS,"stable_ms",600,50,5000) \
  X(P_OSC_WIN,"osc_win",1200,200,5000) \
  X(P_OSC_CNT,"osc_count",5,2,8) \
  X(P_KP_BOOST,"kp_boost",1.30,1,2) \
  X(P_KD_BOOST,"kd_boost",1.20,1,2) \
  X(P_KP_CALM,"kp_calm",0.75,0.4,1) \
  X(P_KD_CALM,"kd_calm",1.35,1,2) \
  X(P_KP_RATE,"kp_rate",40,1,300)         /* max Kp change per second */ \
  X(P_KI_RATE,"ki_rate",8,0.5,100) \
  X(P_KD_RATE,"kd_rate",8,0.5,100) \
  X(P_CROSS_MIN,"cross_min",4,3,5)        /* sensors that mean cross line */ \
  X(P_CROSS_ON,"cross_on",3,1,50)         /* cycles to confirm */ \
  X(P_CROSS_OFF,"cross_off",4,1,50)       /* cycles to release */ \
  X(P_CROSS_LOCK,"cross_lock",200,0,2000) /* ms */ \
  X(P_CROSS_SPD,"cross_spd",100,0,255) \
  X(P_CROSS_TO,"cross_to",1500,200,10000) \
  X(P_CROSS_ADV,"cross_adv",0,0,1000)     /* ms driven past target cross before stop */ \
  X(P_TARGET,"target",3,0,50)             /* TARGET_CROSSING, 0 = never stop */ \
  X(P_LOST_CYC,"lost_cyc",8,1,100) \
  X(P_GAP_MS,"gap_ms",100,0,1000) \
  X(P_REC_SPD,"rec_spd",100,0,255) \
  X(P_REC_SWEEP,"rec_sweep",550,100,3000) /* ms to first side, then 2x back */ \
  X(P_REC_TO,"rec_to",2000,200,10000)     /* RECOVERY_TIMEOUT_MS */ \
  X(P_FIRE_LOW,"fire_low",1,0,1)          /* 1 = low analog value means fire */ \
  X(P_FIRE_TH,"fire_th",400,0,1023) \
  X(P_SCAN_LO,"scan_lo",20,0,180) \
  X(P_SCAN_HI,"scan_hi",160,0,180) \
  X(P_SCAN_STEP,"scan_step",10,5,45) \
  X(P_SETTLE,"settle",150,30,1000)        /* servo settle ms */ \
  X(P_SMP_N,"smp_n",7,1,30) \
  X(P_SMP_MS,"smp_ms",20,5,100) \
  X(P_SMP_HIT,"smp_hit",5,1,30) \
  X(P_NOZ_ANG,"noz_ang",90,0,180)         /* servo angle that matches the fixed nozzle */ \
  X(P_LEFT_HI,"left_hi",1,0,1)            /* 1 = larger servo angle looks LEFT */ \
  X(P_PROBE,"probe",20,5,45) \
  X(P_AIM_SPD,"aim_spd",110,0,255) \
  X(P_AIM_PULSE,"aim_pulse",70,20,500) \
  X(P_AIM_MSDEG,"aim_msdeg",4,0,30)       /* first turn: ms per degree */ \
  X(P_AIM_TO,"aim_to",10000,1000,30000) \
  X(P_AIM_MARGIN,"aim_margin",30,0,300) \
  X(P_PUMP_MS,"pump_ms",1500,100,8000)    /* PUMP_DURATION_MS */ \
  X(P_VFY_MS,"vfy_ms",1200,200,8000) \
  X(P_MAX_SPRAY,"max_spray",3,1,10)       /* MAX_SPRAY_ATTEMPTS */ \
  X(P_START_DLY,"start_dly",500,0,5000) \
  X(P_TELE_MS,"tele_ms",50,20,1000)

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
