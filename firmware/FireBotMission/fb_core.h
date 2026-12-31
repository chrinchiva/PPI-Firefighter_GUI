// PPI FireBot Mission firmware - robot logic (no hardware access except through fb_hal.h).
#pragma once
#include <stdint.h>
#include "fb_params.h"

#define FB_VERSION      "2.1.0"
#define FB_MAX_STEPS    12
#define FB_ALT_NONE     255

namespace fb {

// ---- mission table -------------------------------------------------------------------------------
enum Ev  : uint8_t { EV_CROSS = 0, EV_BAR = 1 };                 // CROSS = 3+ sensors black, BAR = all 5 black
enum Act : uint8_t { A_GO = 0, A_TURN = 1, A_FIRE = 2, A_WAIT = 3, A_END = 4, A_STOP = 5, A_COUNT = 6 };
enum Dir : uint8_t { D_LEFT = 0, D_RIGHT = 1 };
enum Opt : uint8_t { O_CHECK = 1, O_SPRAY = 2, O_UTURN = 4, O_ALL = 7 };   // switches of a FIRE step: flame check, spray, U-turn

struct Step {
  uint8_t  on;        // 0 = SKIP this step (counted, the robot just drives straight over it), 1 = both teams, 2 = BLUE only, 3 = RED only
  uint8_t  ev;        // Ev: which kind of line this step waits for
  uint8_t  act;       // Act: what to do
  uint8_t  dir;       // D_LEFT / D_RIGHT, written for the BLUE side; RED mirrors it automatically
  uint16_t adv;       // ms to drive forward before a TURN (0 = use setting turn_adv)
  uint16_t wait;      // ms to stand still for WAIT / END (0 = use setting refill_ms)
  uint8_t  alt_act;   // action to use when a fire is already out and setting fire_skip = 1 (FB_ALT_NONE = no alternative)
  uint8_t  alt_dir;
  uint8_t  alt_next;  // step to continue with after the alternative (0 = the next one)
  uint8_t  opt;       // FIRE: O_CHECK + O_SPRAY + O_UTURN (7 = all, the normal way)
};

// ---- run phases ----------------------------------------------------------------------------------
enum Phase : uint8_t {
  PH_WAIT = 0, PH_START_DELAY, PH_FOLLOW, PH_ADVANCE, PH_BRAKE, PH_TURN_OUT, PH_TURN_IN, PH_UTURN_OUT, PH_UTURN_IN,
  PH_LOOK, PH_SPRAY, PH_VERIFY, PH_REFILL, PH_END_RUN, PH_END_ROLL, PH_RECOVER, PH_DONE, PH_ERROR, PH_TEST, PH_COUNT
};

// telemetry "state" numbers = indexes of STATES in firebot/protocol.py
enum State : uint8_t {
  S_WAIT_START = 0, S_FOLLOW_LINE, S_RECOVER_LINE, S_SCAN_FIRE, S_AIM, S_SPRAY, S_VERIFY_FIRE, S_COMPLETE,
  S_NO_FIRE_FOUND, S_ERROR, S_TEST, S_TURN, S_U_TURN, S_REFILL, S_END_RUN, S_PASS_CROSS, S_STOPPING
};
enum Err : uint8_t { E_NONE = 0, E_LINE_LOST, E_CROSS_STUCK, E_AIM_TIMEOUT, E_FIRE_NOT_OUT, E_PC_LINK_LOST };
enum Flag : uint16_t { F_ADAPT = 1, F_OSC = 2, F_FAST = 4, F_CROSS = 8, F_PUMP = 16, F_FLAME = 32, F_TUNE = 64, F_REMOTE = 128 };
enum Ack : uint8_t { ACK_OK = 0, ACK_UNKNOWN, ACK_BAD_VALUE, ACK_NOT_ALLOWED, ACK_COOLDOWN, ACK_DISABLED };

// ---- live values (read by the communication code) -------------------------------------------------------------
struct Live {
  uint8_t  phase;
  uint8_t  mask;          // line sensors after polarity / order settings, bit0 = S1
  float    pos, err, p, i, d, corr, kp, ki, kd;
  int16_t  base, pwm_l, pwm_r;
  uint16_t flame;
  uint8_t  spray;         // number of spray bursts so far
  uint8_t  error;
  uint16_t flags;
  uint8_t  count;         // lines counted so far
  uint8_t  step;          // number of the step waiting for the next line (1-based)
  uint8_t  side;          // 0 BLUE, 1 RED (the side used by the run in progress)
  uint8_t  fire_done;
  uint8_t  ignored;       // lines that did not match the step (wrong kind)
  uint8_t  lastev;        // 0 none, 1 cross, 2 bar
};

extern float P[P_COUNT];
extern Step  steps[FB_MAX_STEPS];
extern Live  L;

void     init();                         // defaults, then values saved in memory (if any)
void     defaults_params();
void     defaults_steps();
bool     load_saved();
void     save();
void     tick();                         // call every 5 ms
uint8_t  state_number();

// commands (return an Ack code)
uint8_t  cmd_start(bool from_pc);
void     cmd_stop();
uint8_t  cmd_tune();
uint8_t  cmd_test(bool on);
uint8_t  cmd_motor(int l, int r);
uint8_t  cmd_pump(int ms);
uint8_t  cmd_jump(int step, int fire_done);
uint8_t  cmd_skip();
uint8_t  cmd_side(int side);
void     heartbeat();                    // PC heartbeat received
bool     running();                      // a mission / tune run is in progress
int      param_index(const char* name);
bool     set_param(int idx, float value);
bool     set_step(int idx, const Step& s);   // idx is 1-based
const char* param_name(int idx, char* buf);  // copies the name to buf (flash-safe)

}  // namespace fb
