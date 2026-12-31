"""The "is everything ready?" list of the Mission tab.  Plain functions, so the tests can try every situation."""
from dataclasses import dataclass
from math import ceil

from core.i18n import say, tr

from . import field_model as fm
from . import mission_model as mm
from . import sensors

OK, WARN, BAD, WAIT = "ok", "warn", "bad", "wait"


@dataclass
class Check:
    key: str
    state: str              # OK, WARN (can run), BAD (fix it first), WAIT (not known yet)
    title: str
    text: str
    goto: str = ""          # the view of the Mission tab that fixes it


@dataclass
class Situation:
    connected: bool = False
    read: bool = False              # settings were read from the robot
    new_firmware: bool = False      # knows order5 / order8 (2.1 or newer)
    values: dict = None
    steps: list = None              # the table on the screen
    m_steps: int = 7
    robot_steps: dict = None        # {number: Step} as the robot has them
    seen_black: int = 0             # telemetry masks collected since connecting
    seen_white: int = 0
    flame: bool = None
    error: str = ""
    unsaved: bool = False


def line_limits(values, count):
    """(sensors a plain line can cover, sensors that mean CROSS, sensors that mean STOP BAR) - same maths as the robot."""
    def scale(c):
        return c if count == 5 else (c * 8 + 2) // 5
    plain = max(1, min(count - 1, ceil(values["line_w"] * 1.05 / max(1.0, values["pitch"]) - 1e-6)))
    cross = scale(int(values["cross_min"])) if values["cross_min"] else plain + 1
    return plain, cross, scale(int(values["stop_min"]))


def _names(mask, count):
    return ", ".join(f"S{count - i}" for i in reversed(range(count)) if mask >> i & 1)


def run(s):
    v = s.values
    n = 8 if v["n_sens"] >= 6.5 else 5
    full = (1 << n) - 1
    out = []

    def add(key, state, title, text, goto=""):
        out.append(Check(key, state, tr(title), tr(text), goto))

    if not s.connected:
        add("link", BAD, "Robot connected", "Choose the COM port (or WIFI) on the left and press CONNECT.")
    elif not s.read:
        add("link", WAIT, "Robot connected", "Reading the settings from the robot ...")
    elif not s.new_firmware:
        add("link", WARN, "Robot connected", "Old firmware: upload the new one to use the sensor order, team-only steps and fire switches.")
    else:
        add("link", OK, "Robot connected", "Settings were read from the robot.")
    if s.error:
        add("error", WARN, "Last error of the robot", say("{}. Press START again after you fixed the reason.", s.error))

    # sensors
    never_black, never_white = full & ~s.seen_black, full & ~s.seen_white
    all_work = say("All {} line sensors work", n)
    if not s.connected:
        add("sensors", WAIT, all_work, "Connect the robot first.", "SENSORS")
    elif not never_black and not never_white:
        add("sensors", OK, all_work, "Every sensor has seen black and white.", "SENSORS")
    else:
        what = [t for m, t in ((never_black, say("no black yet: {}", _names(never_black, n))),
                               (never_white, say("no white yet: {}", _names(never_white, n)))) if m]
        add("sensors", BAD, all_work, say("Slide something black under all sensors. {}.", "; ".join(what)), "SENSORS")
    order = sensors.decode(v[sensors.order_name(n)], n)
    normal = order == list(range(n)) and v["sens_rev"] < 0.5
    add("order", OK, "Sensor order", "Normal: S1 (far right) to the last one (far left)." if normal else
        "Your own order is used. Check it: black under the far RIGHT must light S1.", "SENSORS")
    plain, cross, bar = line_limits(v, n)
    width = v["pitch"] * (n - 1)
    if cross >= bar:
        add("pitch", BAD, "Sensor spacing and line width", say("A plain line already covers {} sensors, so CROSS and STOP BAR look "
            "the same. Check 'pitch' and 'line width' (Calibration tab).", plain))
    elif width + v["line_w"] > fm.BAR or (n == 8 and v["pitch"] > 18):
        add("pitch", WARN, "Sensor spacing and line width", say("{} sensors with {} mm spacing make a {} mm wide bar. "
            "Is that the real spacing? Measure from centre to centre.", n, f"{v['pitch']:g}", f"{width:g}"))
    else:
        add("pitch", OK, "Sensor spacing and line width", say("Line = up to {} sensors, CROSS = {} or more, STOP BAR = {}.", plain, cross, bar))

    # flame
    used = [st for st in s.steps[:s.m_steps] if st.on and mm.ACTIONS[st.act] == "FIRE"]
    if s.flame is None or not s.connected:
        add("flame", WAIT, "Flame sensor quiet", "Connect the robot first.")
    elif s.flame:
        add("flame", BAD if any(st.opt & mm.O_CHECK for st in used) else WARN, "Flame sensor quiet",
            "It sees a fire now. If there is none: turn the small screw on the sensor, or change 'Digital flame' (Calibration tab).")
    else:
        add("flame", OK, "Flame sensor quiet", "No fire seen now. Hold a flame in front to test it: the FLAME lamp above must light up.")
    weak = [i for i, st in enumerate(s.steps[:s.m_steps], 1) if st in used and st.opt & 3 != 3]
    if weak:
        add("fire", WARN, "Fire switches", say("Flame check or spray is switched off at count {}. Is that what you want?",
                                                 ", ".join(map(str, weak))), "STEPS")

    # the plan, for both teams
    for side, team in enumerate(mm.TEAMS):
        w = fm.walk(s.steps, s.m_steps, side)
        if w.complete:
            add("route" + team, OK, f"{team} team: route", " > ".join([tr(fm.PLACES[p]) for p in w.places] + [tr("Safe Zone")]), "FIELD")
        else:
            add("route" + team, BAD, f"{team} team: route", w.problem, "STEPS")

    side = int(v["side"])
    add("side", OK, "Team", say("The robot will drive as {} (or the colour of the button you press)." if v["side_sw"] > 0.5 else
                                "The robot will drive as {}. Change it with the BLUE / RED button above.", mm.TEAMS[side]))
    first = int(v["start_step"])
    if first == 1 and v["start_fd"] < 0.5:
        add("start", OK, "Start position", "The run starts at count 1, from the START line.")
    else:
        add("start", WARN, "Start position", say("The run starts at count {}, fire already out. For a normal run choose 'Start at count' 1."
            if v["start_fd"] > 0.5 else "The run starts at count {}. For a normal run choose 'Start at count' 1.", first))

    # screen = robot = memory
    if not s.connected:
        add("sent", WAIT, "Plan is in the robot", "Connect the robot, then press 'Send table'.")
    else:
        rob = s.robot_steps or {}
        diff = [i for i in range(1, s.m_steps + 1) if rob.get(i) != s.steps[i - 1]]
        if not rob:
            add("sent", WAIT, "Plan is in the robot", "Press 'Read table' or 'Send table'.")
        elif diff or int(v["m_steps"]) != s.m_steps:
            add("sent", BAD, "Plan is in the robot", say("The screen is different from the robot at count {}. Press 'Send table'.",
                                                          ", ".join(map(str, diff or [s.m_steps]))))
        else:
            add("sent", OK, "Plan is in the robot", "The robot has the same plan as the screen.")
        add("saved", WARN if s.unsaved else OK, "Saved in the robot", "Press 'Save to robot EEPROM', or the changes are lost at power off."
            if s.unsaved else "Nothing is waiting to be saved.")
    return out


def summary(checks):
    """(state, sentence) for the big line on top."""
    bad = sum(c.state == BAD for c in checks)
    wait = sum(c.state == WAIT for c in checks)
    warn = sum(c.state == WARN for c in checks)
    if bad:
        return BAD, say("NOT READY: fix {} red lines" if bad > 1 else "NOT READY: fix {} red line", bad)
    if wait:
        return WAIT, tr("WAITING: some checks need the robot")
    if warn:
        return WARN, say("CAN RUN: look at {} yellow lines" if warn > 1 else "CAN RUN: look at {} yellow line", warn)
    return OK, tr("READY: put the robot on the START line")
