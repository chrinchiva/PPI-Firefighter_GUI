# PPI FireBot Studio - user guide (version 1.2.0)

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
and the line width, then press **Save to robot EEPROM**. The Dashboard then shows S1..S5 or S1..S8.
Everything else works the same way: the position is always -2..+2, so the PID gains, the Smart Tuner, the mission
table and the STOP-bar / CROSS rules need no change (counts set for 5 sensors are scaled for 8 by the robot).
8 sensors need the STM32 board: OUT6..OUT8 go to PB3, PB4, PB6. The Arduino Uno/Nano supports 5 sensors only.

## Mission tab (competition run, BLUE / RED)
1. Upload `firmware/FireBotMission` to the robot (see `firmware/README.md`), connect, press *Read from robot*.
2. **SIDE**: BLUE (Team A, table as written) or RED (Team B, left/right swapped automatically). Optional switch on the robot: setting `side_sw`.
3. The table has one row per line the robot meets (count 1, 2, 3 ...): LINE kind (CROSS = 3 sensors, BAR = all 5), ACTION
   (GO, TURN, FIRE, WAIT, END, STOP), direction, ADV ms (0 = use `turn_adv`), WAIT ms (0 = use `refill_ms`). The grey text below
   the table says in words what the robot will do (and mirrors it for RED).
4. Switch a row **OFF** to skip it: the robot still counts that line but drives straight over it.
5. *Send table* uploads it, *Save to robot EEPROM* keeps it. Presets: both fires, fire 2 only, fire 1 only. *Save file / Load file* keep tables on the PC.
6. **JUMP** after a manual reset: choose *Start at count* (and tick *robot already on fire line* when the fire is already out), press JUMP.
   **SKIP** while running: gives up the step the robot is waiting for.
7. Status line: side, count, which step is next, phase, lines ignored.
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
