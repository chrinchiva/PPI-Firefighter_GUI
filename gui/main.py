"""PPI FireBot Studio.   python main.py"""
import sys

try:
    import customtkinter  # noqa: F401
    import serial  # noqa: F401
except ImportError as exc:
    sys.exit(f"Missing package: {exc.name}\nInstall with:  pip install -r requirements.txt")

from firebot.app import App

if __name__ == "__main__":
    App().mainloop()
