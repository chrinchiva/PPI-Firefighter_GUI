"""Starting other programs from a windowed app (no console streams, no flashing console window)."""
import os
import subprocess
import sys

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


def console_python(executable=None):
    """pythonw.exe has no stdin/stdout/stderr, so background Python children use python.exe instead."""
    exe = executable or sys.executable
    if exe.lower().endswith("pythonw.exe"):
        return exe[:-len("pythonw.exe")] + "python.exe"       # keeps the folder and its slash style
    return exe


def hidden_flags(detached=False):
    if sys.platform != "win32":
        return 0
    flags = CREATE_NO_WINDOW
    if detached:
        flags |= DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    return flags


def start_background(cmd, detached=True, popen=subprocess.Popen, **kw):
    """Start `cmd` without a window and without inheriting our streams."""
    kw.setdefault("stdin", subprocess.DEVNULL)
    kw.setdefault("stdout", subprocess.DEVNULL)
    kw.setdefault("stderr", subprocess.DEVNULL)
    if sys.platform == "win32":
        kw["creationflags"] = hidden_flags(detached)
    else:
        kw["start_new_session"] = detached
    return popen(cmd, **kw)


def restart_command(argv0=None):
    """Command that starts this app again (installed .exe, or python main.py in dev mode)."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    main = os.path.abspath(argv0 or sys.argv[0])
    return [console_python(), main]
