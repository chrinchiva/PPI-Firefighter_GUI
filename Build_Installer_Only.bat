@echo off
setlocal EnableExtensions
title PPI-FireBot 1.1.0 - Build installer only
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :nopython
if not exist .venv-build\Scripts\python.exe (
  echo Creating the .venv-build folder ...
  %PY% -m venv .venv-build || goto :fail
)
.venv-build\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements-dev.txt || goto :fail
.venv-build\Scripts\python.exe build_windows.py --installer-only %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo FAILED with exit code %RC%.
pause
exit /b %RC%

:fail
echo.
echo Setting up the Python packages failed - check your internet connection and read the lines above.
pause
exit /b 1

:nopython
echo.
echo Python 3.10 or newer was not found.
echo Install it from https://www.python.org/downloads/windows/
echo and tick "Add python.exe to PATH" on the first page, then run this file again.
echo.
pause
exit /b 1
