/* firebot_config.h - pins, compile options and the parameter table */
#ifndef FIREBOT_CONFIG_H
#define FIREBOT_CONFIG_H

#include "main.h"

#define FW_VERSION "2.0-STM"

/* =====================================
 * 1. ការកំណត់ Pin (ប្រើ User Label ពី STM32CubeMX)
 * ===================================== */
/* Line sensors in PHYSICAL order, left -> right (same wiring as the old code):
 * PB12, PB11, PB10, PB14, PB7.  CubeMX labels count the other way: S5 is on the left. */
#define LINE_PORTS  { S5_GPIO_Port, S4_GPIO_Port, S3_GPIO_Port, S2_GPIO_Port, S1_GPIO_Port }
#define LINE_PINS   { S5_Pin,       S4_Pin,       S3_Pin,       S2_Pin,       S1_Pin       }

/* Start button: PA8, pull-up, pressed = LOW (same as the old code) */
#define FB_BTN_PORT   GPIOA
#define FB_BTN_PIN    GPIO_PIN_8
/* Blue Pill on-board LED (heartbeat) */
#define FB_LED_PORT   GPIOC
#define FB_LED_PIN    GPIO_PIN_13

/* =====================================
 * 2. ជម្រើសពេល Compile
 * ===================================== */
#define CONTROL_PERIOD_US       5000U      /* 200 Hz control loop */
#define ENABLE_PUMP_TEST        1          /* 1 = GUI may pulse the pump in TEST state only */
#define FB_USE_ADC1             0          /* 1 only after enabling ADC1 in CubeMX (analog flame sensor) */
#define FB_USE_WATCHDOG         1          /* 1 = IWDG resets the MCU (pump off) if the program hangs */
#define PUMP_TEST_MAX_MS        500
#define PUMP_TEST_COOLDOWN_MS   3000U
#define TEST_MOTOR_TIMEOUT_MS   600U
#define HOST_TIMEOUT_MS         1500U

/* Settings storage: the STM32F103 has no EEPROM, so the last two 1 KB flash pages are used.
 * In STM32F103C8TX_FLASH.ld set   FLASH ... LENGTH = 62K                                   */
#define FB_FLASH_PAGE_A         0x0800F800U
#define FB_FLASH_PAGE_B         0x0800FC00U
#define FB_FLASH_PAGE_BYTES     1024U

/* =====================================
 * 3. តារាង Parameter  X(id, "name", default, min, max)
 *    The first 69 are the same as the Arduino version. Motor speeds use 0..255
 *    and are scaled to the TIM2 period automatically (old 820/999  =  209/255).
 * ===================================== */
#define PARAM_LIST(X) \
  X(P_LINE_LEVEL,"line_level",0,0,1)      /* LINE_DETECT_LEVEL: 0 = RESET means line */ \
  X(P_INV_L,"inv_l",0,0,1) \
  X(P_INV_R,"inv_r",0,0,1) \
  X(P_TRIM_L,"trim_l",100,50,120) \
  X(P_TRIM_R,"trim_r",100,50,120) \
  X(P_ADAPT,"adapt",1,0,1) \
  X(P_KP,"kp",36,0,150)                   /* old Kp 14 is about 36 in these units */ \
  X(P_KI,"ki",0,0,50) \
  X(P_KD,"kd",5,0,50) \
  X(P_KP_MIN,"kp_min",18,0,150) \
  X(P_KP_MAX,"kp_max",75,0,150) \
  X(P_KI_MIN,"ki_min",0,0,50) \
  X(P_KI_MAX,"ki_max",10,0,50) \
  X(P_KD_MIN,"kd_min",2,0,50) \
  X(P_KD_MAX,"kd_max",14,0,50) \
  X(P_I_LIM,"i_lim",1.0f,0,5) \
  X(P_D_TAU,"d_tau",40,0,200) \
  X(P_SPD_BASE,"spd_base",150,0,255) \
  X(P_SPD_MAX,"spd_max",180,0,255) \
  X(P_SPD_MIN,"spd_min",100,0,255) \
  X(P_SLOW,"slow_gain",25,0,100) \
  X(P_ACCEL,"accel",200,10,1000) \
  X(P_E_SMALL,"e_small",0.6f,0,2) \
  X(P_E_LARGE,"e_large",1.0f,0.1f,2) \
  X(P_STABLE_MS,"stable_ms",600,50,5000) \
  X(P_OSC_WIN,"osc_win",1200,200,5000) \
  X(P_OSC_CNT,"osc_count",5,2,8) \
  X(P_KP_BOOST,"kp_boost",1.30f,1,2) \
  X(P_KD_BOOST,"kd_boost",1.20f,1,2) \
  X(P_KP_CALM,"kp_calm",0.75f,0.4f,1) \
  X(P_KD_CALM,"kd_calm",1.35f,1,2) \
  X(P_KP_RATE,"kp_rate",40,1,300) \
  X(P_KI_RATE,"ki_rate",8,0.5f,100) \
  X(P_KD_RATE,"kd_rate",8,0.5f,100) \
  X(P_CROSS_MIN,"cross_min",4,3,5) \
  X(P_CROSS_ON,"cross_on",3,1,50) \
  X(P_CROSS_OFF,"cross_off",4,1,50) \
  X(P_CROSS_LOCK,"cross_lock",200,0,2000) \
  X(P_CROSS_SPD,"cross_spd",120,0,255) \
  X(P_CROSS_TO,"cross_to",1500,200,10000) \
  X(P_CROSS_ADV,"cross_adv",0,0,1000) \
  X(P_TARGET,"target",3,0,50)             /* TARGET_CROSSING */ \
  X(P_LOST_CYC,"lost_cyc",8,1,100) \
  X(P_GAP_MS,"gap_ms",100,0,1000) \
  X(P_REC_SPD,"rec_spd",130,0,255) \
  X(P_REC_SWEEP,"rec_sweep",450,100,3000) \
  X(P_REC_TO,"rec_to",1600,200,10000)     /* RECOVERY_TIMEOUT_MS */ \
  X(P_FIRE_LOW,"fire_low",1,0,1)          /* analog flame mode only */ \
  X(P_FIRE_TH,"fire_th",512,0,1023)       /* analog flame mode only */ \
  X(P_SCAN_LO,"scan_lo",0,0,180)          /* SERVO_RIGHT_ANGLE */ \
  X(P_SCAN_HI,"scan_hi",180,0,180)        /* SERVO_LEFT_ANGLE */ \
  X(P_SCAN_STEP,"scan_step",10,5,45) \
  X(P_SETTLE,"settle",100,30,1000) \
  X(P_SMP_N,"smp_n",5,1,30) \
  X(P_SMP_MS,"smp_ms",15,5,100) \
  X(P_SMP_HIT,"smp_hit",3,1,30)           /* FLAME_CONFIRM_HITS */ \
  X(P_NOZ_ANG,"noz_ang",90,0,180)         /* SERVO_CENTER_ANGLE */ \
  X(P_LEFT_HI,"left_hi",1,0,1) \
  X(P_PROBE,"probe",20,5,45) \
  X(P_AIM_SPD,"aim_spd",140,0,255) \
  X(P_AIM_PULSE,"aim_pulse",70,20,500) \
  X(P_AIM_MSDEG,"aim_msdeg",4,0,30) \
  X(P_AIM_TO,"aim_to",10000,1000,30000) \
  X(P_AIM_MARGIN,"aim_margin",30,0,300) \
  X(P_PUMP_MS,"pump_ms",1500,100,8000)    /* PUMP_DURATION_MS */ \
  X(P_VFY_MS,"vfy_ms",800,200,8000) \
  X(P_MAX_SPRAY,"max_spray",3,1,10)       /* MAX_SPRAY_ATTEMPTS */ \
  X(P_START_DLY,"start_dly",500,0,5000) \
  X(P_TELE_MS,"tele_ms",50,20,1000) \
  /* ----- STM32 options (features of the old STM32 program, OFF = behave like Arduino) ----- */ \
  X(P_SENS_REV,"sens_rev",0,0,1)          /* 1 = reverse the sensor order */ \
  X(P_FLAME_ON,"flame_on",1,0,1)          /* FLAME_ON_STATE: 1 = HIGH means fire (digital) */ \
  X(P_FLAME_ADC,"flame_adc",0,0,1)        /* 1 = analog flame sensor (needs ADC1 in CubeMX) */ \
  X(P_REV_LIM,"rev_lim",0,0,255)          /* PID may reverse the inner wheel (old: 38) */ \
  X(P_CORNER_EN,"corner_en",0,0,1)        /* 90-degree corner turn when 2 outer sensors see */ \
  X(P_CORNER_ADV,"corner_adv",45,0,500) \
  X(P_CORNER_SPD,"corner_spd",150,0,255) \
  X(P_CORNER_TO,"corner_to",1500,200,5000) \
  X(P_NOZ_SERVO,"noz_servo",0,0,1)        /* 1 = nozzle moves with the servo, robot does not turn */ \
  X(P_SPRAY_MODE,"spray_mode",0,0,1)      /* 1 = spray until the fire is out */ \
  X(P_SPRAY_LIM,"spray_lim",8000,1000,30000) \
  X(P_OUT_HITS,"out_hits",10,2,100)       /* EXTINGUISH_CONFIRM_HITS */ \
  X(P_RESUME,"resume",0,0,1)              /* 1 = continue the line after each fire point */ \
  X(P_RESUME_MS,"resume_ms",300,0,3000) \
  X(P_SRV_MIN,"srv_min",500,400,1500)     /* servo pulse at 0 deg, us */ \
  X(P_SRV_MAX,"srv_max",2500,1500,2600)   /* servo pulse at 180 deg, us */

typedef enum {
#define X_ENUM(id, n, d, lo, hi) id,
  PARAM_LIST(X_ENUM)
#undef X_ENUM
  PARAM_COUNT
} ParamId;

#endif
