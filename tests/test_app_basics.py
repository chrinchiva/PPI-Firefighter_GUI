"""Command line, Khmer drawing, protocol, tuner."""
import subprocess
import sys
from pathlib import Path

import pytest

import main as app_main
from core import khmer
from core import version as V
from firebot import protocol, tuner

ROOT = Path(__file__).resolve().parent.parent


def test_version_flag_in_process(capsys):
    assert app_main.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"{V.APP_NAME} {V.VERSION}"


def test_version_flag_as_a_real_process():
    out = subprocess.run([sys.executable, str(ROOT / "main.py"), "--version"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and V.VERSION in out.stdout


def test_data_dir_flag(capsys, tmp_path):
    assert app_main.main(["--data-dir"]) == 0
    assert capsys.readouterr().out.strip() == str(tmp_path / "data")


def test_check_update_flag(github, capsys):
    github.release("v1.1.0")
    from core.settings import Settings
    Settings().set(update_repo="o/r")
    assert app_main.main(["--check-update"]) == 0
    assert "new version is available" in capsys.readouterr().out
    github.release("v1.0.0")
    assert app_main.main(["--check-update"]) == 0
    assert "latest version" in capsys.readouterr().out


def test_check_update_failure_exit_code(monkeypatch, capsys):
    monkeypatch.setenv("PPIFB_UPDATE_API", "http://127.0.0.1:9")
    assert app_main.main(["--check-update"]) == 2
    assert "Update check failed" in capsys.readouterr().out


# ---- Khmer ----
def test_needs_image_only_for_khmer_on_linux(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert khmer.needs_image("ក្រាហ្វ") and khmer.needs_image("Pause ផ្អាក")
    assert not khmer.needs_image("Pause")


def test_windows_draws_khmer_as_normal_text(monkeypatch):
    """Found in the first Windows build log: on Windows Tk shapes Khmer itself, so no picture is wanted."""
    monkeypatch.setattr(sys, "platform", "win32")
    assert not khmer.needs_image("ក្រាហ្វ")
    assert not khmer.needs_image("Pause ផ្អាក")


def test_split_runs_separates_scripts():
    runs = khmer.split_runs("PID កម្រិត 5")
    assert "".join(r[1] for r in runs) == "PID កម្រិត 5"
    assert {r[0] for r in runs} == {True, False}               # both a Khmer run and a Latin run


@pytest.mark.skipif(not khmer.available(), reason="no Khmer font / raqm on this machine")
def test_khmer_render_makes_pictures_of_sensible_size():
    one = khmer.render("ក្រាហ្វ", 16, "#ffffff")
    assert one.width > 10 and 10 < one.height < 60
    wide = khmer.render("ការតភ្ជាប់ ទៅកាន់ រ៉ូបូត ដើម្បី ដំឡើង", 16, "#fff", wrap=120)
    assert wide.width <= 125 and wide.height > one.height              # wrapped to several lines
    assert khmer.render("ក្រាហ្វ", 16, "#fff") is khmer.render("ក្រាហ្វ", 16, "#fff")   # cached


def test_clusters_never_split_a_syllable():
    word = "ក្រាហ្វ"
    assert "".join(khmer.clusters(word)) == word
    assert len(khmer.clusters(word)) < len(word)


# ---- original robot code still behaves ----
def test_frame_roundtrip_and_damage():
    frame = protocol.encode(7, ["kp", 38]).decode().strip()
    assert protocol.decode(frame) == ["7", "kp", "38"]
    assert protocol.decode(frame[:-1] + ("0" if frame[-1] != "0" else "1")) is None
    assert protocol.decode("garbage") is None


def test_telemetry_parse():
    fields = ["T"] + ["0"] * 23
    t = protocol.Telemetry.parse(fields)
    assert t is not None and t.state_name == "WAIT_START"
    assert protocol.Telemetry.parse(fields[:-1]) is None
    bad = list(fields)
    bad[3] = "99"       # state number out of range
    assert protocol.Telemetry.parse(bad) is None


def test_smart_tuner_starts_in_a_safe_mode():
    t = tuner.SmartTuner({"kp": 38, "kd": 5})
    acts = t.start()
    assert ("set", "adapt", 0) in acts and ("run",) in acts and t.active
