# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec: one-folder build (fast start), windowed, icon, Windows version info.
# Run it with:  python build_windows.py     (or:  pyinstaller PPI-FireBot.spec)
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH)
sys.path.insert(0, str(ROOT))
from core import version as V   # noqa: E402

IS_WIN = sys.platform == "win32"
ICON = ROOT / "assets" / "defaults" / "icon.ico"
VERSION_FILE = ROOT / "build" / "version_info.txt"

datas = collect_data_files("customtkinter")                   # themes + fonts that customtkinter needs
datas += [(str(ROOT / "assets"), "assets")]                   # logo, icon, wiring pictures, Khmer text

hiddenimports = [
    "serial.tools.list_ports_windows", "serial.tools.list_ports_posix",
    "serial.tools.list_ports_linux", "serial.tools.list_ports_osx",
    "PIL._tkinter_finder",
    # pyserial loads socket:// (the Wi-Fi bridge) by name at run time, so PyInstaller cannot see it
    "serial.urlhandler.protocol_socket", "serial.urlhandler.protocol_loop",
    "serial.urlhandler.protocol_rfc2217", "serial.urlhandler.protocol_alt",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["matplotlib", "numpy", "scipy", "pandas", "pytest", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=V.EXE_NAME,
    console=False,                                            # windowed: no black console window
    icon=str(ICON) if IS_WIN and ICON.exists() else None,
    version=str(VERSION_FILE) if IS_WIN and VERSION_FILE.exists() else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=V.EXE_NAME, upx=False)
