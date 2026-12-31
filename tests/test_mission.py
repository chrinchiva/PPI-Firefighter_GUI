"""Mission model, params shared with the firmware, and the firmware simulator (built with g++)."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from firebot import mission_model as mm
from firebot import protocol as proto
from firebot.params import ARDUINO_COUNT, PARAMS, BY_NAME
from tests.conftest import build_sim

ROOT = Path(__file__).resolve().parent.parent


def test_params_counts():
    assert PARAMS[ARDUINO_COUNT].group == "STM32 options"
    for n in ("side", "start_step", "m_steps", "turn_adv", "uturn_min", "end_lost", "cross_edge", "curve_ms"):
        assert n in BY_NAME


def test_generated_header_is_up_to_date():
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "gen_firmware_params.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_stm32_project_has_the_same_settings():
    a = (ROOT / "firmware" / "FireBotMission" / "fb_params.h").read_text()
    b = (ROOT / "STM32_PPI_FireBot_Code" / "Core" / "Inc" / "fb_params.h").read_text()
    assert a == b, "copy firmware/FireBotMission/fb_params.h to STM32_PPI_FireBot_Code/Core/Inc"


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


@pytest.mark.parametrize("header", ["firmware/FireBotMission/fb_core.h", "STM32_PPI_FireBot_Code/Core/Inc/fb_core.h"])
def test_state_and_error_names_match_the_robot(header):
    """The robot sends numbers; the app shows the name at that place, so both lists need the same order."""
    text = (ROOT / header).read_text(encoding="utf-8")

    def names(first, prefix):
        body = text[text.index(first):]
        return re.findall(prefix + r"([A-Z][A-Z_]*)", body[:body.index("}")])
    states, errors = names("S_WAIT_START", r"\bS_"), names("E_NONE", r"\bE_")
    assert len(states) == len(proto.STATES) and all(b.startswith(a) for a, b in zip(states, proto.STATES))
    assert errors == proto.ERRORS


@pytest.mark.parametrize("field", ["4x4", "4.8x3.6"])
@pytest.mark.parametrize("core", ["uno", "stm32"])
def test_firmware_simulator_passes(core, field, tmp_path):
    exe = build_sim(core, tmp_path)
    env = dict(os.environ, SIMFIELD=field)
    for args in ([], ["--sweep", "60", "5"], ["--migrate"]):
        r = subprocess.run([str(exe)] + args, capture_output=True, text=True, timeout=600, env=env)
        assert r.returncode == 0, r.stdout[-800:]
