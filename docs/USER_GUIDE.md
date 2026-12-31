# PPI FireBot Studio - user guide (version 1.3.0)

## Install
1. On the GitHub page of the project open **Releases** and download `PPI-FireBot_Setup_<version>.exe`.
2. Double-click it. The first page asks "for me only" (no administrator needed) or "for all users".
3. Tick *Create a desktop icon* and/or *Start with Windows* if you want them, then **Install**.

Windows may show a blue "Windows protected your PC" (SmartScreen) page because the installer is not code-signed:
choose **More info -> Run anyway**. Only do this for a file you downloaded from your own release page.

## Connect the robot
USB cable: pick the COM port, press **CONNECT**. ESP8266 bridge: pick `WIFI`. The app remembers the last port.
The tabs (Dashboard, Graphs, PID & Adaptive, Smart Tuner, Calibration, Testing, All Settings, Debug & Log) work as in FireBot Studio.

## 5 or 8 line sensors

Calibration tab, card 1: choose **5 or 8** sensors (`n_sens`), type the real sensor **pitch** (mm, centre to centre)
and the line width, then press **Save to robot EEPROM**. The Dashboard then shows them as on the robot,
left to right S5..S1 or S8..S1 (S1 is always the far RIGHT sensor).
Everything else works the same way: the position is always -2..+2, so the PID gains, the Smart Tuner, the mission
table and the STOP-bar / CROSS rules need no change (counts set for 5 sensors are scaled for 8 by the robot).
8 sensors need the STM32 board: S1..S5 stay on the same pins, S6, S7, S8 go to PB3, PB4, PB6 (S8 = far left). The Arduino Uno/Nano supports 5 sensors only.

## Setup Guide tab (start here)
13 steps from "put the program in the robot" to "start the mission", in English or Khmer (buttons at the top right).
Each step says what to do and how it works; **Open this page** brings you to the right place. The app ticks the steps it can check
by itself, you tick the others. The same text is in [SETUP_GUIDE.md](SETUP_GUIDE.md).

## Mission tab (competition run, BLUE / RED)
Needs robot firmware 2.1.0 or newer for the sensor order, team-only steps and fire switches.
Choose the side at the top: BLUE (Team A, plan as written) or RED (Team B, every left/right swapped automatically). Then go through the buttons 1 to 4.

**1 SENSORS** - 5 or 8 sensors, and which wire belongs to which place. S1 is the far RIGHT sensor. A circle turns green when that sensor sees black.
If the wires are in another order, press **Find the order for me** and slide a black card from right to left, or choose the input under each circle.
Changing one swaps it with the other place, so no input can be used twice. The 5 and the 8 sensor bar keep their own order (settings `order5`, `order8`).

**2 STEPS** - one card per line the robot meets (count 1, 2, 3 ...):
- what the sensors see (CROSS line or STOP BAR) and what the robot does (drive straight, turn, put out the fire, stop and wait, stop then Safe Zone, stop here);
- **BLUE team / RED team**: who uses this step. Without a tick the robot still counts the line but drives straight over it;
- at a fire: **check flame** (off = always spray for the fixed time), **spray water** (off = only stop and look), **U-turn after**.

The line at the top says if the plan reaches the Safe Zone, or at which count it goes wrong. During a run the yellow card is what the robot waits for.

**3 FIELD** - the field picture. Pick a board layout or type your own **Width** (both lanes together) and **Length** in metres and press *Redraw*;
the size is remembered on this PC. The edge numbers are centimetres for marking the boards, thin brown lines are board joints, the circles are the
line counts of your plan. *Save picture* writes a PNG to print. The tape (38 mm), stop bars (250 mm) and Safe Zone (600 mm) keep their real size.
The picture does not change robot settings: after changing the real field, test the robot again.

**4 CHECK** - green = good, yellow = look at it, red = fix it first. It checks the link, every sensor (it must have seen black and white), sensor
spacing, flame sensor, the route of both teams, the start position, and that the robot has the same plan and it is saved. *Open* goes to the place to fix it.

**Expert table** - the same plan as a table with every number (ADV ms: 0 = `turn_adv`, WAIT ms: 0 = `refill_ms`).

At the bottom: *Send table* puts the plan in the robot, *Save to robot EEPROM* (left side) keeps it after power off. Presets: both fires, fire 2 only,
fire 1 only. *Save file / Load file* keep plans on the PC.
**JUMP** after a manual reset: choose *Start at count* (tick *robot already on fire line* when the fire is already out), press JUMP.
**SKIP** while running: gives up the step the robot is waiting for.

All other numbers (cross debounce, brake, turn times, water stop, end of run) are in *All Settings* -> *Cross line* and *Mission*.

## Wiring
Shows the wiring pictures (Arduino and STM32). Zoom with + / -, **Save a copy**, **Open on GitHub** (your repository's
`Circuit Diagram` folder), or **Open my diagrams folder**: pictures (png/jpg) you put there appear in the list.

## Updates
- **Check now** asks GitHub for the newest release of the repository shown in Preferences.
- If a newer version exists: **Download and install**. The app downloads the Setup file, checks its SHA256 checksum,
  starts the installer silently, closes, and the new version opens again.
- A release without a checksum is never installed from the app; use **Open release page** instead.
- **Skip this version** hides it until a still newer one appears.
- The app checks by itself at start-up at most once a day (can be switched off in Preferences).

## Preferences
Language (English / Khmer - the app restarts to apply), automatic update check, start with the computer,
update repository (`owner/name`), folders, About.

## Where things are stored
| What | Folder |
|---|---|
| Settings, log, downloaded updates, your diagrams | `%LOCALAPPDATA%\PPI\PPI-FireBot` |
| Saved profiles and exports | `Documents\PPI-FireBot` |

Uninstalling asks whether to delete the settings folder (default: keep).

## Khmer text
Translations are in `assets\lang\km.json`. To fix a word without rebuilding, copy the line into
`%LOCALAPPDATA%\PPI\PPI-FireBot\lang\km.json` (same format) and restart the app; your file wins.

## Your own logo
Replace `assets\defaults\logo.png` (square PNG, 512x512 or more), run `python tools/make_assets.py`, rebuild.
