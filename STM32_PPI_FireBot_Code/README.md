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
| Line sensor S1 (far RIGHT) ... S5 | PB7, PB14, PB10, PB11, PB12 | S1, S2, S3, S4, S5 |
| 8-sensor bar only: S6 ... S8 (S8 = far LEFT) | PB3, PB4, PB6 (5 V tolerant) | LINE6, LINE7, LINE8 |
| Flame sensor (digital DO) | PB13 | FLAME_SENSOR |
| Pump MOSFET | PB15 | PUMP_MOTOR |
| Left motor ENA (PWM) / IN1 / IN2 | PA0 (TIM2_CH1) / PA10 / PA11 | IN1, IN2 |
| Right motor ENB (PWM) / IN3 / IN4 | PA1 (TIM2_CH2) / PA12 / PA15 | IN3, IN4 |
| Servo (flame sensor) | PA6 (TIM3_CH1) | held at `noz_ang`; in TEST mode the GUI slider / flame sweep turns it; FIRE SCAN TEST sweeps it |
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
S1 is always the far RIGHT sensor and the numbers go up to the LEFT: 5 sensors = S1..S5 (S5 far left),
8 sensors = the same S1..S5 plus S6, S7, S8 on PB3, PB4, PB6 (S8 far left). The app shows them the same way.
With a 5-sensor bar, PB3/PB4/PB6 are ignored and can stay unconnected.


## Sensor order, team steps and fire switches (2.1.0)
| Setting | Meaning |
|---|---|
| `order5`, `order8` | Order of the sensor wires as one number, 0 = normal. The app writes it (Mission > 1 SENSORS); do not type it by hand. |
| table column `on` | 0 = nobody, 1 = both teams, 2 = BLUE only, 3 = RED only. A step that is not used is counted and driven over. |
| table column `opt` | sum of 1 = check flame, 2 = spray water, 4 = U-turn after the fire (7 = all, the default) |

Coming from firmware 1.2.1 / 2.0: saved settings and the mission table in the robot are kept (the new values get their defaults).
Ready-made files: `Binary/PPI_FireBOT_2.1.0.hex` / `.bin` (bin address 0x08000000).
After a change here run `../firmware/sim/build_stm32.sh`: it tests this exact C code on a simulated field.

## FIRE SCAN TEST (Dashboard button)

Robot standing still, not in a mission: the servo sweeps `scan_lo`..`scan_hi` (step `scan_step`), then the robot
aims at the strongest reading (turns the robot, or only the servo when `noz_servo` = 1), sprays (`spray_mode`,
`spray_lim`, `pump_ms`), checks again after `vfy_ms` and sprays up to `max_spray` times.
Ends in COMPLETE (fire out), NO_FIRE_FOUND, or ERROR (AIM_TIMEOUT / FIRE_NOT_OUT / PC_LINK_LOST).
STOP, the button, or losing the GUI link stops it. Mission runs are not affected (this part is STM32 only).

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
