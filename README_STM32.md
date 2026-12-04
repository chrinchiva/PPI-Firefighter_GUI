# FireBot on STM32F103 (Blue Pill), STM32CubeIDE

## Files
| File | What to do |
|---|---|
| `stm32/Core/Src/main.c` | Your CubeMX main.c. Changes are only inside `USER CODE` blocks. |
| `stm32/Core/Src/firebot.c` | State machine, adaptive PID, line, cross, fire (copy into your project) |
| `stm32/Core/Src/firebot_comms.c` | USART2 protocol for the GUI (copy) |
| `stm32/Core/Src/firebot_store.c` | Settings saved in flash (copy) |
| `stm32/Core/Inc/firebot*.h` | Pins, options, defaults (copy all 3) |

CubeMX never overwrites the `firebot*` files, so you can keep using the .ioc and Generate Code.

One structure fix in main.c: `/* USER CODE END 3 */` is now **after** the closing brace of `while(1)`, the normal CubeMX layout. In your old file it was before it, which can break the code on regeneration.

## Setup (once)
1. Back up your project.
2. Copy the files above into your project's `Core/Src` and `Core/Inc`, then refresh the project (F5).
3. Open the `.ioc`:
   - USART2: Asynchronous, 115200, 8N1 (you already have it).
   - **USART2 > NVIC Settings: tick "USART2 global interrupt".** Without it the GUI cannot connect and the PC13 LED blinks very fast.
   - SYS > Debug: **Serial Wire** (needed so PA15 is free for IN4).
   - Keep your User Labels: S1..S5, FLAME_SENSOR, PUMP_MOTOR, IN1..IN4, Led_red, Led_blue.
   - Check the labels match this: S1=PB7, S2=PB14, S3=PB10, S4=PB11, S5=PB12, FLAME_SENSOR=PB13, PUMP_MOTOR=PB15, IN1..IN4=PA10, PA11, PA12, PA15. The upload had no .ioc or main.h, so this mapping is worked out from main.c.
4. Generate Code.
5. In `STM32F103C8TX_FLASH.ld` change the FLASH line to `LENGTH = 62K` (the last 2 KB hold the settings). Check it again if the script is ever regenerated.
6. Build and flash with ST-Link.

## Wiring
| Signal | Pin |
|---|---|
| USART2 TX -> USB-TTL / HC-05 RX | PA2 |
| USART2 RX <- USB-TTL / HC-05 TX | PA3 |
| Common ground | GND |
| Line sensors, physical LEFT to RIGHT | PB12, PB11, PB10, PB14, PB7 |
| Flame sensor (digital) / Pump | PB13 / PB15 |
| IN1, IN2 (left) / IN3, IN4 (right) | PA10, PA11 / PA12, PA15 |
| ENA, ENB / Servo | TIM2 CH1, CH2 / TIM3 CH1 (as in your .ioc) |
| Start/stop button | PA8 to GND |

Use **3.3 V logic** on PA2/PA3 (these pins are not 5 V tolerant). PA11/PA12 are also the USB data pins, so do not use the Blue Pill's USB port for data.

## GUI
Same program as for Arduino: `gui/main.py`. Select the COM port of the USB-TTL adapter (or HC-05) and press CONNECT. STM32-only settings are in **All Settings > STM32 options**.
"Save to robot EEPROM" writes to STM32 flash (the F103 has no real EEPROM). Saving is allowed only while the robot is stopped. Flashing with "full chip erase" also erases the saved settings.

## Behaviour changed from your old program
By default it now behaves like the Arduino version. To get an old behaviour back, change the setting and save.

| Old behaviour | Default now | To restore |
|---|---|---|
| Scan at every cross, then continue | Stop and scan at cross 3 | `target=1`, `resume=1` |
| Spray until the fire is out | Timed spray, check, max 3 tries | `spray_mode=1` (hard limit `spray_lim` = 8 s) |
| Only the servo points at the fire | Robot turns to face the fire | `noz_servo=1` (nozzle must move with the servo) |
| 90 degree corner assist | Off | `corner_en=1` |
| Inner wheel may reverse in PID | Off | `rev_lim=38` |

`noz_servo`: if your nozzle is fixed to the body and only the sensor is on the servo, leave it 0.

Speeds are now 0..255 (old 820 of 999 is about 209). The default is 150 for safe first tests; raise `spd_base`, `spd_max`, `cross_spd` gradually. PID numbers use new units, so do not type the old 14 / 45.

Analog flame sensor (optional): enable ADC1 in CubeMX, set `FB_USE_ADC1 1` in `firebot_config.h`, then `flame_adc=1`.

## First test (wheels off the ground, pump into a container)
1. Connect the GUI. Move a line under each sensor, left to right: the dots must follow. Wrong order: `sens_rev`. Inverted: `line_level`.
2. Testing tab: both wheels forward on "Forward". Otherwise `inv_l` / `inv_r`.
3. Show a flame: the FLAME lamp must light. Inverted: `flame_on`.
4. Check the servo angles (45, 90, 135) and pulse the pump.
5. TUNE RUN on the track, tune, then START MISSION. Save.

## What was tested
Compiled for STM32F103 with ST's HAL, and run in a PC simulation (virtual robot, line, fire, UART, flash) with the GUI connected. **Not tested on real hardware**, and the build used a reconstructed main.h, so follow the first test above.
