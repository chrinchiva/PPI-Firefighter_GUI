"""Where files live.

Dev mode      : data/ inside the project folder.
Installed mode: %LOCALAPPDATA%\\PPI\\PPI-FireBot  (Linux: ~/.local/share/PPI/PPI-FireBot),
                exports in Documents\\PPI-FireBot.
Overrides     : PPIFB_DATA_DIR and PPIFB_EXPORT_DIR (the tests use these).
"""
import os
import shutil
import sys
from pathlib import Path

from . import version as V

DEFAULT_FILES = ("logo.png", "icon.ico")      # copied to the data folder on first run


def env(name):
    return os.environ.get(V.ENV_PREFIX + name, "")


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def is_installed():
    return is_frozen() or env("INSTALLED") == "1"


def resource_dir():
    """Folder that holds the bundled assets (PyInstaller: the _internal folder)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent.parent


def local_appdata():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def data_dir():
    if env("DATA_DIR"):
        path = Path(env("DATA_DIR"))
    elif is_installed():
        path = local_appdata() / V.COMPANY / V.SHORT_NAME
    else:
        path = resource_dir() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def export_dir():
    if env("EXPORT_DIR"):
        path = Path(env("EXPORT_DIR"))
    elif is_installed():
        path = Path.home() / "Documents" / V.SHORT_NAME
    else:
        path = data_dir() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_file():
    return data_dir() / "settings.json"


def log_dir():
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def update_dir():
    path = data_dir() / "updates"
    path.mkdir(parents=True, exist_ok=True)
    return path


def asset(*parts):
    """A bundled read-only file."""
    return resource_dir().joinpath("assets", *parts)


def user_asset(name):
    """Logo / icon: the copy in the data folder wins, so the user can replace it."""
    mine = data_dir() / "assets" / name
    return mine if mine.exists() else asset("defaults", name)


def first_run_setup():
    """Copy the bundled default images to the data folder (never overwrites). Returns the copied names."""
    target = data_dir() / "assets"
    target.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in DEFAULT_FILES:
        src, dst = asset("defaults", name), target / name
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
            copied.append(name)
    (data_dir() / "wiring").mkdir(exist_ok=True)       # the user may drop own diagrams here
    return copied
