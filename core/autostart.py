"""'Start when the computer starts': HKCU Run key on Windows, ~/.config/autostart on Linux."""
import os
import sys
from pathlib import Path

from . import version as V

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = V.SHORT_NAME

_winreg = None                   # tests replace this with a fake registry


def _registry():
    if _winreg is not None:
        return _winreg
    import winreg
    return winreg


def command_line():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'


def desktop_path():
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "autostart" / "ppi-firebot.desktop"


def is_enabled():
    if sys.platform == "win32" or _winreg is not None:
        reg = _registry()
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as key:
                reg.QueryValueEx(key, VALUE_NAME)
            return True
        except OSError:
            return False
    return desktop_path().exists()


def set_enabled(enabled):
    if sys.platform == "win32" or _winreg is not None:
        reg = _registry()
        with reg.CreateKey(reg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, command_line())
            else:
                try:
                    reg.DeleteValue(key, VALUE_NAME)
                except OSError:
                    pass
        return
    path = desktop_path()
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "[Desktop Entry]\nType=Application\nName=%s\nExec=%s\nTerminal=false\n"
            "X-GNOME-Autostart-enabled=true\n" % (V.APP_NAME, command_line()), encoding="utf-8")
    elif path.exists():
        path.unlink()
