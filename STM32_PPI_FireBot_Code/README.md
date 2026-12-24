# STM32_PPI_FireBot_Code - STM32F103C8 (Blue Pill) firmware for PPI FireBot Studio

CubeIDE project `PPI_FireBOT`. Same robot logic, settings and protocol as `firmware/FireBotMission` (Arduino),
so the PC app's Mission tab, Settings, TEST mode, JUMP/SKIP and BLUE/RED side all work.

## Build and upload
1. STM32CubeIDE: File > Import > Existing Projects into Workspace > this folder.
2. Project > Clean, then Build (hammer). Run (or Debug) with the ST-Link: SWDIO = PA13, SWCLK = PA14.
3. PC app: connect (`socket://192.168.4.1:2323` for the ESP8266 Wi-Fi bridge, or the COM port of a USB-UART on PA2/PA3),
   press **Read from robot**, send the mission table, press **Save to robot EEPROM**.

## Pins (= "STM32 Wiring Diagram.png" in the app)
| Function | Pin | Label |
|---|---|---|
| Line sensor OUT1 (far LEFT) ... OUT5 | PB12, PB11, PB10, PB14, PB7 | S5, S4, S3, S2, S1 |
| 8-sensor bar only: OUT6 ... OUT8 (far RIGHT) | PB3, PB4, PB6 (5 V tolerant) | LINE6, LINE7, LINE8 |
| Flame sensor (digital DO) | PB13 | FLAME_SENSOR |
| Pump MOSFET | PB15 | PUMP_MOTOR |
| Left motor ENA (PWM) / IN1 / IN2 | PA0 (TIM2_CH1) / PA10 / PA11 | IN1, IN2 |
| Right motor ENB (PWM) / IN3 / IN4 | PA1 (TIM2_CH2) / PA12 / PA15 | IN3, IN4 |
| Servo (flame sensor) | PA6 (TIM3_CH1) | |
| USART2 to ESP8266 | PA2 TX -> ESP RX (D7), PA3 RX <- ESP TX (D4) | |
| RED button / BLUE button (to GND) | PA8 / PA9 | Button_red, Button_blue |
| Error LED / running LED | PB8 / PB9 | Led_red, Led_blue |
| On-board LED (heartbeat) | PC13 | Led_board |

Clock: 8 MHz crystal, PLL x9 = 72 MHz. TIM2 = 1 kHz motor PWM, TIM3 = 50 Hz servo. Last 2 KB of flash = saved settings
(linker script FLASH = 62K).

## 5 or 8 line sensors
Set `n_sens` = 5 or 8 in the app (Calibration tab, or Settings > Motors & sensors), type the real sensor `pitch`, press
**Save to robot EEPROM**. Nothing else changes: the position stays -2..+2, so PID gains, the mission table and all
other settings work as before (`stop_min` / `cross_min` are scaled for 8 automatically).
With a 5-sensor bar, PB3/PB4/PB6 are ignored and can stay unconnected.

## LEDs
- PC13 slow blink = running OK; very fast blink = USART2 interrupt disabled (no PC link).
- PB9 on = mission / test run moving. PB8 on = stopped with an error (line lost, PC link lost, ...).

## Buttons
RED or BLUE: press = start, press while running = stop. With setting `side_sw = 1` the button also chooses the side
(RED = Team B, BLUE = Team A); with `side_sw = 0` the side comes from the app.

## Regenerating code from PPI_FireBOT.ioc
Allowed: all robot code is in its own files or inside `USER CODE` blocks. After *Generate Code* check that
`STM32F103C8TX_FLASH.ld` still says `LENGTH = 62K` for FLASH.

## Files
- `Core/Src/firebot.c` - FireBot_Init / FireBot_Task (5 ms loop on SysTick, buttons, LEDs, servo)
- `Core/Src/fb_core.c` - robot logic: line following, line counting, mission table, fire fighting (C port of fb_core.cpp)
- `Core/Src/fb_comms.c` - protocol with the PC app
- `Core/Src/fb_hal_stm32.c` - pins, motor PWM, flash storage, USART2 buffers
- `Core/Inc/fb_params.h` - settings table generated from `firebot/params.py` (copy it again when the app gets new settings)
- `_cubemx_original/` - the empty files CubeMX first created (for reference, not compiled)
