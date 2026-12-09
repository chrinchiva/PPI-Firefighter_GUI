#!/usr/bin/env bash
# PPI FireBot Studio 1.1.0 - run on Ubuntu / Debian.   Usage: ./run_linux.sh [--version]
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import tkinter" 2>/dev/null; then
  echo "Tk is missing. Install it with:  sudo apt install python3-tk python3-venv fonts-khmeros fonts-noto-core"
  exit 1
fi
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv || { echo "Cannot make a virtual environment (sudo apt install python3-venv)"; exit 1; }
fi
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt || exit 1
exec .venv/bin/python main.py "$@"
