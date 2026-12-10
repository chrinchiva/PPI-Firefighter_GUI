# What was checked - and what was not (version 1.0.0)

## Checked on Linux (Ubuntu, Python 3.12, fake display)
- Full pytest suite: **the pytest suite (about 100 tests) passes** (core, two-process JSON store, settings, language, Khmer, updater against a
  fake GitHub server, autostart with simulated registry, packaging rules, Inno discovery/download logic with fakes, build step order,
  every page in English and Khmer).
- PyInstaller build of the same spec on Linux: frozen program starts, `--version` prints `PPI FireBot Studio 1.0.0`,
  first run creates `.../PPI/PPI-FireBot` (settings, logo, icon, logs, wiring), screenshots of the frozen app in English and Khmer were looked at.
- Window frame appears in about 0.3 s; the full window with all tabs is ready in about 3 s on a software display.

## Mission firmware (added after the first release)
- Checked: the firmware core is built for the PC and driven by a physics model of the Rev B field; 44 fixed scenarios and random sweeps
  (4 x 1500 runs, sensor pitch 15.2-24 mm, speed, noise, start error, `turn_adv` 180-300) finish with 0 failures, for BLUE and RED.
  A longer run (3000 more) had 1 failure at pitch about 15.5 mm, top speed and `turn_adv` near 300 (missed a bar). Small pitch: use moderate speed. Compiles for Arduino Uno with avr-gcc (87 % flash, 74 % static RAM).
  The app's protocol module talks to that same code in `tests/test_firmware_protocol.py`.
- NOT checked: STM32 build, real motors/sensors/pump, the real field. PID gains, `turn_adv`, `uturn_min`, `end_lost` must be tuned on the robot.
- The firmware has no servo: the flame sensor is one fixed sensor; the SRV/SCAN commands answer "disabled".

## NOT checked (could not be, here)
- The Windows build itself (`Build_Windows.bat`), PyInstaller on Windows, the Inno Setup compile, the Setup .exe, install/upgrade/uninstall.
- Khmer text on Windows (it uses Windows' own Tk text there; the picture-based Khmer used on Linux is not used on Windows).
- A real GitHub release: the update flow was tested only against a fake local server; the release workflow was not run.
- Antivirus / SmartScreen behaviour (the installer is unsigned). Real USB/Wi-Fi robot connection.
- Contents of the GitHub repository (it could not be read); the Wiring page ships two diagrams and links to the `Circuit Diagram` folder.

## Known limits
- Dark theme only. Part of the Khmer text (dynamic messages, some long texts) is still English. Khmer translations need your review.
- The logo is a placeholder until you provide yours.
