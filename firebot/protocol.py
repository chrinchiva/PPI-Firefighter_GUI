"""Serial protocol shared with the firmware (Comms.h).  Frame: $payload*HH\\n"""
from dataclasses import dataclass

STATES = ["WAIT_START", "FOLLOW_LINE", "RECOVER_LINE", "SCAN_FIRE", "AIM", "SPRAY",
          "VERIFY_FIRE", "COMPLETE", "NO_FIRE_FOUND", "ERROR", "TEST",
          "TURN", "U_TURN", "REFILL_WAIT", "END_RUN", "PASS_CROSS", "STOPPING"]      # the last six: Mission firmware 2.x
ERRORS = ["NONE", "LINE_LOST", "CROSS_STUCK", "AIM_TIMEOUT", "FIRE_NOT_OUT", "PC_LINK_LOST"]
ACKS = ["OK", "unknown command", "bad value", "not allowed in this state",
        "pump cool-down, wait 3 s", "disabled in firmware"]
# what the Mission firmware does right now (frame "S"): index = phase number in firmware/fb_core.h
MISSION_PHASES = ["WAIT", "START DELAY", "FOLLOW LINE", "ADVANCE", "BRAKE", "TURN", "TURN (find line)", "U-TURN",
                  "U-TURN (find line)", "FLAME CHECK", "SPRAY", "VERIFY", "WATER STOP", "RUN TO END", "ROLL ON",
                  "RECOVER LINE", "DONE", "ERROR", "TEST",
                  "FIRE SCAN", "AIM", "SPRAY (scan test)", "VERIFY (scan test)", "NO FIRE FOUND"]   # STM32: FIRE SCAN TEST
LAST_EVENT = ["-", "CROSS", "BAR"]
F_ADAPT, F_OSC, F_FAST, F_CROSS, F_PUMP, F_FLAME, F_TUNE, F_REMOTE = (1 << i for i in range(8))


def checksum(payload: str) -> int:
    value = 0
    for byte in payload.encode("ascii", "replace"):
        value ^= byte
    return value


def encode(cmd_id: int, parts) -> bytes:
    payload = ",".join([str(cmd_id)] + [str(p) for p in parts])
    return f"${payload}*{checksum(payload):02X}\n".encode("ascii")


def decode(line: str):
    """Return the list of fields, or None when the frame is damaged."""
    if len(line) < 5 or line[0] != "$" or line[-3] != "*":
        return None
    payload = line[1:-3]
    try:
        if int(line[-2:], 16) != checksum(payload):
            return None
    except ValueError:
        return None
    return payload.split(",")


@dataclass
class MissionStatus:
    """Frame $S,phase,step,count,side,fire_done,ignored,lastev,m_steps*  (about 5 per second)."""
    phase: int
    step: int          # number of the step waiting for the next line (1-based)
    count: int         # lines counted so far
    side: int          # 0 BLUE, 1 RED
    fire_done: int
    ignored: int       # lines that did not match the step (wrong kind)
    lastev: int
    m_steps: int

    @classmethod
    def parse(cls, fields):
        if len(fields) != 9:
            return None
        try:
            return cls(*[int(v) for v in fields[1:]])
        except ValueError:
            return None

    @property
    def phase_name(self):
        return MISSION_PHASES[self.phase] if 0 <= self.phase < len(MISSION_PHASES) else str(self.phase)


@dataclass
class Telemetry:
    seq: int
    ms: int
    state: int
    mask: int
    pos: float
    err: float
    p: float
    i: float
    d: float
    corr: float
    kp: float
    ki: float
    kd: float
    base: int
    pwm_l: int
    pwm_r: int
    cross: int
    flame: int
    servo: int
    spray: int
    error: int
    flags: int
    loop_us: int

    SCALE = (1, 1, 1, 1, 100, 100, 10, 10, 10, 10, 100, 100, 100,
             1, 1, 1, 1, 1, 1, 1, 1, 1, 1)

    @classmethod
    def parse(cls, fields):
        """fields = ['T', seq, ms, ...]"""
        if len(fields) != len(cls.SCALE) + 1:
            return None
        try:
            values = [int(v) if s == 1 else int(v) / s for v, s in zip(fields[1:], cls.SCALE)]
        except ValueError:
            return None
        t = cls(*values)
        if not (0 <= t.state < len(STATES) and 0 <= t.error < len(ERRORS)):
            return None
        return t

    @property
    def state_name(self):
        return STATES[self.state]

    @property
    def error_name(self):
        return ERRORS[self.error]

    def sensor(self, i):
        return bool(self.mask >> i & 1)
