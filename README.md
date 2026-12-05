# PPI FireBot — line-following fire-fighting robot (Arduino Uno + Python GUI)

```
arduino/Test1_LineSensors ... Test5_Pump   five stand-alone hardware tests
arduino/FireBot_Full                       robot firmware (open FireBot_Full.ino; keep Config.h and Comms.h beside it)
gui/                                       FireBot Studio (CustomTkinter)
```

## Quick start
1. Arduino IDE: board **Arduino Uno**, library **Servo** (built in). Run Test1–Test5 first, then upload `FireBot_Full`.
2. PC (Python 3.9+): in `gui/` double-click `run_windows.bat`, or `pip install -r requirements.txt` then `python main.py`.
3. **Close the Arduino Serial Monitor** (only one program can use the port). Select the COM port → **CONNECT**.
4. After changing settings press **Save to robot EEPROM**. The robot then runs alone from the START button.

Opening the USB port resets the Uno. Connect before a run, not during one. Unsaved settings are lost on reset.

---

## 1. Wiring

| Device | Device pin | Arduino Uno | Notes |
|---|---|---|---|
| Line sensor S1 (far left) | OUT | A5 | VCC 5 V, GND |
| S2 | OUT | A4 | |
| S3 (centre) | OUT | A3 | |
| S4 | OUT | A2 | |
| S5 (far right) | OUT | A1 | |
| Flame sensor (on the servo) | AO | A0 | VCC 5 V, GND |
| L298N | ENA | D3 (PWM) | **remove the ENA jumper** |
| L298N | IN1 / IN2 | D2 / D4 | left motor on OUT1/OUT2 |
| L298N | ENB | D5 (PWM) | **remove the ENB jumper** |
| L298N | IN3 / IN4 | D10 / D12 | right motor on OUT3/OUT4 |
| Start button | one leg / other leg | D7 / GND | INPUT_PULLUP |
| Pump MOSFET | Gate (through 150–220 Ω) | D8 | 10 kΩ from gate to GND |
| Servo | signal | D9 | power from a separate 5 V supply |

Pin check: A0–A5, D2–D5, D7–D10 and D12 are each used once. D0/D1 are for USB; D6, D11 and D13 are free.
`Servo.h` takes Timer1, which disables PWM on D9 and D10. Motor PWM is on D3 (Timer2) and D5 (Timer0), and D10 is only a digital direction pin.

### Power and pump circuit
```
Battery + ──┬── L298N "12V"
            ├── Arduino VIN (7–12 V)
            └── 5 V buck (3 A or more) ── servo V+  (add 470–1000 µF)

Pump supply + (matches the pump voltage) ──┬── PUMP + ──┐
                                           │            │ pump
                                           └─|<|────────┤  diode: stripe (cathode) to +
                                                        PUMP − ── MOSFET DRAIN
D8 ──[150–220 Ω]──┬── GATE          MOSFET SOURCE ── GND
                  └──[10 kΩ]── GND
ALL grounds joined: battery, buck, pump supply, L298N, Arduino, sensors.
```
- Use a **logic-level** N-MOSFET (for example IRLZ44N). An IRF540N does not switch fully from 5 V.
- Flyback diode: 1N5819 for a pump up to about 1 A; use a diode rated above the pump current.
- The pull-down keeps the pump off while the Uno resets or uploads.
- Never power the pump or servo from the Arduino 5 V pin. Keep water away from the electronics.
- The L298N drops about 2 V, so allow for that when choosing the battery.

### Wireless tuning (recommended)
A USB cable gets in the way while the robot drives. An HC-05 Bluetooth module works with the same GUI: HC-05 TXD → D0, D1 → HC-05 RXD through a divider (1 kΩ series, 2 kΩ to GND), baud set with `AT+UART=115200,0,0`. Unplug it while uploading. Select the Bluetooth COM port in the GUI. Check your competition rules on wireless modules; remove it for matches if needed.

---

## 2. The five hardware tests (Serial Monitor 115200)

| Test | Extra wiring | Steps | Expected result |
|---|---|---|---|
| 1 Line sensors | S1–S5 → A5–A1 | Hold over floor, then slide the line from S1 to S5 | RAW shows H/L; SEE becomes 1 under the line; position goes −2 → +2. If the floor reads 1, change `LINE_DETECT_LEVEL` |
| 2 Motors | L298N, button | **Wheels off the ground.** Press button or send `g` | Left only, right only, forward, backward, spin right, spin left, curves, PWM 60→255. Wrong wheel direction → set `INVERT_LEFT/RIGHT`. Note the lowest PWM that starts both wheels |
| 3 Servo | servo D9 + 5 V buck | Upload and watch | 45°, 90°, 135°, sweep 20–160°; angle printed. Note if 135° looks left (`left_hi = 1`) |
| 4 Flame | AO → A0 | `n` with no fire, `f` with fire at working distance, `c` | Prints `fire_low` and `fire_th`; warns if readings overlap |
| 5 Pump | MOSFET circuit, nozzle in a container | Press button or `g` | Off at start; 500 ms on / 3 s off, 5 cycles; press again to stop |

Flame threshold rule: take the weakest reading **with** fire and the strongest reading **without** fire, and set the threshold half-way. Repeat under competition lighting.

---

## 3. Formulas

### Line position and sign convention
Weights S1…S5 = −2, −1, 0, +1, +2.  `position = Σ(weight·seen) / Σ(seen)`,  `error = position − 0`.

| Sensors seen | Error | Meaning | Action |
|---|---|---|---|
| S3 | 0 | centred | straight |
| S3+S4 | +0.5 | line slightly right | turn right |
| S5 | +2 | line far right | turn right hard |
| S1+S2 | −1.5 | line left | turn left |

**Positive error = line on the RIGHT → left wheel faster:** `left = base + correction`, `right = base − correction`, both limited to 0–255.
If the robot turns away from the line, check motor sides, inversion and sensor order. Do not use negative gains.

### PID (every 5 ms, dt measured with micros(), in seconds)
```
P = Kp · e
integral += e · dt              limited to ±i_lim, cleared when e changes sign,
I = Ki · integral               bled off at the centre, frozen when output saturates
raw = (e − e_prev) / dt
alpha = dt / (d_tau + dt)
dFilt += alpha · (raw − dFilt)  low-pass filter
D = Kd · dFilt
correction = P + I + D
```

### Adaptive rules
| Condition | Gains (target) | Speed |
|---|---|---|
| Zig-zag: ≥ `osc_count` sign changes within `osc_win` | Kp×`kp_calm`, Kd×`kd_calm`, Ki→0 | reduced, ×0.85 |
| Large error ≥ `e_large` | Kp×`kp_boost`, Kd×`kd_boost`, Ki×0.5 | `spd_base − slow_gain·|e|` |
| Calm: error ≤ `e_small` for `stable_ms` | Kp×0.9 | `spd_max − slow_gain·|e|` |
| Otherwise | base values | `spd_base − slow_gain·|e|` |

Gains move at most `k?_rate · dt` per cycle and stay within min/max. Speed drops at once and rises at `accel`. With **adapt = 0** the gains are exactly Kp/Ki/Kd base and `spd_max` is not used.

**Limits:** five digital sensors give only a few position steps (−2, −1.5, … +2). Adaptive PID and the Smart Tuner help, but neither can guarantee full auto-tuning without testing on the real robot.

### Cross line, lost line, fire
- Cross = at least `cross_min` sensors for `cross_on` cycles. PID is bypassed (drive straight). Counted once, until released for `cross_off` cycles plus `cross_lock`. A wide corner or T-junction can also look like a cross.
- Robot stops at cross number `target`.
- No sensor for `lost_cyc` cycles: PID reset, search last-seen side for `rec_sweep`, then the other side. `rec_to` expired → ERROR, motors and pump off.
- The servo turns **only the flame sensor**. The nozzle is fixed, so the robot rotates toward the fire, re-checks at centre/left/right with time-spaced samples (`aim_to` limit), then sprays.
- After spraying: wait `vfy_ms`, check two rounds. Fire gone → COMPLETE. Still there → re-aim and spray, up to `max_spray`, then ERROR.

```
WAIT_START → FOLLOW_LINE ⇄ RECOVER_LINE → ERROR
FOLLOW_LINE → (target cross) SCAN_FIRE → AIM → SPRAY → VERIFY_FIRE → COMPLETE
                              └ NO_FIRE_FOUND      ↑______| (fire remains)
```
Button during a run = stop. Button after COMPLETE / ERROR = back to WAIT_START; press again to start.
TEST is an extra state for the GUI. The pump is on only in SPRAY, with one deliberate exception: a GUI pump test in TEST (max 500 ms, 3 s cool-down). Set `ENABLE_PUMP_TEST 0` in Config.h to remove it.

---

## 4. Settings to calibrate on the real robot

| Setting | Default | How to find it |
|---|---|---|
| line_level | 1 | Calibration tab → floor check |
| inv_l, inv_r | 0 | Testing tab: "Forward" must drive both wheels forward |
| trim_l, trim_r | 100 % | Adjust until it drives straight |
| spd_base / spd_min / spd_max | 120 / 75 / 155 | spd_min above motor start PWM; raise others slowly |
| kp / ki / kd | 38 / 4 / 5 | Section 6 |
| cross_min / cross_on / cross_spd | 4 / 3 / 100 | Check the count on every cross line |
| target | 3 | Cross line where the fire is searched |
| cross_adv | 0 ms | If it must stop further past the line |
| rec_spd / rec_sweep / rec_to | 100 / 550 / 2000 | Sweep should be about 90° each side |
| fire_low / fire_th | 1 / 400 | Calibration tab, from measured readings |
| left_hi / noz_ang | 1 / 90 | Servo angle that points exactly along the nozzle |
| aim_spd / aim_pulse / aim_msdeg | 110 / 70 / 4 | Smaller if it overshoots; larger if too slow |
| aim_margin / probe | 30 / 20 | If all three directions saturate, shield the sensor with a short tube |
| pump_ms / vfy_ms / max_spray | 1500 / 1200 / 3 | From real extinguishing tests |

---

## 5. Test order
1. **Wheels off the ground.** Run Test1–5. Upload FireBot_Full and connect.
2. Testing tab → Enter TEST mode: motors (hold buttons), servo 45/90/135, pump pulse.
3. Calibration tab: floor check, flame NO FIRE / WITH FIRE → Apply, servo sweep. **Save to EEPROM.**
4. Still lifted: START, move a line under the sensors. Line to the right → left wheel faster.
5. On the floor, no fire: TUNE RUN at low speed (spd_base 90, spd_max 100). STOP = red button, Esc, or the robot button.
6. Cross lines: set `target`, START, confirm the count rises exactly once per line.
7. Flame only: remove water or disconnect pump power, use FIRE SCAN TEST, check scan and aim direction.
8. Reconnect the pump, test with a candle, extinguisher ready and an adult supervisor present.
9. Full mission, then save the settings and a PC profile.

## 6. Tuning
**Manual:** adapt off, ki 0, kd 0. Raise kp until it follows but starts to zig-zag, then take about 70 %. Raise kd until zig-zag settles. Add a little ki only for a steady one-sided offset. Then raise speed, then switch adapt on and compare (PID tab → Record FIXED / Record ADAPTIVE on the same track section).

**Smart Tuner:** needs a closed loop or very long line, and a battery that is well charged. It runs fixed PID, tries one change at a time, keeps it only if the cost improves by more than 3 %, returns to the best gains if the line is lost, and sets new min/max limits at the end. Track section and battery affect the score, so repeat it and verify with real runs.

## 7. GUI tabs
| Tab | Use |
|---|---|
| Dashboard | state, sensors, position, flame direction, motors, PID values, events |
| Graphs | error, P/I/D, adaptive gains, PWM, flame; pause and time window |
| PID & Adaptive | live sliders, fixed/adaptive switch, comparison |
| Smart Tuner | automatic gain trials, cost chart, advice |
| Calibration | line level, flame threshold, sweep plot, scan/aim settings |
| Testing | motors, servo, pump |
| All Settings | all 69 parameters |
| Debug & Log | raw messages, manual commands, CSV recording, control-loop time |

## 8. Communication and troubleshooting
115200 baud. Frames are `$payload*checksum`. Commands carry an ID, are repeated until acknowledged, and a repeated ID is not executed twice. The firmware never waits on serial output. A run started from the GUI stops if the PC is silent for 1.5 s; a run started with the robot button needs no PC. Test motors stop after 600 ms without refresh.

Serial Monitor (set "Newline") shows readable status before the GUI connects. Typed commands: `HELP START STOP TUNE SCAN GET SET kp 40 SAVE LOAD DEF TEST 1`.

| Problem | Check |
|---|---|
| Cannot open port | Close Serial Monitor; press ⟳; check the CH340 driver |
| "No reply" | FireBot_Full uploaded? correct port? |
| Uno resets when motors or servo move | Separate 5 V for servo, common GND, charged battery, capacitors |
| ERROR LINE_LOST | Slower speed, larger rec_sweep / rec_to, sensor height |
| ERROR CROSS_STUCK | line_level wrong, or the black area is too long |
| ERROR AIM_TIMEOUT | left_hi wrong, aim_spd too low or high, threshold |
| NO_FIRE_FOUND | fire_th / fire_low, sensor height, sunlight |
| ERROR PC_LINK_LOST | Cable or Bluetooth dropped during a GUI-started run |

## STM32F103 (Blue Pill) version
See [README_STM32.md](README_STM32.md). The same GUI works with both boards.

## Wi-Fi (ESP8266)
See [README_WiFi.md](README_WiFi.md).
