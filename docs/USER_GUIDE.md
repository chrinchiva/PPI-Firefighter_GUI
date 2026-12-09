# PPI FireBot Studio - user guide (version 1.0.0)

## Install
1. On the GitHub page of the project open **Releases** and download `PPI-FireBot_Setup_<version>.exe`.
2. Double-click it. The first page asks "for me only" (no administrator needed) or "for all users".
3. Tick *Create a desktop icon* and/or *Start with Windows* if you want them, then **Install**.

Windows may show a blue "Windows protected your PC" (SmartScreen) page because the installer is not code-signed:
choose **More info -> Run anyway**. Only do this for a file you downloaded from your own release page.

## Connect the robot
USB cable: pick the COM port, press **CONNECT**. ESP8266 bridge: pick `WIFI`. The app remembers the last port.
The tabs (Dashboard, Graphs, PID & Adaptive, Smart Tuner, Calibration, Testing, All Settings, Debug & Log) work as in FireBot Studio.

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
