"""The mission table: what the robot does at the 1st, 2nd, 3rd ... line it meets.  No GUI code here (easy to test).

The table is written for the BLUE side (Team A lane).  On the RED side (Team B, the mirror image) the robot
swaps every LEFT / RIGHT by itself, so ONE table works for both sides.
"""
from dataclasses import asdict, dataclass, fields

MAX_STEPS = 12
ALT_NONE = 255
EVENTS = ["CROSS", "BAR"]                          # CROSS = 3+ sensors (incl. an outer one) black, BAR = all 5 black
ACTIONS = ["GO", "TURN", "FIRE", "WAIT", "END", "STOP"]
DIRS = ["LEFT", "RIGHT"]
TEAMS = ["BLUE", "RED"]
OFF, BOTH, ONLY_BLUE, ONLY_RED = range(4)          # Step.on
O_CHECK, O_SPRAY, O_UTURN, O_ALL = 1, 2, 4, 7      # Step.opt: the switches of a FIRE step
ACTION_HELP = {
    "GO": "drive straight over the line (it is still counted)",
    "TURN": "turn onto the new line",
    "FIRE": "stop, look for flame, spray until out, then U-turn",
    "WAIT": "stop for the water time, then carry on",
    "END": "stop for the water time, then run straight until the line ends and stop (finish)",
    "STOP": "stop here and finish",
}


@dataclass
class Step:
    on: int = 1              # 0 = SKIP (counted, the robot just drives straight over it), 1 = both teams, 2 = BLUE only, 3 = RED only
    ev: int = 0              # EVENTS index
    act: int = 0             # ACTIONS index
    dir: int = 0             # DIRS index (BLUE side; RED is mirrored)
    adv: int = 0             # ms to drive forward before a TURN (0 = setting turn_adv)
    wait: int = 0            # ms standing still for WAIT / END (0 = setting refill_ms)
    alt_act: int = ALT_NONE  # action to use once a fire is out and setting fire_skip = 1
    alt_dir: int = 0
    alt_next: int = 0        # step to continue with after the alternative (0 = the next one)
    opt: int = O_ALL         # FIRE: O_CHECK flame check + O_SPRAY pump + O_UTURN (firmware 2.1 and newer)

    def used_by(self, side):
        return self.on == BOTH or self.on == ONLY_BLUE + side

    def args(self, number):
        return [number] + [getattr(self, f.name) for f in fields(self)]

    @classmethod
    def from_args(cls, values):
        return cls(*[int(v) for v in values])

    def valid(self):
        return (self.on in (0, 1, 2, 3) and 0 <= self.opt <= O_ALL and self.ev in (0, 1) and 0 <= self.act < len(ACTIONS) and self.dir in (0, 1)
                and 0 <= self.adv <= 5000 and 0 <= self.wait <= 20000
                and (self.alt_act == ALT_NONE or (0 <= self.alt_act < len(ACTIONS) and self.alt_dir in (0, 1)
                                                  and 0 <= self.alt_next <= MAX_STEPS)))


def default_steps():
    """The Rev B field, both fires, written for the BLUE side. Must equal defaults_steps() in firmware/fb_core.cpp."""
    s = [Step() for _ in range(MAX_STEPS)]
    s[0] = Step(1, 0, 0, 0)                                 # 1 cross at J (out)           GO straight
    s[1] = Step(1, 1, 2, 1)                                 # 2 bar at fire 2              FIRE, U-turn RIGHT
    s[2] = Step(1, 0, 1, 1)                                 # 3 cross at J (back)          TURN RIGHT
    s[3] = Step(1, 0, 0, 0, alt_act=1, alt_dir=0, alt_next=7)   # 4 cross at T-junction    GO  | ALT: TURN LEFT -> step 7
    s[4] = Step(1, 1, 2, 1)                                 # 5 bar at fire 1              FIRE, U-turn RIGHT
    s[5] = Step(1, 0, 1, 1)                                 # 6 cross at T-junction (back) TURN RIGHT
    s[6] = Step(1, 1, 4, 0)                                 # 7 bar at water tank          END (wait, run to line end)
    return s


def preset_steps(name):
    """(steps, m_steps) for a ready-made plan."""
    s = default_steps()
    if name == "Fire 2 only":                               # fire 2 is lit: skip fire 1
        s[3] = Step(1, 0, 1, 0)                             # T-junction: turn LEFT (south)
        s[4] = Step(1, 1, 4, 0)                             # water bar: END
        return s, 5
    if name == "Fire 1 only":                               # fire 1 is lit: turn at J straight away
        s[0] = Step(1, 0, 1, 0)                             # J: turn LEFT (toward the T line)
        s[1] = Step(1, 0, 0, 0)                             # T-junction: straight on
        s[2] = Step(1, 1, 2, 1)                             # fire 1: FIRE
        s[3] = Step(1, 0, 1, 1)                             # T-junction back: turn RIGHT
        s[4] = Step(1, 1, 4, 0)                             # water bar: END
        return s, 5
    return s, 7


PRESETS = ["Both fires (default)", "Fire 2 only", "Fire 1 only"]


def describe(step, number, side=0):
    """One plain sentence, e.g. 'Count 3: a CROSS line -> TURN RIGHT'. `side` 1 = RED (directions mirrored)."""
    def d(i):
        return DIRS[(i ^ side) & 1]
    line = EVENTS[step.ev]
    if not step.used_by(side):
        return f"Count {number}: a {line} line -> SKIPPED (drives straight over it)"

    def what(act, dr):
        name = ACTIONS[act]
        if name == "TURN":
            return f"TURN {d(dr)}"
        if name == "FIRE":
            parts = ["STOP"] + [t for bit, t in ((O_CHECK, "flame check"), (O_SPRAY, "spray"),
                                                 (O_UTURN, f"U-turn {d(dr)}")) if step.opt & bit]
            return ", ".join(parts if step.opt & O_UTURN else parts + ["then straight on"])
        if name == "WAIT":
            return "STOP and wait"
        if name == "END":
            return "STOP and wait, then run to the end of the line"
        if name == "GO":
            return "GO straight"
        return "STOP and finish"
    text = f"Count {number}: a {line} line -> {what(step.act, step.dir)}"
    if step.alt_act != ALT_NONE:
        text += f"   |  if a fire is out: {what(step.alt_act, step.alt_dir)}"
        text += f" then step {step.alt_next}" if step.alt_next else ""
    return text


def works_on_old_firmware(step):
    """False when the step needs firmware 2.1 (one team only, or a fire switch is off)."""
    return step.on in (OFF, BOTH) and step.opt == O_ALL


def to_json(steps, m_steps):
    return {"m_steps": m_steps, "steps": [asdict(s) for s in steps]}


def from_json(data):
    steps = [Step(**{k: int(v) for k, v in item.items() if k in Step.__dataclass_fields__}) for item in data["steps"]]
    steps = (steps + [Step() for _ in range(MAX_STEPS)])[:MAX_STEPS]
    m = int(data.get("m_steps", 7))
    if not 1 <= m <= MAX_STEPS or not all(s.valid() for s in steps):
        raise ValueError("not a valid mission file")
    return steps, m
