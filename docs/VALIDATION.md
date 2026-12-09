# What was checked - and what was not (version 1.0.0)

## Checked on Linux (Ubuntu, Python 3.12, fake display)
- Full pytest suite: **92 tests, passed 3 runs in a row** (core, two-process JSON store, settings, language, Khmer, updater against a
  fake GitHub server, autostart with simulated registry, packaging rules, Inno discovery/download logic with fakes, build step order,
  every page in English and Khmer).
- PyInstaller build of the same spec on Linux: frozen program starts, `--version` prints `PPI FireBot Studio 1.0.0`,
  first run creates `.../PPI/PPI-FireBot` (settings, logo, icon, logs, wiring), screenshots of the frozen app in English and Khmer were looked at.
- Window frame appears in about 0.3 s; the full window with all tabs is ready in about 3 s on a software display.

## NOT checked (could not be, here)
- The Windows build itself (`Build_Windows.bat`), PyInstaller on Windows, the Inno Setup compile, the Setup .exe, install/upgrade/uninstall.
- Khmer text on Windows (it uses Windows' own Tk text there; the picture-based Khmer used on Linux is not used on Windows).
- A real GitHub release: the update flow was tested only against a fake local server; the release workflow was not run.
- Antivirus / SmartScreen behaviour (the installer is unsigned). Real USB/Wi-Fi robot connection.
- Contents of the GitHub repository (it could not be read); the Wiring page ships two diagrams and links to the `Circuit Diagram` folder.

## Known limits
- Dark theme only. Part of the Khmer text (dynamic messages, some long texts) is still English. Khmer translations need your review.
- The logo is a placeholder until you provide yours.
