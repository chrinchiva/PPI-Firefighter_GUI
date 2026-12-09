"""Start-with-computer: simulated Windows registry, and the Linux autostart file."""
import sys

from core import autostart


class FakeKey:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeWinreg:
    HKEY_CURRENT_USER, KEY_READ, REG_SZ = "HKCU", 1, 1

    def __init__(self):
        self.values = {}

    def OpenKey(self, root, path, res, access):
        assert root == "HKCU" and path == autostart.RUN_KEY
        return FakeKey(self.values)

    def CreateKey(self, root, path):
        assert root == "HKCU" and path == autostart.RUN_KEY
        return FakeKey(self.values)

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise OSError
        return self.values[name], 1

    def SetValueEx(self, key, name, res, kind, data):
        self.values[name] = data

    def DeleteValue(self, key, name):
        if name not in self.values:
            raise OSError
        del self.values[name]


def test_windows_run_key(monkeypatch):
    fake = FakeWinreg()
    monkeypatch.setattr(autostart, "_winreg", fake)
    assert autostart.is_enabled() is False
    autostart.set_enabled(True)
    assert autostart.is_enabled() is True
    assert fake.values["PPI-FireBot"].startswith('"')           # path is quoted (spaces in folder names)
    autostart.set_enabled(False)
    autostart.set_enabled(False)                                 # twice is fine
    assert autostart.is_enabled() is False


def test_frozen_command_is_only_the_exe(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Users\me\AppData\Local\Programs\PPI-FireBot\PPI-FireBot.exe")
    assert autostart.command_line() == '"' + sys.executable + '"'


def test_linux_autostart_file(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")            # on Windows the registry is used instead
    monkeypatch.setattr(autostart, "_winreg", None)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert autostart.is_enabled() is False
    autostart.set_enabled(True)
    text = autostart.desktop_path().read_text()
    assert "[Desktop Entry]" in text and "Exec=" in text and autostart.is_enabled()
    autostart.set_enabled(False)
    assert not autostart.is_enabled()
