"""Mission model, params shared with the firmware, and the firmware simulator (built with g++)."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from firebot import mission_model as mm
from firebot import protocol as proto
from firebot.params import ARDUINO_COUNT, PARAMS, BY_NAME

ROOT = Path(__file__).resolve().parent.parent
SIM = ROOT / "firmware" / "sim"


def test_params_counts():
    assert PARAMS[ARDUINO_COUNT].group == "STM32 options"
    for n in ("side", "start_step", "m_steps", "turn_adv", "uturn_min", "end_lost", "cross_edge", "curve_ms"):
        assert n in BY_NAME


def test_generated_header_is_up_to_date():
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "gen_firmware_params.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_default_table_matches_firmware():
    src = (ROOT / "firmware" / "FireBotMission" / "fb_core.cpp").read_text()
    body = src[src.index("void defaults_steps"):]
    steps = mm.default_steps()
    assert all(s.valid() for s in steps)
    assert steps[1].ev == 1 and steps[6].act == mm.ACTIONS.index("END")
    assert "A_END" in body and "alt" in body.lower()


def test_describe_mirrors_for_red():
    s = mm.default_steps()[2]
    assert "TURN RIGHT" in mm.describe(s, 3, 0) and "TURN LEFT" in mm.describe(s, 3, 1)
    s.on = 0
    assert "SKIPPED" in mm.describe(s, 3)


def test_json_round_trip():
    steps, m = mm.preset_steps("Fire 2 only")
    again, m2 = mm.from_json(mm.to_json(steps, m))
    assert again == steps and m2 == m
    with pytest.raises(ValueError):
        mm.from_json({"m_steps": 99, "steps": []})


def test_status_and_states():
    st = proto.MissionStatus.parse(["S", "2", "3", "2", "1", "0", "0", "1", "7"])
    assert st and st.phase_name == "FOLLOW LINE" and st.side == 1
    assert proto.MissionStatus.parse(["S", "1"]) is None
    assert len(proto.STATES) == 17


@pytest.mark.skipif(shutil.which("g++") is None, reason="no g++")
def test_firmware_simulator_passes(tmp_path):
    exe = tmp_path / "sim"
    src = [str(SIM / "sim.cpp"), str(ROOT / "firmware/FireBotMission/fb_core.cpp"),
           str(ROOT / "firmware/FireBotMission/fb_comms.cpp")]
    b = subprocess.run(["g++", "-std=c++11", "-O2", "-o", str(exe)] + src, capture_output=True, text=True)
    assert b.returncode == 0, b.stderr
    r = subprocess.run([str(exe), "--tests"], capture_output=True, text=True, timeout=600)
    assert re.search(r"\b0 failed", r.stdout), r.stdout[-800:]
    r = subprocess.run([str(exe), "--sweep", "60", "5"], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-800:]
