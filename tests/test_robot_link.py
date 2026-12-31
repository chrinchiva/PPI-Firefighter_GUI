"""The real window connected to the real STM32 robot code (firmware/sim) on a simulated field, over a network socket."""
import socket
import subprocess
import threading
import time

import pytest

from firebot import checks
from firebot import mission_model as mm
from firebot import sensors
from tests.conftest import build_sim
from tests.test_gui import make_app
from tests.test_gui import pytestmark as needs_display

pytestmark = needs_display


class SimRobot:
    """Runs the simulator and serves its serial port as socket://127.0.0.1:port."""

    def __init__(self, exe):
        self.p = subprocess.Popen([str(exe), "--stdio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.url = f"socket://127.0.0.1:{self.srv.getsockname()[1]}"
        self.todo, self.at, self.pause, self.stop = [], None, 0.05, False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _line(self, data):
        self.p.stdin.write(data)
        self.p.stdin.flush()
        out = b""
        while True:
            line = self.p.stdout.readline()
            if line.startswith(b"#done") or not line:
                return out
            if line.startswith(b"#at"):
                self.at = [int(x) for x in line.split()[1:]]
            else:
                out += line

    def _run(self):
        con, _ = self.srv.accept()
        con.settimeout(0.001)
        buf = b""
        while not self.stop:
            try:
                data = con.recv(4096)
                if not data:
                    return
                buf += data
            except TimeoutError:
                pass
            except OSError:
                return
            out = b""
            while self.todo:
                out += self._line(self.todo.pop(0).encode() + b"\n")
            whole, sep, buf = buf.rpartition(b"\n")
            out += self._line(whole.replace(b"\n", b"\r") + b"\n")           # 0.2 s of robot time
            try:
                con.settimeout(1)
                con.sendall(out)
                con.settimeout(0.001)
            except OSError:
                return
            time.sleep(self.pause)

    def do(self, text):
        self.todo.append(text)

    def close(self):
        self.stop = True
        self.thread.join(3)
        self.p.kill()
        self.p.wait(5)
        self.srv.close()


def wait(app, condition, seconds=20, what=""):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        if condition():
            return
        time.sleep(0.005)
    raise AssertionError("timeout: " + (what or str(condition)) + " / " + app.message.cget("text"))


def state(app, key):
    return next(c.state for c in checks.run(app.mission.situation()) if c.key == key)


def idle(app):
    return not app.link._queue


@pytest.mark.parametrize("count,pitch,wires,side", [(5, 20, "35142", 0), (8, 14, "41827365", 1)])
def test_whole_match_day(count, pitch, wires, side, tmp_path):
    """Beginner story: connect, find the crossed sensor order, send the plan, save, check list green, drive the mission."""
    robot = SimRobot(build_sim("stm32", tmp_path))
    app, _ = make_app("en")
    mt = app.mission
    try:
        app.tabs.set("Mission")
        assert state(app, "link") == checks.BAD
        robot.do(f"#place {side} 1 1 {count} {pitch} {wires}")
        app.link.connect(robot.url)
        wait(app, lambda: len(mt.robot_steps) == mm.MAX_STEPS and mt.new_firmware() and "order8" in app.robot_params, what="read")
        mt.show_view("SENSORS")
        mt.sensors_view.set_count(count)
        app.set_value("pitch", pitch)
        wait(app, lambda: idle(app), what="settings sent")

        # slide a black card from right to left; the robot has the wires in the wrong places
        real = [int(c) - 1 for c in wires]
        robot.do("#raw 0")
        wait(app, lambda: app.tele and app.tele.mask == 0, what="white floor")
        mt.sensors_view.learn()
        wait(app, lambda: mt.sensors_view.learner.ready, what="white seen")
        raw = 0
        for place in range(count):
            raw |= 1 << (count - 1 - real[place])
            robot.do(f"#raw {raw}")
            n = place + 1
            wait(app, lambda: mt.sensors_view.learner is None or len(mt.sensors_view.learner.order) >= n, what=f"S{n}")
        assert mt.sensors_view.order == real
        assert app.values[sensors.order_name(count)] == sensors.encode(real)

        mt.set_side(side)
        robot.do("#raw 0")
        robot.do(f"#place {side} 1 1 {count} {pitch} {wires}")
        mt.show_view("STEPS")
        mt.preset("Both fires (default)")
        mt.send_table()
        wait(app, lambda: idle(app) and state(app, "sent") == checks.OK, what="table in robot")
        assert state(app, "saved") == checks.WARN
        app.command("SAVE", timeout=1.0)
        wait(app, lambda: not mt.unsaved, what="saved")
        bad = [c for c in checks.run(mt.situation()) if c.state != checks.OK]
        assert not bad, bad
        mt.show_view("CHECK")
        assert mt.check_view.big.cget("text").startswith("READY")

        mt.show_view("STEPS")
        robot.pause = 0.02
        app.start_mission()
        seen, show = set(), mt.on_tele

        def every_frame(t):                               # not the screen: a busy PC may skip pictures, not messages
            show(t)
            seen.add(mt.count)
        mt.on_tele = every_frame

        def finished():
            return app.tele.state_name in ("COMPLETE", "ERROR")
        wait(app, finished, 60, "mission")
        assert app.tele.state_name == "COMPLETE" and app.tele.error_name == "NONE"
        assert mt.count == 7 and seen == set(range(8))
        robot.do("#where")
        wait(app, lambda: robot.at, what="position")
        x, y, fire1, fire2 = robot.at
        assert (fire1, fire2) == (0, 0) and abs(x - (3500 if side else 500)) < 300 and 100 < y < 700
        assert all(c["state"].cget("text") == "done" for c in mt.steps_view.cards[:7])
    finally:
        app.link.disconnect()
        app.destroy()
        robot.close()
