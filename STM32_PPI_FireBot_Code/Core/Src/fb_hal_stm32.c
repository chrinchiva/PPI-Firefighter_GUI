/* fb_hal_stm32.c - hardware layer of the FireBot Mission firmware for STM32F103 + CubeMX HAL.
 * Motors: TIM2 CH1 (PA0 = ENA, left) and CH2 (PA1 = ENB, right), IN1..IN4 = PA10, PA11, PA12, PA15.
 * Serial: USART2 (PA2 TX, PA3 RX) 115200 8N1, interrupt driven, to the ESP8266 Wi-Fi bridge or a USB-UART. */
#include <string.h>
#include "fb_hal.h"
#include "fb_core.h"
#include "firebot_config.h"

extern TIM_HandleTypeDef htim2;
extern UART_HandleTypeDef huart2;
#if FB_USE_ADC1
extern ADC_HandleTypeDef hadc1;
#endif

/* ================= time ================= */
uint32_t hal_millis(void) { return HAL_GetTick(); }
uint32_t hal_micros(void) { return HAL_GetTick() * 1000U; }      /* not used for control timing */

/* ================= sensors ================= */
uint8_t hal_sensor_count(void) { return LINE_COUNT; }

/* The robot logic wants bit0 = far LEFT ... bit n-1 = far RIGHT.  S1 is the far RIGHT sensor in both modes,
 * so with n sensors S1 goes to bit n-1 and Sn to bit 0 (5: S5 = PB12 far left, 8: S8 = PB6 far left). */
uint8_t hal_read_sensors(void) {
  GPIO_TypeDef *const ports[LINE_COUNT] = LINE_PORTS;
  const uint16_t pins[LINE_COUNT] = LINE_PINS;
  const uint8_t n = (fb_P[P_n_sens] > 6.5f && LINE_COUNT >= 8) ? 8 : 5;
  uint8_t m = 0;
  for (uint8_t k = 0; k < n; k++)                       /* k = 0 is S1 */
    if (HAL_GPIO_ReadPin(ports[k], pins[k]) == GPIO_PIN_SET) m |= (uint8_t)(1u << (n - 1 - k));
  return m;
}

bool hal_flame_digital(void) { return HAL_GPIO_ReadPin(FLAME_SENSOR_GPIO_Port, FLAME_SENSOR_Pin) == GPIO_PIN_SET; }

uint16_t hal_flame_analog(void) {
#if FB_USE_ADC1
  static uint16_t last = 0;
  HAL_ADC_Start(&hadc1);
  if (HAL_ADC_PollForConversion(&hadc1, 2) == HAL_OK) last = (uint16_t)(HAL_ADC_GetValue(&hadc1) >> 2);  /* 12 bit -> 0..1023 */
  return last;
#else
  return 0;
#endif
}

/* ================= outputs ================= */
static void one_motor(GPIO_TypeDef *pa, uint16_t a, GPIO_TypeDef *pb, uint16_t b, uint32_t ch, int16_t v) {
  if (v > 255) v = 255;
  if (v < -255) v = -255;
  HAL_GPIO_WritePin(pa, a, v > 0 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  HAL_GPIO_WritePin(pb, b, v < 0 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  uint32_t full = __HAL_TIM_GET_AUTORELOAD(&htim2) + 1U;          /* follows the CubeMX period (1000) */
  uint32_t duty = (uint32_t)(v < 0 ? -v : v);
  __HAL_TIM_SET_COMPARE(&htim2, ch, duty * full / 255U);
}
void hal_motor(int16_t l, int16_t r) {
  one_motor(IN1_GPIO_Port, IN1_Pin, IN2_GPIO_Port, IN2_Pin, TIM_CHANNEL_1, l);
  one_motor(IN3_GPIO_Port, IN3_Pin, IN4_GPIO_Port, IN4_Pin, TIM_CHANNEL_2, r);
}

void hal_pump(bool on) { HAL_GPIO_WritePin(PUMP_MOTOR_GPIO_Port, PUMP_MOTOR_Pin, on ? GPIO_PIN_SET : GPIO_PIN_RESET); }
void hal_led(bool on)  { HAL_GPIO_WritePin(Led_blue_GPIO_Port, Led_blue_Pin, on ? GPIO_PIN_SET : GPIO_PIN_RESET); }

/* ================= buttons ================= */
static int8_t last_button_side = -1;          /* which button was pressed last: 1 = RED, 0 = BLUE */

bool hal_button_start(void) {
  bool red  = HAL_GPIO_ReadPin(Button_red_GPIO_Port, Button_red_Pin) == GPIO_PIN_RESET;
  bool blue = HAL_GPIO_ReadPin(Button_blue_GPIO_Port, Button_blue_Pin) == GPIO_PIN_RESET;
  if (red && !blue) last_button_side = 1;
  else if (blue && !red) last_button_side = 0;
  return red || blue;
}
int8_t hal_side_switch(void) { return last_button_side; }

/* ================= settings in flash ================= */
#define STORE_MAGIC 0x46424D32U                     /* "FBM2" */
#define STORE_BYTES (FB_FLASH_PAGE_BYTES - 12U)
typedef struct { uint32_t magic, seq; uint8_t data[STORE_BYTES]; uint32_t crc; } Record;
_Static_assert(sizeof(Record) == FB_FLASH_PAGE_BYTES, "record must fill one page");

static Record img;                                  /* RAM copy, written to flash by hal_store_commit() */
static bool img_loaded = false;

static uint32_t crc32(const void *data, uint32_t n) {
  const uint8_t *d = (const uint8_t *)data;
  uint32_t c = 0xFFFFFFFFU;
  while (n--) { c ^= *d++; for (int i = 0; i < 8; i++) c = (c >> 1) ^ (0xEDB88320U & (0U - (c & 1U))); }
  return ~c;
}
static bool valid(const Record *r) { return r->magic == STORE_MAGIC && r->crc == crc32(r, sizeof(Record) - 4); }
static const Record *newest(void) {
  const Record *a = (const Record *)FB_FLASH_PAGE_A, *b = (const Record *)FB_FLASH_PAGE_B;
  bool va = valid(a), vb = valid(b);
  if (va && vb) return (int32_t)(a->seq - b->seq) > 0 ? a : b;
  return va ? a : (vb ? b : 0);
}
static void load_img(void) {
  if (img_loaded) return;
  const Record *r = newest();
  if (r) memcpy(&img, r, sizeof(img));
  else { memset(&img, 0xFF, sizeof(img)); img.seq = 0; }
  img_loaded = true;
}

void hal_store_read(uint16_t addr, void *dst, uint16_t n) {
  load_img();
  if ((uint32_t)addr + n > STORE_BYTES) { memset(dst, 0xFF, n); return; }
  memcpy(dst, &img.data[addr], n);
}
void hal_store_write(uint16_t addr, const void *src, uint16_t n) {
  load_img();
  if ((uint32_t)addr + n > STORE_BYTES) return;
  memcpy(&img.data[addr], src, n);
}

static bool pages_free(void) {                      /* the program image must not reach into the settings pages */
  extern uint32_t _sidata, _sdata, _edata;
  uint32_t end = (uint32_t)&_sidata + ((uint32_t)&_edata - (uint32_t)&_sdata);
  return end <= FB_FLASH_PAGE_A;
}

void hal_store_commit(void) {                       /* stalls the CPU ~40 ms: only called when not driving */
  load_img();
  if (!pages_free()) return;
  const Record *old = newest();
  if (old && memcmp(old->data, img.data, STORE_BYTES) == 0) return;           /* unchanged: no flash wear */
  uint32_t page = (old == (const Record *)FB_FLASH_PAGE_A) ? FB_FLASH_PAGE_B : FB_FLASH_PAGE_A;
  img.magic = STORE_MAGIC;
  img.seq = old ? old->seq + 1U : 1U;
  img.crc = crc32(&img, sizeof(Record) - 4);

  FLASH_EraseInitTypeDef erase = {0};
  uint32_t err = 0;
  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = page;
  erase.NbPages = 1;
  HAL_FLASH_Unlock();
  bool ok = HAL_FLASHEx_Erase(&erase, &err) == HAL_OK;
  const uint32_t *w = (const uint32_t *)&img;
  for (uint32_t i = 0; ok && i < sizeof(Record) / 4; i++)
    ok = HAL_FLASH_Program(FLASH_TYPEPROGRAM_WORD, page + 4U * i, w[i]) == HAL_OK;
  HAL_FLASH_Lock();
#if FB_USE_WATCHDOG
  IWDG->KR = 0xAAAA;
#endif
}

/* ================= USART2 ================= */
#define RX_SIZE 256U
static volatile uint8_t rx_ring[RX_SIZE];
static volatile uint16_t rx_head = 0;
static uint16_t rx_tail = 0;
static uint8_t rx_byte;

#define TX_SIZE 512U
static uint8_t tx_ring[TX_SIZE];
static uint16_t tx_head = 0;                         /* written by the main loop */
static volatile uint16_t tx_tail = 0;                /* advanced by the TX interrupt */
static volatile uint16_t tx_len = 0;
static volatile bool tx_busy = false;

static void rx_arm(void) { HAL_UART_Receive_IT(&huart2, &rx_byte, 1); }

static void tx_kick(void) {                         /* call with interrupts off, or from the UART interrupt */
  if (tx_busy || tx_head == tx_tail) return;
  uint16_t t = tx_tail;
  uint16_t n = tx_head > t ? (uint16_t)(tx_head - t) : (uint16_t)(TX_SIZE - t);
  tx_len = n;
  tx_busy = true;
  if (HAL_UART_Transmit_IT(&huart2, &tx_ring[t], n) != HAL_OK) tx_busy = false;
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart) {
  if (huart->Instance != USART2) return;
  uint16_t next = (uint16_t)((rx_head + 1U) % RX_SIZE);
  if (next != rx_tail) { rx_ring[rx_head] = rx_byte; rx_head = next; }
  rx_arm();
}
void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart) {
  if (huart->Instance != USART2) return;
  tx_tail = (uint16_t)((tx_tail + tx_len) % TX_SIZE);
  tx_busy = false;
  tx_kick();
}
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart) {
  if (huart->Instance != USART2) return;
  rx_arm();                                          /* recover after noise / overrun */
  if (huart->gState == HAL_UART_STATE_READY) { tx_busy = false; tx_kick(); }
}

void hal_serial_init(void) { __disable_irq(); rx_arm(); __enable_irq(); }

/* called from the main loop: re-arm RX / TX if a HAL "busy" moment made an interrupt-side call fail */
void hal_serial_service(void) {
  __disable_irq();
  if (huart2.RxState == HAL_UART_STATE_READY) rx_arm();
  if (!tx_busy) tx_kick();
  __enable_irq();
}

bool hal_serial_irq_ok(void) { return NVIC_GetEnableIRQ(USART2_IRQn) != 0; }

int hal_serial_read(void) {
  if (rx_tail == rx_head) return -1;
  uint8_t c = rx_ring[rx_tail];
  rx_tail = (uint16_t)((rx_tail + 1U) % RX_SIZE);
  return c;
}

uint16_t hal_serial_free(void) {
  uint16_t used = (uint16_t)((tx_head + TX_SIZE - tx_tail) % TX_SIZE);
  return (uint16_t)(TX_SIZE - 1U - used);
}

void hal_serial_write(const uint8_t *d, uint16_t n) {
  if (n > hal_serial_free()) return;                 /* never block: drop the piece (the app repeats requests) */
  for (uint16_t i = 0; i < n; i++) { tx_ring[tx_head] = d[i]; tx_head = (uint16_t)((tx_head + 1U) % TX_SIZE); }
  __disable_irq();
  tx_kick();
  __enable_irq();
}
