"""Paths, JSON store (two processes), settings, language, logging, processes."""
import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from core import i18n, logs, paths, proc
from core import version as V
from core.settings import DEFAULTS, SETTINGS_VERSION, Settings, merge_defaults
from core.store import JsonStore, atomic_write_json, file_lock, read_json

ROOT = Path(__file__).resolve().parent.parent


# ---------------- paths ----------------
def test_env_overrides(tmp_path):
    assert paths.data_dir() == tmp_path / "data"
    assert paths.export_dir() == tmp_path / "exports"
    assert paths.settings_file() == tmp_path / "data" / "settings.json"


def test_dev_mode_data_folder_is_inside_the_project(monkeypatch, tmp_path):
    monkeypatch.delenv("PPIFB_DATA_DIR")
    monkeypatch.setattr(paths, "resource_dir", lambda: tmp_path / "proj")
    assert paths.is_installed() is False
    assert paths.data_dir() == tmp_path / "proj" / "data"


def test_installed_mode_folders(monkeypatch, tmp_path):
    monkeypatch.delenv("PPIFB_DATA_DIR")
    monkeypatch.delenv("PPIFB_EXPORT_DIR")
    monkeypatch.setenv("PPIFB_INSTALLED", "1")
    monkeypatch.setattr(sys, "platform", "linux")             # the Windows folder is tested in the next test
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))  # Path.home() reads this one on Windows
    assert paths.data_dir() == tmp_path / "xdg" / "PPI" / "PPI-FireBot"
    assert paths.export_dir() == tmp_path / "home" / "Documents" / "PPI-FireBot"


def test_windows_installed_folder_uses_localappdata(monkeypatch, tmp_path):
    monkeypatch.delenv("PPIFB_DATA_DIR")
    monkeypatch.setenv("PPIFB_INSTALLED", "1")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setattr(sys, "platform", "win32")
    assert paths.local_appdata() == tmp_path / "Local"
    assert paths.data_dir() == tmp_path / "Local" / "PPI" / "PPI-FireBot"


def test_frozen_counts_as_installed(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert paths.is_installed()


def test_first_run_copies_defaults_once_and_never_overwrites():
    assert set(paths.first_run_setup()) == {"logo.png", "icon.ico"}
    mine = paths.data_dir() / "assets" / "logo.png"
    mine.write_bytes(b"my own logo")
    assert paths.first_run_setup() == []
    assert mine.read_bytes() == b"my own logo"
    assert paths.user_asset("logo.png") == mine


# ---------------- store ----------------
def test_atomic_write_leaves_no_temp_files(tmp_path):
    target = tmp_path / "a.json"
    atomic_write_json(target, {"x": 1, "kh": "ខ្មែរ"})
    assert json.loads(target.read_text(encoding="utf-8")) == {"x": 1, "kh": "ខ្មែរ"}
    assert [p.name for p in tmp_path.iterdir() if p.suffix == ".tmp"] == []


def test_broken_json_is_renamed_not_fatal(tmp_path):
    target = tmp_path / "s.json"
    target.write_text("{not json", encoding="utf-8")
    assert read_json(target, {"d": 1}) == {"d": 1}
    assert not target.exists()
    assert (tmp_path / "s.json.broken").read_text() == "{not json"


def test_two_processes_write_the_same_file_without_losing_updates(tmp_path):
    target = tmp_path / "counter.json"
    code = (
        "import sys; sys.path.insert(0, %r)\n"
        "from core.store import JsonStore\n"
        "s = JsonStore(sys.argv[1])\n"
        "for _ in range(60):\n"
        "    s.update(lambda d: d.__setitem__(sys.argv[2], d.get(sys.argv[2], 0) + 1))\n" % str(ROOT))
    procs = [subprocess.Popen([sys.executable, "-c", code, str(target), key]) for key in ("a", "b", "c")]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0]
    assert json.loads(target.read_text()) == {"a": 60, "b": 60, "c": 60}


def test_lock_times_out_when_held(tmp_path):
    target = tmp_path / "x.json"
    with file_lock(target):
        with pytest.raises(TimeoutError):
            with file_lock(target, timeout=0.2):
                pass


# ---------------- settings ----------------
def test_settings_created_with_defaults():
    s = Settings()
    assert s.get("language") == "en" and s.get("auto_check_updates") is True
    assert s.get("update_repo") == V.UPDATE_REPO
    assert json.loads(paths.settings_file().read_text())["settings_version"] == SETTINGS_VERSION


def test_old_settings_get_new_keys_and_keep_their_values():
    paths.settings_file().write_text(json.dumps({"language": "km", "last_port": "COM7"}), encoding="utf-8")
    s = Settings()
    assert s.get("language") == "km" and s.get("last_port") == "COM7"
    assert s.get("check_interval_hours") == DEFAULTS["check_interval_hours"]
    stored = json.loads(paths.settings_file().read_text())
    assert stored["settings_version"] == SETTINGS_VERSION and "auto_check_updates" in stored


def test_broken_settings_file_does_not_crash():
    paths.settings_file().write_text("{{{", encoding="utf-8")
    s = Settings()
    assert s.get("language") == "en"
    assert (paths.data_dir() / "settings.json.broken").exists()


def test_bad_language_value_is_reset():
    merged, changed = merge_defaults({"language": "fr"})
    assert merged["language"] == "en" and changed


def test_settings_set_persists_and_two_objects_do_not_clobber_each_other():
    a, b = Settings(), Settings()
    a.set(last_port="COM3")
    b.set(language="km")
    stored = json.loads(paths.settings_file().read_text())
    assert stored["last_port"] == "COM3" and stored["language"] == "km"


# ---------------- language ----------------
def test_km_json_is_complete_and_clean():
    data = json.loads((ROOT / "assets" / "lang" / "km.json").read_text(encoding="utf-8"))
    assert len(data) > 100
    for key, value in data.items():
        assert value.strip(), key
        assert not value.startswith("TODO"), key
    for tab in ("Dashboard", "Graphs", "Wiring", "Updates", "Preferences", "CONNECT", "Check now"):
        assert tab in data


def test_translation_and_fallback():
    assert i18n.tr("Graphs") == "Graphs"
    i18n.set_language("km")
    assert i18n.tr("Graphs") == "ក្រាហ្វ"
    assert i18n.tr("Something new") == "Something new"
    assert i18n.tr("  Graphs ") == "  ក្រាហ្វ "           # the caller's spaces are kept
    assert i18n.set_language("zz") == "en"


def test_user_translation_file_overrides_the_bundled_one():
    (paths.data_dir() / "lang").mkdir()
    (paths.data_dir() / "lang" / "km.json").write_text(json.dumps({"Graphs": "ក្រាហ្វិក"}), encoding="utf-8")
    i18n.set_language("km")
    assert i18n.tr("Graphs") == "ក្រាហ្វិក"
    assert i18n.tr("Pause") == "ផ្អាក"                      # untouched keys still come from the bundled file


# ---------------- logging and processes ----------------
def test_missing_console_streams_are_replaced(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    monkeypatch.setattr(sys, "stdin", None)
    logs.fix_missing_streams()
    print("must not crash")
    sys.stderr.write("x")
    assert sys.stdin.read() == ""


def test_network_problem_is_one_line_and_bugs_keep_their_traceback(caplog):
    logs.LOG.propagate = True
    with caplog.at_level(logging.INFO, logger="firebot"):
        logs.network_problem("update check", OSError("Cannot reach GitHub\nsecond line"))
        try:
            raise ValueError("real bug")
        except ValueError:
            logs.unexpected("update check failed")
    short, bug = caplog.records[-2], caplog.records[-1]
    assert short.exc_info is None and "second line" not in short.getMessage()
    assert bug.exc_info and bug.exc_info[0] is ValueError


def test_pythonw_is_replaced_by_python_for_children():
    assert proc.console_python(r"C:\Py\pythonw.exe").endswith("python.exe")
    assert proc.console_python("/usr/bin/python3") == "/usr/bin/python3"


def test_windows_children_start_hidden_and_detached(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    flags = proc.hidden_flags(detached=True)
    assert flags & proc.CREATE_NO_WINDOW and flags & proc.DETACHED_PROCESS
    seen = {}
    proc.start_background(["x.exe"], popen=lambda cmd, **kw: seen.update(cmd=cmd, **kw))
    assert seen["creationflags"] & proc.CREATE_NO_WINDOW
    assert seen["stdout"] == subprocess.DEVNULL and seen["stdin"] == subprocess.DEVNULL


def test_restart_command(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert proc.restart_command() == [sys.executable]
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    cmd = proc.restart_command("main.py")
    assert cmd[1].endswith("main.py")
