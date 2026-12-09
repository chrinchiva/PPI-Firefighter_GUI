"""Change the version everywhere at once:   python tools/set_version.py 1.1.0

Edits core/version.py, build_windows.py, installer/PPI-FireBot.iss, the .bat titles, run_linux.sh and README.md.
tests/test_packaging.py fails if any of them ever differ.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = [
    ("core/version.py", r'(?m)^(VERSION = ")[^"]+(")'),
    ("build_windows.py", r'(?m)^(APP_VERSION = ")[^"]+(")'),
    ("installer/PPI-FireBot.iss", r'(?m)^(#define MyAppVersion ")[^"]+(")'),
    ("Build_Windows.bat", r'(?m)^(title PPI-FireBot )[\d.]+( - )'),
    ("Build_Installer_Only.bat", r'(?m)^(title PPI-FireBot )[\d.]+( - )'),
    ("Run_Tests.bat", r'(?m)^(title PPI-FireBot )[\d.]+( - )'),
    ("run_windows.bat", r'(?m)^(title PPI-FireBot )[\d.]+( - )'),
    ("run_linux.sh", r'(?m)^(# PPI FireBot Studio )[\d.]+( - )'),
    ("README.md", r'(?m)^(Version: \*\*)[\d.]+(\*\*)'),
]


def set_version(new, root=ROOT):
    if not re.fullmatch(r"\d+\.\d+\.\d+", new):
        raise SystemExit("The version must look like 1.2.3")
    changed = []
    for name, pattern in RULES:
        path = Path(root) / name
        text = path.read_bytes().decode("utf-8")
        updated, n = re.subn(pattern, lambda m: m.group(1) + new + m.group(2), text)
        if n != 1:
            raise SystemExit(f"{name}: expected exactly one version line, found {n}")
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))
            changed.append(name)
    return changed


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    done = set_version(sys.argv[1])
    print("Version", sys.argv[1], "->", ", ".join(done) or "already up to date")
