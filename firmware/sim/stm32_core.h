// Lets sim.cpp run the STM32 C core (STM32_PPI_FireBot_Code/Core/Src/fb_core.c, fb_comms.c) instead of the Arduino one.
// Build with -DSIM_STM32, see build_stm32.sh.
#pragma once
extern "C" {
#include "../../STM32_PPI_FireBot_Code/Core/Inc/fb_core.h"
#include "../../STM32_PPI_FireBot_Code/Core/Inc/fb_hal.h"
}
namespace fb {
using Step = ::fb_Step;
static auto& P = ::fb_P;
static auto& L = ::fb_L;
static auto& steps = ::fb_steps;
using ::EV_CROSS; using ::EV_BAR;
using ::A_GO; using ::A_TURN; using ::A_FIRE; using ::A_WAIT; using ::A_END; using ::A_STOP;
using ::O_CHECK; using ::O_SPRAY; using ::O_UTURN; using ::O_ALL;
using ::D_LEFT; using ::D_RIGHT;
using ::PH_DONE; using ::PH_ERROR; using ::PH_REFILL;
using ::E_FIRE_NOT_OUT;
inline void init() { fb_init(); }
inline void tick() { fb_tick(); }
inline void save() { fb_save(); }
inline uint8_t cmd_start(bool pc) { return fb_cmd_start(pc); }
inline uint8_t cmd_skip() { return fb_cmd_skip(); }
inline bool set_param(int i, float v) { return fb_set_param(i, v); }
inline int param_index(const char* n) { return fb_param_index(n); }
inline void comms_init() { fb_comms_init(); }
inline void comms_poll(uint32_t us) { fb_comms_poll(us); }
}  // namespace fb
uint8_t hal_servo_test(int) { return 0; }
int hal_servo_angle(void) { return 90; }
