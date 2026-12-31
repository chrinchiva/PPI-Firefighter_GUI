"""The first table format (missiontable.py, Mission.h).  The Mission tab of today is tested in test_mission.py and test_gui.py."""
import json
import re
from pathlib import Path

import pytest

from firebot import missiontable as mt

ROOT = Path(__file__).resolve().parent.parent
FW = ROOT / "firmware" / "FireBotMission"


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
