/* firebot_config.h - STM32F103 (Blue Pill) options for the FireBot Mission firmware.
 * Pins come from the CubeMX User Labels in main.h (same as "STM32 Wiring Diagram.png" in the PC app). */
#ifndef FIREBOT_CONFIG_H
#define FIREBOT_CONFIG_H

#include "main.h"

/* Line sensors, listed S1 first. S1 is ALWAYS the far RIGHT sensor; the numbers go up to the left.
 * Setting "n_sens" (5 or 8) says how many are fitted:
 *   5 sensors: S1..S5 = PB7, PB14, PB10, PB11, PB12           (right -> left, S5 = far left)
 *   8 sensors: S1..S5 the same, S6..S8 = PB3, PB4, PB6         (right -> left, S8 = far left)
 * All these pins are 5 V tolerant.  Sensor bar mounted the other way round?  Set "sens_rev" = 1 in the app. */
#define LINE_COUNT  8
#define LINE_PORTS  { S1_GPIO_Port, S2_GPIO_Port, S3_GPIO_Port, S4_GPIO_Port, S5_GPIO_Port, \
                      LINE6_GPIO_Port, LINE7_GPIO_Port, LINE8_GPIO_Port }
#define LINE_PINS   { S1_Pin, S2_Pin, S3_Pin, S4_Pin, S5_Pin, LINE6_Pin, LINE7_Pin, LINE8_Pin }

/* Buttons (pull-up, pressed = LOW):
 *   RED  button PA8 : START / STOP.  With setting side_sw = 1 it also selects the RED side (Team B).
 *   BLUE button PA9 : START / STOP.  With setting side_sw = 1 it also selects the BLUE side (Team A).
 *   With side_sw = 0 (default) both buttons just start, and the side comes from the app (setting "side"). */

/* LEDs: PB9 Led_blue = running, PB8 Led_red = error, PC13 on-board = heartbeat
 * (slow blink = OK, very fast blink = USART2 interrupt NOT enabled in CubeMX -> no PC link) */
#define FB_HB_LED_PORT  Led_board_GPIO_Port
#define FB_HB_LED_PIN   Led_board_Pin

#define FB_USE_ADC1     0          /* 1 only after enabling ADC1 in CubeMX (analog flame sensor, setting flame_adc = 1) */
#define FB_USE_WATCHDOG 1          /* 1 = IWDG resets the MCU (pump off) if the program hangs (about 1 s) */
#define FB_USE_SERVO    1          /* 1 = keep the flame-sensor servo (PA6, TIM3_CH1) at setting noz_ang (straight ahead) */

/* Settings storage: the STM32F103C8 has no EEPROM, so the last two 1 KB flash pages are used in turn.
 * STM32F103C8TX_FLASH.ld must say   FLASH ... LENGTH = 62K   so the program never reaches them. */
#define FB_FLASH_PAGE_A     0x0800F800U
#define FB_FLASH_PAGE_B     0x0800FC00U
#define FB_FLASH_PAGE_BYTES 1024U

#endif
