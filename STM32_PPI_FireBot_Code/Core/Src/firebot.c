/* firebot.c - PPI FireBot Mission firmware for STM32F103 (CubeMX project PPI_FireBOT).
 * Works with PPI FireBot Studio 1.0+ (Mission tab, line counting, BLUE/RED side, JUMP/SKIP).
 * Project: STM32_PPI_FireBot_Code (PPI_FireBOT.ioc) in the PPI-Firefighter_GUI repository.
 * main.c only calls FireBot_Init() once and FireBot_Task() in while(1); CubeMX never overwrites this file.
 *
 * Files:  fb_core.c   robot logic (C port of firmware/FireBotMission/fb_core.cpp in the PC-app repo)
 *         fb_comms.c  serial protocol with the PC app
 *         fb_params.h settings table, generated from firebot/params.py (copy it again when the app adds settings)
 *         fb_hal_stm32.c  pins, PWM, flash storage, USART2 */
#include "firebot.h"
#include "fb_core.h"
#include "fb_hal.h"
#include "firebot_config.h"

extern TIM_HandleTypeDef htim3;
void hal_serial_init(void);
void hal_serial_service(void);
bool hal_serial_irq_ok(void);

extern TIM_HandleTypeDef htim2;
static uint32_t next_tick_ms, worst_us, btn_t0, servo_us;
static bool btn_prev, btn_fired;
static bool dwt_ok;                    /* some Blue Pill clone chips have no working cycle counter */

/* loop-time measurement only (shown in the app); the control timing itself uses SysTick */
static uint32_t micros32(void) { return dwt_ok ? DWT->CYCCNT / (SystemCoreClock / 1000000U) : HAL_GetTick() * 1000U; }

/* Timer clock of TIM2/TIM3 (APB1 timers run at 2 x PCLK1 when APB1 is divided). */
static uint32_t apb1_timer_clock(void) {
  uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
  return ((RCC->CFGR & RCC_CFGR_PPRE1) == RCC_CFGR_PPRE1_DIV1) ? pclk1 : 2U * pclk1;
}

/* Make TIM2 = 1 kHz motor PWM (0..999) and TIM3 = 50 Hz servo (1 us steps) whatever clock CubeMX generated
 * (the .ioc of this project has no HSE/PLL: regenerating would otherwise change the PWM frequency). */
static void timers_fix(void) {
  uint32_t psc = apb1_timer_clock() / 1000000U - 1U;          /* 1 MHz counter */
  TIM2->PSC = psc; TIM2->ARR = 1000U - 1U; TIM2->EGR = TIM_EGR_UG;
  TIM3->PSC = psc; TIM3->ARR = 20000U - 1U; TIM3->EGR = TIM_EGR_UG;
  TIM2->CCR1 = 0; TIM2->CCR2 = 0;
  /* outputs on, even if USER CODE 2 in main.c lost its HAL_TIM_PWM_Start() lines */
  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_1);
  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_2);
#if FB_USE_SERVO
  HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
#endif
}

static void heartbeat_led_init(void) {         /* PC13, in case the .ioc does not configure it */
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOC_CLK_ENABLE();
  g.Pin = FB_HB_LED_PIN; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(FB_HB_LED_PORT, &g);
}

static int servo_test = -1;     /* angle the GUI asked for in TEST mode, -1 = none */
static int servo_now = 90;

uint8_t hal_servo_test(int angle) {
#if FB_USE_SERVO
  if (!fb_test_mode()) return ACK_NOT_ALLOWED;
  servo_test = angle < 0 ? 0 : angle > 180 ? 180 : angle;
  return ACK_OK;
#else
  (void)angle;
  return ACK_DISABLED;
#endif
}

int hal_servo_angle(void) { return servo_now; }

static void servo_hold(void) {
#if FB_USE_SERVO
  /* the flame sensor sits on the servo: keep it at noz_ang (90 = straight ahead);
     in TEST mode the GUI may turn it (slider / flame sweep) until TEST mode ends */
  if (!fb_test_mode()) servo_test = -1;
  float lo = fb_P[P_srv_min], hi = fb_P[P_srv_max];
  int want = fb_servo_target();                        /* FIRE SCAN TEST moves the servo itself */
  float a = servo_test >= 0 ? (float)servo_test : want >= 0 ? (float)want : fb_P[P_noz_ang];
  servo_now = (int)(a + 0.5f);
  uint32_t us = (uint32_t)(lo + (hi - lo) * a / 180.0f);
  if (us != servo_us) { servo_us = us; __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, us); }
#endif
}

void FireBot_EmergencyOff(void) {
  HAL_GPIO_WritePin(PUMP_MOTOR_GPIO_Port, PUMP_MOTOR_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN1_GPIO_Port, IN1_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN2_GPIO_Port, IN2_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN3_GPIO_Port, IN3_Pin, GPIO_PIN_RESET);
  HAL_GPIO_WritePin(IN4_GPIO_Port, IN4_Pin, GPIO_PIN_RESET);
  TIM2->CCR1 = 0;
  TIM2->CCR2 = 0;
}

void FireBot_Init(void) {
  FireBot_EmergencyOff();
  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;      /* cycle counter, only for measuring loop time */
  DWT->CYCCNT = 0;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
  for (volatile int i = 0; i < 100; i++) { }
  dwt_ok = DWT->CYCCNT != 0;
  timers_fix();
  heartbeat_led_init();
  fb_init();                                           /* defaults, then the settings + mission table saved in flash */
  fb_comms_init();
  hal_serial_init();
  servo_hold();
#if FB_USE_WATCHDOG
  __HAL_DBGMCU_FREEZE_IWDG();                          /* do not reset while paused in the debugger */
  IWDG->KR = 0xCCCC; IWDG->KR = 0x5555; IWDG->PR = 3; IWDG->RLR = 1250; IWDG->KR = 0xAAAA;   /* about 1 s */
#endif
  next_tick_ms = HAL_GetTick() + 5U;
}

void FireBot_Task(void) {
  static uint32_t blink_ms = 0;
  uint32_t ms = HAL_GetTick();
#if FB_USE_WATCHDOG
  IWDG->KR = 0xAAAA;
#endif
  /* PC13: slow blink = OK, very fast blink = USART2 global interrupt is NOT enabled in CubeMX */
  if (ms - blink_ms >= (hal_serial_irq_ok() ? 500U : 80U)) { blink_ms = ms; HAL_GPIO_TogglePin(FB_HB_LED_PORT, FB_HB_LED_PIN); }

  if ((int32_t)(ms - next_tick_ms) >= 0) {             /* 5 ms control tick (SysTick: works on every chip) */
    next_tick_ms += 5U;
    if ((int32_t)(ms - next_tick_ms) > 0) next_tick_ms = ms + 5U;    /* fell behind: no burst */
    uint32_t t0 = micros32();
    fb_tick();
    uint32_t used = micros32() - t0;
    if (used > worst_us) worst_us = used;

    /* RED or BLUE button: press = start, press while running = stop (held 50 ms against bounce) */
    bool b = hal_button_start();
    if (b && !btn_prev) { btn_t0 = ms; btn_fired = false; }
    if (b && !btn_fired && ms - btn_t0 >= 50U) {
      btn_fired = true;
      if (fb_running()) fb_cmd_stop(); else fb_cmd_start(false);
    }
    btn_prev = b;

    HAL_GPIO_WritePin(Led_red_GPIO_Port, Led_red_Pin, fb_L.phase == PH_ERROR ? GPIO_PIN_SET : GPIO_PIN_RESET);
    servo_hold();
  }
  hal_serial_service();
  fb_comms_poll(worst_us);
  worst_us = 0;
}
