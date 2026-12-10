"""Mission table model (no GUI code): what the robot does at each line (Field Rev B, BLUE / RED sides).
Row order and numbers are the same as the firmware (Mission.h, MSET command):
    MSET,index,on,line,act,dir,adv,wait,ifout,altdir,goto
"""
import json
MAX_STEPS = 12
LINES = ("CROSS", "BAR")
ACTIONS = ("GO", "FIRE", "TURN", "END")
DIRS = ("LEFT", "RIGHT")
IFOUT = ("-", "TURN", "GO", "END")
FIELDS = ("on", "line", "act", "dir", "adv", "wait", "ifout", "altdir", "goto")
LIMITS = {"on": (0, 1), "line": (0, 1), "act": (0, 3), "dir": (0, 1), "adv": (0, 5000),
          "wait": (0, 20000), "ifout": (0, 3), "altdir": (0, 1), "goto": (0, MAX_STEPS)}
SIDE_TEXT = {0: "BLUE side: table as written", 1: "RED side: every LEFT / RIGHT is mirrored"}

_GO = (1, 0, 0, 0, 0, 0, 0, 0, 0)
_TURN_R = (1, 0, 2, 1, 0, 0, 0, 0, 0)
_TURN_L = (1, 0, 2, 0, 0, 0, 0, 0, 0)
_FIRE_R = (1, 1, 1, 1, 0, 0, 0, 0, 0)
_END3 = (1, 1, 3, 0, 0, 3000, 0, 0, 0)

# the table the firmware has after DEF (kept equal to DEF_STEPS in Mission.h; a test compares them)
DEFAULT_ROWS = [_GO, _FIRE_R, _TURN_R, (1, 0, 0, 0, 0, 0, 1, 0, 7), _FIRE_R, _TURN_R, _END3] + [_GO] * 5
DEFAULT_USED = 7

PRESETS = {
    "Both fires (default)": (DEFAULT_ROWS, 7),
    "Fire 2 only": ([_GO, _FIRE_R, _TURN_R, _TURN_L, _END3] + [_GO] * 7, 5),
    "Fire 1 only": ([_TURN_L, _GO, _FIRE_R, _TURN_R, _END3] + [_GO] * 7, 5),
}


# ---------------------------------------------------------------- model (no GUI)
def clamp_row(row):
    """Nine integers inside the firmware limits."""
    out = []
    for name, v in zip(FIELDS, row):
        lo, hi = LIMITS[name]
        out.append(max(lo, min(hi, int(round(float(v))))))
    return tuple(out)


def row_command(index, row):
    """The parts of the serial command for one row."""
    return ["MSET", index] + list(clamp_row(row))


def parse_frame(fields):
    """['M', i, on, line, ...] -> (index, row) or None when it is not a valid row."""
    try:
        if fields[0] != "M" or len(fields) != 11:
            return None
        values = [int(v) for v in fields[1:]]
    except (IndexError, ValueError):
        return None
    if not 0 <= values[0] < MAX_STEPS:
        return None
    return values[0], clamp_row(values[1:])


def describe(row, number, side=0):
    """One plain sentence for a row (the same words as the screenshot)."""
    on, line, act, d, adv, wait, ifout, altdir, goto = clamp_row(row)
    flip = (lambda x: 1 - x) if side else (lambda x: x)
    name = DIRS[flip(d)]
    alt = DIRS[flip(altdir)]
    what = ("a CROSS line", "a BAR line")[line]
    if not on:
        text = f"Count {number}: {what} -> counted, the robot drives straight (switch OFF)"
    else:
        do = {0: "GO straight", 1: f"STOP, flame check, spray, U-turn {name}",
              2: f"TURN {name}", 3: "STOP and wait, then run to the end of the line"}[act]
        text = f"Count {number}: {what} -> {do}"
        if adv:
            text += f" (drive on {adv} ms first)"
        if act == 3 and wait:
            text += f" (wait {wait} ms)"
        if ifout:
            then = {1: f"TURN {alt}", 2: "GO straight", 3: "END"}[ifout]
            text += f"   |   if a fire is out: {then}" + (f" then step {goto}" if goto else "")
    return text


def table_to_json(rows, used, side=0):
    return json.dumps({"format": "PPI-FireBot mission table", "version": 1, "side": side, "used": used,
                       "rows": [list(clamp_row(r)) for r in rows]}, indent=1)


def table_from_json(text):
    """-> (rows, used, side). Raises ValueError with a readable message."""
    try:
        data = json.loads(text)
        rows = [clamp_row(r) for r in data["rows"]]
        used = int(data["used"])
        side = int(data.get("side", 0))
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("This is not a mission table file.") from exc
    if len(rows) != MAX_STEPS or any(len(r) != len(FIELDS) for r in rows) or not 1 <= used <= MAX_STEPS:
        raise ValueError("This is not a mission table file.")
    return rows, used, side


