# FireBotMission firmware (Arduino Uno / Nano and STM32)

One program for the firefighter robot that counts the lines of the Rev B field and does the right thing at every count,
on the BLUE side (Team A) or the RED side (Team B, mirror image). Everything you may want to change is a **setting** or a
row of the **mission table**, editable from the PC app (tab *Mission* and *All Settings*), no re-upload needed.

## Upload
1. Arduino IDE: open `FireBotMission/FireBotMission.ino`, board *Arduino Uno* (or *Nano*) -> Upload.
   STM32: install "STM32duino", board *Generic STM32F4* (or your board) -> Upload.
2. Pins are in `fb_config.h` (same as the wiring diagrams in the app). Change them there only if you rewired.
   Serial link to the PC: Uno = USB (`Serial`); STM32 = `Serial2` (the Wi-Fi/Bluetooth bridge), change `FB_SERIAL` for the USB cable.
3. Start the PC app, connect, press **Read from robot**. Press **Save to robot EEPROM** to keep your changes after power off.

## The competition rule (from the mission text)
| Count | What the robot meets | Action (BLUE) |
|---|---|---|
| 1 | CROSS at J, going out | go straight |
| 2 | STOP BAR at fire 2 | stop, spray only if flame is seen until it is out, U-turn to find the line |
| 3 | CROSS at J, coming back | turn (toward the T line) |
| 4 | CROSS at the T-junction | go straight |
| 5 | STOP BAR at fire 1 | stop, spray, U-turn |
| 6 | CROSS at the T-junction, coming back | turn onto the south line |
| 7 | STOP BAR at the water tank | stop 3 s, then straight on until the line is gone, stop in the Safe Zone |

CROSS = at least `cross_min` sensors black including an outer one. `cross_min = 0` (default) works it out: a plain line lights `ceil(line_w x 1.05 / pitch)` sensors at most, a CROSS needs one more (pitch 20 mm -> 3, pitch 15.24 mm -> 4). STOP BAR = `stop_min` (5) sensors black.

**5 or 8 line sensors** (setting `n_sens`, Settings > Motors & sensors or the Calibration tab): everything works the same way.
The position is always -2..+2 (8 sensors are scaled to it, so `kp`/`kd` stay valid), "outer" = S1 and the last sensor,
"centre" = S3 (5) or S4+S5 (8), and counts written for 5 sensors are scaled for 8: `stop_min` 5 -> 8, 4 -> 6, 3 -> 5
(same for a non-zero `cross_min`). Type the real `pitch` of the 8-sensor bar (typically 10-16 mm).
Pins: STM32 S6..S8 = PB3, PB4, PB6 (5 V tolerant; S1 = far right, S8 = far left). Arduino Uno/Nano: 5 sensors only (no free pins).
On the RED side every LEFT/RIGHT is swapped automatically, so you keep ONE table.

STM32CubeIDE (HAL, Blue Pill): see `STM32CubeIDE/README.md` (drop-in for your `FireBot_Init/Task` project, same core).

## Sensor order, team steps and fire switches (2.1.0)
| Setting | Meaning |
|---|---|
| `order5`, `order8` | Order of the sensor wires as one number, 0 = normal. The app writes it (Mission > 1 SENSORS); do not type it by hand. |
| table column `on` | 0 = nobody, 1 = both teams, 2 = BLUE only, 3 = RED only. A step that is not used is counted and driven over. |
| table column `opt` | sum of 1 = check flame, 2 = spray water, 4 = U-turn after the fire (7 = all, the default) |

STM32: saved settings of older firmware are kept. **Arduino Uno / Nano: the table grew, so after uploading 2.1.0 the robot starts with the default
settings.** Before uploading press *Save profile (PC file)* and *Save file* (mission table), and load them again afterwards.

## Things you will tune on the real robot
- `turn_adv` (ms): drive forward before a turn, about the distance axle -> sensor bar. Wrong value = turn starts early/late.
- `uturn_min`, `turn_min` (ms): minimum pivot time so the robot does not stop on the old line.
- `end_lost` / `end_roll` (ms): how far it runs after the line ends in the Safe Zone.
- `brake_ms`, `brake_pwm`: how hard it stops on a STOP BAR ("stop fast, not late").
- `kp`, `kd`, speeds: use the Smart Tuner.
- Sensor spacing: type your real sensor `pitch` (mm, centre to centre) and the `line_w` of the black tape (38 mm on Rev B) in Settings. Leave `cross_min = 0`. When a plain line can light 3 sensors (pitch below about 20 mm) the curve guard switches itself off. Smaller pitch also needs `turn_adv` of about 180 ms or more.

## Fix things during the match
- Robot was put back by the referee: choose the count in *Start at count* and press **JUMP**, or set `start_step` and press the robot button.
- A line that must be ignored this time: switch its row OFF (it is still counted, the robot drives straight), or press **SKIP**.
- Only one fire is lit: pick the preset *Fire 2 only* / *Fire 1 only*, press **Send table**.

## Checking without a robot
`firmware/sim/build.sh` builds a PC simulator that runs this exact firmware code on a model of the Rev B field
(differential drive, 5 or 8 sensors, LED fires, pump). `./sim` = 95 scenarios (both sides, both fires, speeds, noise, start errors,
edited tables, jumps, and the same set with 8 sensors at 10-18 mm pitch); `./sim --sweep 200 7` = random robots
(`SIMNS=8 ./sim --sweep 200 7` with 8 sensors). 
`build_stm32.sh` builds the same tests with the STM32 C code. `SIMFIELD=4.8x3.6 ./sim` uses another field size, `./sim --migrate` tests old saved settings.
This proves the logic, **not** your motors or sensors.
