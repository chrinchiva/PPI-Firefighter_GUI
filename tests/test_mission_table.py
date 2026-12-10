"""Mission feature: firmware and app must agree (settings header, default table, state names), and the table tools work."""
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest

from firebot import missiontable as mt
from firebot import protocol as proto
from firebot.params import ARDUINO_COUNT, BY_NAME, PARAMS

ROOT = Path(__file__).resolve().parent.parent
FW = ROOT / "firmware" / "FireBotMission"


def test_generated_header_is_in_sync():
    spec = importlib.util.spec_from_file_location("gen", ROOT / "tools" / "gen_fb_params.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    assert (FW / "fb_params.h").read_text() == gen.render(), "run: python tools/gen_fb_params.py"


def test_header_has_every_arduino_setting():
    names = re.findall(r'X\(P_\w+,"(\w+)"', (FW / "fb_params.h").read_text())
    assert names == [p.name for p in PARAMS[:ARDUINO_COUNT]]
    assert all(len(n) <= 10 for n in names)


def test_default_table_matches_firmware():
    text = (FW / "Mission.h").read_text()
    block = text[text.index("static const Step DEF_STEPS"):text.index("void defaultSteps")]
    pat = re.compile(r"\{(\d),\s*LN_(\w+),\s*ACT_(\w+),\s*DIR_(\w+),\s*IF_(\w+),\s*DIR_(\w+),\s*(\d+),\s*(\d+),\s*(\d+)\}")
    rows = []
    for on, line, act, d, ifout, alt, goto, adv, wait in pat.findall(block):
        rows.append((int(on), mt.LINES.index(line), mt.ACTIONS.index(act), mt.DIRS.index(d), int(adv), int(wait),
                     ("NONE", "TURN", "GO", "END").index(ifout), mt.DIRS.index(alt), int(goto)))
    assert rows == [tuple(r) for r in mt.DEFAULT_ROWS]
    assert len(rows) == mt.MAX_STEPS


def test_state_and_error_names_match_firmware():
    cfg = (FW / "Config.h").read_text()
    states = re.search(r"enum State[^{]*\{(.*?)\}", cfg, re.S).group(1)
    names = [s.strip()[3:] for s in re.findall(r"ST_\w+", states)]
    assert names == proto.STATES
    errs = re.search(r"enum Error[^{]*\{(.*?)\}", cfg, re.S).group(1)
    assert [e[4:] for e in re.findall(r"ERR_\w+", errs)] == proto.ERRORS


def test_mission_settings_exist_with_the_defaults_the_guide_names():
    for name in ("mis_en", "side", "start_at", "mis_steps", "on_fire", "alt_en", "bar_min", "curve_ms", "turn_adv",
                 "turn_spd", "turn_min", "turn_to", "uturn_min", "brake_ms", "brake_spd", "end_adv"):
        assert name in BY_NAME and BY_NAME[name].group == "Mission"
    assert BY_NAME["cross_min"].default == 4 and BY_NAME["bar_min"].default == 5


def test_row_command_clamps():
    assert mt.row_command(2, (1, 1, 1, 1, 0, 0, 0, 0, 0)) == ["MSET", 2, 1, 1, 1, 1, 0, 0, 0, 0, 0]
    assert mt.row_command(0, (5, 9, 9, 9, 99999, 99999, 9, 9, 99)) == ["MSET", 0, 1, 1, 3, 1, 5000, 20000, 3, 1, 12]


def test_parse_frame():
    assert mt.parse_frame(["M", "6", "1", "1", "3", "0", "0", "3000", "0", "0", "0"]) == (6, (1, 1, 3, 0, 0, 3000, 0, 0, 0))
    for bad in (["M", "12", "1", "1", "3", "0", "0", "0", "0", "0", "0"], ["M", "1", "x", "1", "3", "0", "0", "0", "0", "0", "0"],
                ["M", "1", "1"], ["P", "1", "1", "1", "3", "0", "0", "0", "0", "0", "0"]):
        assert mt.parse_frame(bad) is None


def test_describe_mirrors_directions_for_red():
    row = mt.DEFAULT_ROWS[1]                       # FIRE, U-turn RIGHT
    assert "U-turn RIGHT" in mt.describe(row, 2, 0) and "U-turn LEFT" in mt.describe(row, 2, 1)
    assert "if a fire is out: TURN LEFT then step 7" in mt.describe(mt.DEFAULT_ROWS[3], 4, 0)
    assert "switch OFF" in mt.describe((0, 0, 0, 0, 0, 0, 0, 0, 0), 1)


def test_file_round_trip_and_bad_files():
    rows, used, side = mt.table_from_json(mt.table_to_json(mt.DEFAULT_ROWS, 7, 1))
    assert [tuple(r) for r in rows] == [tuple(r) for r in mt.DEFAULT_ROWS] and used == 7 and side == 1
    for bad in ("", "{}", "[1]", json.dumps({"rows": [[1]] * 12, "used": 7}),
                json.dumps({"rows": [list(r) for r in mt.DEFAULT_ROWS], "used": 0})):
        with pytest.raises(ValueError):
            mt.table_from_json(bad)


def test_presets_are_complete_tables():
    for name, (rows, used) in mt.PRESETS.items():
        assert len(rows) == mt.MAX_STEPS and 1 <= used <= mt.MAX_STEPS
        assert rows[used - 1][2] == 3, f"{name}: the last used step must be END"


# ---- the real tab (needs a display) ----
tk = pytest.importorskip("tkinter")


def _display_ok():
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        return False
    try:
        tk.Tk().destroy()
        return True
    except Exception:
        return False


gui = pytest.mark.skipif(not _display_ok(), reason="no display")


class FakeLink:
    connected = True

    def __init__(self):
        self.sent = []

    def send(self, *parts, key=None, timeout=0.25, retries=5):
        self.sent.append([str(p) for p in parts])
        return True

    def has_queued(self, key):
        return False

    def set_param(self, name, value):
        return self.send("SET", name, f"{value:.3f}".rstrip("0").rstrip("."))


@gui
def test_tab_edit_send_read_and_presets():
    from tests.test_gui import make_app
    app, _ = make_app("en")
    try:
        app.update()
        tab = app.mission
        app.link = FakeLink()
        # edit row 3 on screen -> model
        tab.cells[2]["act"].set("GO")
        tab._edit(2)
        assert tab.rows[2][2] == 0
        tab.cells[0]["adv"].delete(0, "end"); tab.cells[0]["adv"].insert(0, "99999"); tab._edit(0)
        assert tab.rows[0][4] == 5000 and tab.cells[0]["adv"].get() == "5000"
        tab.cells[0]["wait"].delete(0, "end"); tab.cells[0]["wait"].insert(0, "abc"); tab._edit(0)
        assert tab.rows[0][5] == 0                                  # text is ignored
        # send: 12 MSET commands then the steps-used setting
        tab.apply_preset("Fire 1 only")
        app.link.sent.clear()
        tab.send()
        msets = [s for s in app.link.sent if s[0] == "MSET"]
        assert len(msets) == 12 and msets[0][:2] == ["MSET", "0"] and msets[0][2:] == ["1", "0", "2", "0", "0", "0", "0", "0", "0"]
        assert ["SET", "mis_steps", "5"] in app.link.sent
        # read: rows come back from the robot
        tab.read()
        assert ["MGET"] in app.link.sent
        tab.on_row(6, (1, 1, 3, 0, 0, 1234, 0, 0, 0))
        assert tab.cells[6]["wait"].get() == "1234"
        # side switch changes the settings and the help text
        tab.set_side(1)
        assert app.values["side"] == 1 and "mirrored" in tab.side_text.cget("text")
        assert "U-turn LEFT" in tab.help.get("1.0", "end")
        tab.default()
        assert [tuple(r) for r in tab.rows] == [tuple(r) for r in mt.DEFAULT_ROWS] and app.values["mis_steps"] == 7
        # steps not used are greyed out
        tab.apply_preset("Fire 2 only")
        assert str(tab.cells[8]["act"].cget("state")) == "disabled" and str(tab.cells[0]["act"].cget("state")) == "normal"
    finally:
        app.destroy()


@gui
def test_robot_events_reach_the_tab():
    from tests.test_gui import make_app
    app, _ = make_app("en")
    try:
        app.update()
        app.robot_params.update(["mis_steps"])
        app.link = FakeLink()
        app.mission.on_row(0, (1, 0, 2, 1, 0, 0, 0, 0, 0))
        app.mission.on_done()
        assert app.mission.cells[0]["act"].get() == "TURN"
        assert proto.STATES[11] == "ADVANCE" and proto.ERRORS[6] == "TURN_TIMEOUT"
    finally:
        app.destroy()
