/* fb_core.h - PPI FireBot Mission firmware, robot logic (C port of firmware/FireBotMission/fb_core.h).
 * Numbers, names and order are the contract with PPI FireBot Studio (firebot/protocol.py): keep them identical. */
#ifndef FB_CORE_H
#define FB_CORE_H
#include <stdbool.h>
#include <stdint.h>
#include "fb_params.h"

#define FB_VERSION      "2.1.0-stm32"
#define FB_MAX_STEPS    12
#define FB_ALT_NONE     255

/* ---- mission table ---- */
enum { EV_CROSS = 0, EV_BAR = 1 };
enum { A_GO = 0, A_TURN = 1, A_FIRE = 2, A_WAIT = 3, A_END = 4, A_STOP = 5, A_COUNT = 6 };
enum { D_LEFT = 0, D_RIGHT = 1 };
enum { O_CHECK = 1, O_SPRAY = 2, O_UTURN = 4, O_ALL = 7 };   /* switches of a FIRE step: flame check, spray, U-turn */

typedef struct {
  uint8_t  on;        /* 0 = SKIP this step (counted, robot drives straight over it), 1 = both teams, 2 = BLUE only, 3 = RED only */
  uint8_t  ev;        /* EV_CROSS / EV_BAR */
  uint8_t  act;       /* A_... */
  uint8_t  dir;       /* D_LEFT / D_RIGHT for the BLUE side; RED mirrors it */
  uint16_t adv;       /* ms forward before a TURN (0 = setting turn_adv) */
  uint16_t wait;      /* ms standing for WAIT / END (0 = setting refill_ms) */
  uint8_t  alt_act;   /* action when a fire is already out and fire_skip = 1 (FB_ALT_NONE = none) */
  uint8_t  alt_dir;
  uint8_t  alt_next;  /* step after the alternative (0 = next) */
  uint8_t  opt;       /* FIRE: O_CHECK + O_SPRAY + O_UTURN (7 = all, the normal way) */
} fb_Step;

/* ---- run phases ---- */
enum {
  PH_WAIT = 0, PH_START_DELAY, PH_FOLLOW, PH_ADVANCE, PH_BRAKE, PH_TURN_OUT, PH_TURN_IN, PH_UTURN_OUT, PH_UTURN_IN,
  PH_LOOK, PH_SPRAY, PH_VERIFY, PH_REFILL, PH_END_RUN, PH_END_ROLL, PH_RECOVER, PH_DONE, PH_ERROR, PH_TEST,
  PH_SCAN, PH_AIM, PH_FSPRAY, PH_FVERIFY, PH_NOFIRE,   /* bench FIRE SCAN TEST (GUI "SCAN"), STM32 only */
  PH_COUNT
};
/* telemetry "state" numbers = indexes of STATES in firebot/protocol.py */
enum {
  S_WAIT_START = 0, S_FOLLOW_LINE, S_RECOVER_LINE, S_SCAN_FIRE, S_AIM, S_SPRAY, S_VERIFY_FIRE, S_COMPLETE,
  S_NO_FIRE_FOUND, S_ERROR, S_TEST, S_TURN, S_U_TURN, S_REFILL, S_END_RUN, S_PASS_CROSS, S_STOPPING
};
enum { E_NONE = 0, E_LINE_LOST, E_CROSS_STUCK, E_AIM_TIMEOUT, E_FIRE_NOT_OUT, E_PC_LINK_LOST };
enum { F_ADAPT = 1, F_OSC = 2, F_FAST = 4, F_CROSS = 8, F_PUMP = 16, F_FLAME = 32, F_TUNE = 64, F_REMOTE = 128 };
enum { ACK_OK = 0, ACK_UNKNOWN, ACK_BAD_VALUE, ACK_NOT_ALLOWED, ACK_COOLDOWN, ACK_DISABLED };

typedef struct {
  uint8_t  phase;
  uint8_t  mask;
  float    pos, err, p, i, d, corr, kp, ki, kd;
  int16_t  base, pwm_l, pwm_r;
  uint16_t flame;
  uint8_t  spray;
  uint8_t  error;
  uint16_t flags;
  uint8_t  count;
  uint8_t  step;
  uint8_t  side;
  uint8_t  fire_done;
  uint8_t  ignored;
  uint8_t  lastev;
} fb_Live;

extern float   fb_P[P_COUNT];
extern fb_Step fb_steps[FB_MAX_STEPS];
extern fb_Live fb_L;

void     fb_init(void);
void     fb_defaults_params(void);
void     fb_defaults_steps(void);
bool     fb_load_saved(void);
void     fb_save(void);
void     fb_tick(void);                  /* every 5 ms */
uint8_t  fb_state_number(void);

uint8_t  fb_cmd_start(bool from_pc);
void     fb_cmd_stop(void);
uint8_t  fb_cmd_tune(void);
uint8_t  fb_cmd_test(bool on);
bool     fb_test_mode(void);
uint8_t  fb_cmd_scan(void);                    /* FIRE SCAN TEST: sweep the servo, aim, spray, verify */
int      fb_servo_target(void);               /* servo angle the core wants now, -1 = hold noz_ang */                   /* true while in TEST mode (live, not the 5 ms telemetry copy) */
uint8_t  fb_cmd_motor(int l, int r);
uint8_t  fb_cmd_pump(int ms);
uint8_t  fb_cmd_jump(int step, int fire_done);
uint8_t  fb_cmd_skip(void);
uint8_t  fb_cmd_side(int side);
void     fb_heartbeat(void);
bool     fb_running(void);
int      fb_param_index(const char* name);
bool     fb_set_param(int idx, float value);
bool     fb_set_step(int idx, const fb_Step* s);   /* idx is 1-based */
const char* fb_param_name(int idx, char* buf);

/* fb_comms.c */
void fb_comms_init(void);
void fb_comms_poll(uint32_t loop_us);
void fb_comms_parse_line(char* line);

#endif
