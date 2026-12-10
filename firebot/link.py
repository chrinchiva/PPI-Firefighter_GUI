"""Serial link in its own thread: the GUI never waits for the robot.

Commands are sent one at a time and repeated until acknowledged (the Uno has only a
64-byte receive buffer).  STOP jumps the queue.  Results arrive in `events`.
"""
import queue
import random
import threading
import time
from collections import deque

import serial
from serial.tools import list_ports

from . import protocol as proto
from .params import PARAMS

BOOT_WAIT = 1.8          # opening the port resets an Uno
HEARTBEAT = 0.4
PING_PERIOD = 1.0
WIFI_PORT = "socket://192.168.4.1:2323"     # ESP8266 bridge (esp8266/FireBot_WiFi)


def available_ports():
    return [p.device for p in list_ports.comports()]


class RobotLink:
    def __init__(self):
        self.events = queue.Queue()
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._queue = deque()
        self._reset_stats()
        self.connected = False
        self.last_tele = None

    def _reset_stats(self):
        self.stats = dict(rx=0, bad=0, lost=0, retries=0, failed=0, hz=0.0, ping=0.0, age=0.0)

    # ---------------- public (GUI thread) ----------------
    def connect(self, port, baud=115200, boot_wait=BOOT_WAIT):
        self.disconnect()
        self._stop = threading.Event()
        self._queue.clear()
        self._reset_stats()
        self.last_tele = None
        self._thread = threading.Thread(target=self._run, args=(port, baud, boot_wait, self._stop), daemon=True)
        self._thread.start()

    def disconnect(self):
        if self._thread and self._thread.is_alive():
            self._stop.set()
            self._thread.join(2.0)
        self._thread = None
        self.connected = False

    def send(self, *parts, key=None, timeout=0.25, retries=5):
        """Queue a command. A waiting command with the same key is replaced (no slider lag)."""
        if not self.connected:
            return False
        item = dict(parts=[str(p) for p in parts], key=key, timeout=timeout, retries=retries, urgent=False)
        with self._lock:
            if key is not None:
                for n, old in enumerate(self._queue):
                    if old["key"] == key:
                        self._queue[n] = item
                        return True
            self._queue.append(item)
        return True

    def stop_robot(self):
        if not self.connected:
            return False
        with self._lock:
            settings = [it for it in self._queue if it["parts"][0] == "SET"]   # keep setting changes
            self._queue.clear()
            self._queue.extend(settings)
            self._queue.appendleft(dict(parts=["STOP"], key="stop", timeout=0.15, retries=15, urgent=True))
        return True

    def has_queued(self, key):
        with self._lock:
            return any(item["key"] == key for item in self._queue)

    def set_param(self, name, value):
        return self.send("SET", name, f"{value:.3f}".rstrip("0").rstrip("."), key="p:" + name)

    # ---------------- worker thread ----------------
    def _emit(self, *event):
        self.events.put(event)

    def _write(self, port, cmd_id, parts):
        data = proto.encode(cmd_id, parts)
        port.write(data)
        if parts[0] not in ("HB", "PING"):
            self._emit("line", "TX", data.decode().strip())

    def _run(self, name, baud, boot_wait, stop):
        try:
            # serial_for_url opens normal COM ports and also socket://host:port (Wi-Fi)
            port = serial.serial_for_url(name, baudrate=baud, timeout=0.004, write_timeout=0.5)
        except (serial.SerialException, OSError, ValueError) as exc:
            self._emit("status", "disconnected", f"Cannot open {name}: {exc}")
            return
        self._emit("status", "connecting", f"{name} opened, waiting for the robot...")
        try:
            self._session(port, boot_wait, stop)
        except (serial.SerialException, OSError) as exc:
            self._emit("status", "disconnected", f"Connection lost: {exc}")
        else:
            self._emit("status", "disconnected", "Disconnected")
        finally:
            self.connected = False
            try:
                port.close()
            except (serial.SerialException, OSError):
                pass

    def _session(self, port, boot_wait, stop):
        buf = bytearray()
        next_id = random.randint(100, 30000)
        pending = None
        start = time.monotonic()
        hello_at = start + boot_wait
        hello_tries = 0
        last_hb = last_ping = last_rx_tele = start
        tele_times = deque()
        last_seq = None

        while not stop.is_set():
            # a network port cannot report how many bytes wait, so read a block with the short timeout
            data = port.read(512 if "://" in (port.port or "") else port.in_waiting or 1)
            now = time.monotonic()
            if data:
                buf += data
                if len(buf) > 4096:
                    del buf[:-512]
            while b"\n" in buf:
                raw, _, rest = bytes(buf).partition(b"\n")
                buf = bytearray(rest)
                line = raw.decode("ascii", "replace").strip()
                if not line:
                    continue
                self.stats["rx"] += 1
                start_at = line.rfind("$")
                if start_at < 0:
                    self._emit("line", "RX", line)      # human readable text
                    continue
                fields = proto.decode(line[start_at:])
                if fields is None:
                    if self.connected:
                        self.stats["bad"] += 1
                    continue
                kind = fields[0]
                if kind == "T":
                    t = proto.Telemetry.parse(fields)
                    if t is None:
                        self.stats["bad"] += 1
                        continue
                    if last_seq is not None:
                        gap = (t.seq - last_seq - 1) & 0xFFFF
                        if gap < 1000:
                            self.stats["lost"] += gap
                    last_seq = t.seq
                    last_rx_tele = now
                    tele_times.append(now)
                    self.last_tele = t
                    self._emit("tele", t, line)
                    continue
                self._emit("line", "RX", line)
                try:
                    if kind == "I":
                        if not self.connected:
                            self.connected = True
                            last_rx_tele = now
                            self._emit("status", "connected", f"{fields[1]} firmware {fields[2]}")
                            self._emit("info", fields[2], int(fields[3]))
                        self.send("GET", key="get", timeout=1.0)    # also after a robot reset
                        self.send("MGET", key="mget", timeout=1.0)  # the mission table
                    elif kind == "S":
                        status = proto.MissionStatus.parse(fields)
                        if status:
                            self._emit("mission", status)
                    elif kind == "M":
                        self._emit("mstep", [int(v) for v in fields[1:]])
                    elif kind == "ME":
                        self._emit("msteps_done", int(fields[1]))
                    elif kind == "P":
                        self._emit("param", fields[2], float(fields[3]))
                    elif kind == "E":
                        self._emit("params_done", int(fields[1]))
                    elif kind == "A":
                        cid, code = int(fields[1]), int(fields[2])
                        if len(fields) >= 5:
                            idx = int(fields[3])
                            if 0 <= idx < len(PARAMS):
                                self._emit("param", PARAMS[idx].name, float(fields[4]))
                        if pending and cid == pending["id"]:
                            if pending["parts"][0] == "PING":
                                self.stats["ping"] = (now - pending["sent"]) * 1000
                            else:
                                self._emit("ack", pending["parts"], code)
                            pending = None
                except (IndexError, ValueError):
                    self.stats["bad"] += 1

            if not self.connected:
                if now >= hello_at:
                    if hello_tries >= 10:
                        self._emit("status", "connecting", "No reply. Is the FireBot firmware uploaded? Close Serial Monitor.")
                        hello_tries = 0
                    next_id = next_id % 60000 + 1
                    self._write(port, next_id, ["HELLO"])
                    hello_tries += 1
                    hello_at = now + 0.6
                continue

            # robot was reset (it went back to text mode) -> say hello again
            if now - last_rx_tele > 2.5 and (pending is None or pending["parts"][0] != "SAVE"):
                next_id = next_id % 60000 + 1
                self._write(port, next_id, ["HELLO"])
                self._write(port, 0, ["HB"])
                self._emit("status", "connected", "No telemetry - re-synchronising")
                last_rx_tele = now
                last_seq = None

            with self._lock:
                urgent = bool(self._queue) and self._queue[0]["urgent"]
                if urgent or (pending is None and self._queue):
                    pending = self._queue.popleft()
                    next_id = next_id % 60000 + 1
                    pending.update(id=next_id, sent=0.0, tries=0)
            if pending is None and now - last_ping >= PING_PERIOD:
                last_ping = now
                next_id = next_id % 60000 + 1
                pending = dict(parts=["PING"], key=None, timeout=0.5, retries=0, urgent=False,
                               id=next_id, sent=0.0, tries=0)
            if pending and now - pending["sent"] >= pending["timeout"]:
                if pending["tries"] > pending["retries"]:
                    if pending["parts"][0] != "PING":
                        self.stats["failed"] += 1
                        self._emit("fail", pending["parts"])
                    pending = None
                else:
                    if pending["tries"]:
                        self.stats["retries"] += 1
                    pending["tries"] += 1
                    pending["sent"] = now
                    self._write(port, pending["id"], pending["parts"])
            if now - last_hb >= HEARTBEAT and (pending is None or pending["parts"][0] != "SAVE"):
                last_hb = now
                self._write(port, 0, ["HB"])

            while tele_times and now - tele_times[0] > 2.0:
                tele_times.popleft()
            self.stats["hz"] = len(tele_times) / 2.0
            self.stats["age"] = now - tele_times[-1] if tele_times else 9.9

        # leaving: stop anything this PC started, then give the Serial Monitor its text back
        t = self.last_tele
        if self.connected and t and (t.state == 10 or t.flags & proto.F_REMOTE):
            port.write(proto.encode(60001, ["STOP"]))
            time.sleep(0.05)
        if self.connected:
            port.write(proto.encode(60002, ["BYE"]))
            port.flush()
