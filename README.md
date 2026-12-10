# PPI FireBot Studio

Version: **1.0.0**

Windows desktop app (Python, CustomTkinter) to **connect to the PPI fire-fighting robot, tune the adaptive PID,
test sensors / motors / pump, record graphs and view the wiring diagrams** - in English and Khmer.
It installs from a normal Setup .exe and **updates itself from GitHub Releases**
(repository `chrinchiva/PPI-Firefighter_GUI`).

## For users

1. Download `PPI-FireBot_Setup_<version>.exe` from the repository's **Releases** page and run it
   (no administrator needed; the first page also offers "all users").
2. Plug in the robot (USB cable, or choose `WIFI` for the ESP8266 bridge), pick the COM port, press **CONNECT**.
3. **Updates** tab: *Check now*. The app also checks by itself once a day when it starts.

See `docs/USER_GUIDE.md`.

## For the developer

| Task | Windows | Ubuntu |
|---|---|---|
| Run the app | `run_windows.bat` | `./run_linux.sh` |
| Run the tests | `Run_Tests.bat` | `.venv/bin/python -m pytest` |
| Build the installer | `Build_Windows.bat` | (not possible - Windows only) |
| Only repack the installer | `Build_Installer_Only.bat` | |

Result: `installer_output\PPI-FireBot_Setup_<version>.exe` and its `.sha256` file.
Details: `docs/BUILD_WINDOWS.md`. Publishing a new version: `docs/RELEASING.md`. What was and was not checked: `docs/VALIDATION.md`.

## Robot firmware
`firmware/FireBotMission` is the competition firmware (Uno and STM32) with the line-count mission; see `firmware/README.md`.
`firmware/sim` is its field simulator. The *Mission* tab of the app edits it.

## Folders

| Folder / file | What |
|---|---|
| `core/` | version, paths, settings, language, Khmer drawing, GitHub updater, autostart (no GUI code) |
| `firebot/` | the GUI: tuning tabs from FireBot Studio, plus Wiring, Updates, Preferences |
| `assets/` | logo, icon, wiring diagrams, `lang/km.json` (Khmer text) |
| `installer/` | Inno Setup script and wizard pictures |
| `tools/` | `set_version.py`, `make_assets.py`, `check_tag.py` |
| `tests/` | pytest |
