"""Talks to the real firmware code (compiled for the PC, firmware/sim --stdio) with the app's own protocol module."""
import random
import subprocess

import pytest

from firebot import mission_model as mm
from firebot import protocol as proto
from firebot import sensors
from firebot.params import PARAMS, BY_NAME
from tests.conftest import build_sim


@pytest.fixture(scope="module", params=["uno", "stm32"])
def exe(request, tmp_path_factory):
    """Every test runs with the Arduino code and with the STM32 code."""
    return build_sim(request.param, tmp_path_factory.mktemp("sim"))


class Robot:
    def __init__(self, exe):
        self.p = subprocess.Popen([str(exe), "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.n = 0

    def raw(self, text):
        self.p.stdin.write(text)
        self.p.stdin.flush()
        frames = []
        while True:
            line = self.p.stdout.readline().strip()
            if line == "#done":
                return frames
            if line.startswith("$"):
                f = proto.decode(line)
                if f:
                    frames.append(f)

    def cmd(self, *parts):
        self.n += 1
        return self.raw(proto.encode(self.n, parts).decode())

    def reset(self):
        return self.raw("#reset\n")

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


@pytest.fixture
def robot(exe):
    r = Robot(exe)
    yield r
    r.close()


def kinds(frames, k):
    return [f for f in frames if f[0] == k]


def test_hello_and_params(robot):
    hello = kinds(robot.cmd("HELLO"), "I")
    assert hello and int(hello[0][3]) == len(PARAMS)
    frames = robot.cmd("GET")
    for _ in range(6):                        # long answers may need a few more polls
        if kinds(frames, "E"):
            break
        frames += robot.raw("\n")
    got = {PARAMS[int(f[1])].name: float(f[3]) for f in kinds(frames, "P")}
    assert len(got) == len(PARAMS) and kinds(frames, "E")
    assert got["cross_min"] == BY_NAME["cross_min"].default and got["m_steps"] == 7


def test_set_ack_and_bad_values(robot):
    ok = kinds(robot.cmd("SET", "turn_adv", "222"), "A")
    assert ok and int(ok[0][2]) == 0
    bad = kinds(robot.cmd("SET", "no_such_param", "1"), "A")
    assert bad and int(bad[0][2]) != 0
    assert not robot.raw("$1,SET,turn_adv,5*00\n")        # wrong checksum: no answer at all


def test_mission_table_round_trip_and_persistence(robot):
    steps, m = mm.preset_steps("Fire 2 only")
    for i, s in enumerate(steps):
        a = kinds(robot.cmd("MSET", *s.args(i + 1)), "A")
        assert a and int(a[0][2]) == 0, (i, a)
    assert int(kinds(robot.cmd("SET", "m_steps", m), "A")[0][2]) == 0
    assert int(kinds(robot.cmd("SIDE", 1), "A")[0][2]) == 0
    assert int(kinds(robot.cmd("SAVE"), "A")[0][2]) == 0
    robot.reset()                                              # power cycle: EEPROM stays
    frames = robot.cmd("MGET")
    for _ in range(8):
        if kinds(frames, "ME"):
            break
        frames += robot.raw("\n")
    rows = {int(f[1]): mm.Step.from_args(f[2:]) for f in kinds(frames, "M")}
    assert [rows[i + 1] for i in range(mm.MAX_STEPS)] == steps


def test_invalid_step_is_refused(robot):
    a = kinds(robot.cmd("MSET", 1, 1, 0, 99, 0, 0, 0, 255, 0, 0), "A")
    assert a and int(a[0][2]) != 0
    a = kinds(robot.cmd("MSET", 13, 1, 0, 0, 0, 0, 0, 255, 0, 0), "A")
    assert a and int(a[0][2]) != 0


def test_start_gives_telemetry_and_status(robot):
    robot.cmd("HELLO")
    a = kinds(robot.cmd("START"), "A")
    assert a and int(a[0][2]) == 0
    frames = []
    for _ in range(4):
        frames += robot.raw("\n")
    tele = kinds(frames, "T")
    assert tele
    t = proto.Telemetry.parse(tele[0])
    assert t is not None
    st = [proto.MissionStatus.parse(f) for f in kinds(frames, "S")]
    assert st and st[0] is not None


def test_pitch_settings_exist_and_cross_auto():
    assert BY_NAME["cross_min"].default == 0 and BY_NAME["cross_min"].lo == 0
    assert BY_NAME["pitch"].default == 20 and BY_NAME["line_w"].default == 38


def test_team_steps_and_fire_switches_round_trip(robot):
    s = mm.Step(on=3, ev=1, act=2, dir=1, opt=5)
    assert int(kinds(robot.cmd("MSET", *s.args(4)), "A")[0][2]) == 0
    frames = robot.cmd("MGET") + robot.raw("\n") + robot.raw("\n")
    rows = {int(f[1]): mm.Step.from_args(f[2:]) for f in kinds(frames, "M")}
    assert rows[4] == s
    for bad in (mm.Step(on=4), mm.Step(opt=8)):
        assert int(kinds(robot.cmd("MSET", *bad.args(1)), "A")[0][2]) != 0
    old_app = kinds(robot.cmd("MSET", 4, 1, 1, 2, 1, 0, 0, 255, 0, 0), "A")       # an older app sends no switches
    assert int(old_app[0][2]) == 0
    frames = robot.cmd("MGET") + robot.raw("\n") + robot.raw("\n")
    assert mm.Step.from_args(next(f for f in kinds(frames, "M") if f[1] == "4")[2:]).opt == mm.O_ALL


@pytest.mark.parametrize("count", [5, 8])
def test_sensor_order_is_the_same_in_app_and_robot(robot, count):
    """The robot must put input order[place] at that place, for many random orders."""
    robot.cmd("HELLO")
    robot.cmd("SET", "n_sens", count)
    rnd = random.Random(count)
    for _ in range(25):
        order = rnd.sample(range(count), count)
        robot.cmd("SET", sensors.order_name(count), sensors.encode(order))
        place = rnd.randrange(count)
        robot.raw(f"#raw {1 << (count - 1 - order[place])}\n")               # only this input reads black
        t = proto.Telemetry.parse(kinds(robot.raw("\n"), "T")[-1])
        assert t.mask == 1 << (count - 1 - place), (order, place)
        assert sensors.lit_inputs(t.mask, order) == {order[place]}
