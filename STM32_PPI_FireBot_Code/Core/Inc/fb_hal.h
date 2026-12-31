/* fb_hal.h - hardware layer. Everything the robot logic needs from the outside world is listed here.
 * fb_hal_stm32.c implements it with the CubeMX HAL (same list as firmware/FireBotMission/fb_hal.h). */
#ifndef FB_HAL_H
#define FB_HAL_H
#include <stdbool.h>
#include <stdint.h>

uint32_t hal_millis(void);
uint32_t hal_micros(void);
uint8_t  hal_read_sensors(void);              /* bit0 = far LEFT ... bit n-1 = far RIGHT (= sensor S1); 1 = pin reads HIGH */
uint8_t  hal_sensor_count(void);              /* line-sensor inputs this board has: 5 or 8 (setting n_sens is limited to it) */
bool     hal_flame_digital(void);             /* true = flame pin reads HIGH */
uint16_t hal_flame_analog(void);              /* 0..1023 (0 when no analog flame sensor is wired) */
void     hal_motor(int16_t left, int16_t right);   /* -255..255, forward = positive; polarity/trim already applied */
void     hal_pump(bool on);
bool     hal_button_start(void);              /* true while a START button is held */
int8_t   hal_side_switch(void);               /* -1 = no choice, 0 = BLUE, 1 = RED */
void     hal_led(bool on);
uint8_t  hal_servo_test(int angle);           /* TEST mode: turn the flame-sensor servo to 0..180 deg; returns an ACK code */
int      hal_servo_angle(void);               /* angle the servo is at now (for telemetry) */

void     hal_store_read(uint16_t addr, void* dst, uint16_t n);     /* non-volatile memory (flash pages) */
void     hal_store_write(uint16_t addr, const void* src, uint16_t n);
void     hal_store_commit(void);

int      hal_serial_read(void);               /* -1 when nothing is waiting */
uint16_t hal_serial_free(void);               /* bytes that can be written now without waiting */
void     hal_serial_write(const uint8_t* data, uint16_t n);

#endif
