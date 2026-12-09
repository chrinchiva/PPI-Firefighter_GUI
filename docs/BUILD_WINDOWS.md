# Build the Windows installer

## Once
Install **Python 3.10 or newer** from python.org (tick *Add python.exe to PATH*). Nothing else: the build scripts
make their own virtual environment (`.venv-build`) and the build tries to install **Inno Setup** by itself.

## Build
Double-click **`Build_Windows.bat`**. It runs, in order: tests, assets (logo -> icon and wizard pictures),
PyInstaller (folder `dist\PPI-FireBot`), Inno Setup. Result:

    installer_output\PPI-FireBot_Setup_<version>.exe
    installer_output\PPI-FireBot_Setup_<version>.exe.sha256

Options (add them after the .bat name in a terminal): `--skip-tests`, `--installer-only` (same as `Build_Installer_Only.bat`).

## Inno Setup
Searched in this order: Inno Setup 7 then 6, in `Program Files`, `Program Files (x86)`, `%LOCALAPPDATA%\Programs`, then PATH.
If missing, the build downloads the official x64 installer linked from https://jrsoftware.org/isdl.php, checks that the link works,
and runs it **only if** its Authenticode signature is Valid and the publisher is the Inno Setup author. If that fails it tries
`winget install JRSoftware.InnoSetup`. If that also fails it tells you to install it by hand.

## If it fails
Send me the whole text of the black window (or `build\build.log` if present). Do not retry blindly.

## Linux (development only)
`./run_linux.sh` runs the app. The Setup .exe can only be built on Windows (or by the GitHub workflow).
