"""The Mission tab: choose the side (BLUE / RED), edit the line-count table, skip steps, jump, watch the status."""
import json
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import mission_model as mm
from . import protocol as proto
from .kwidgets import KLabel
from .ui import FONT_B, button, check_row, switch_row
from .widgets import BG, BLUE, CARD, CYAN, DIM, GREEN, GRID, ORANGE, RED, TEXT, YELLOW

ALT_NONE_TEXT = "-"
HEAD = ["#", "ON", "LINE", "ACTION", "DIR", "ADV ms", "WAIT ms", "IF FIRE OUT", "ALT DIR", "GO TO"]


class MissionTab:
    def __init__(self, app, tab):
        self.app = app
        self.rows = []
        self.m_steps = 7
        self.side_var = ctk.IntVar(value=0)
        self.fd_var = ctk.IntVar(value=0)
        self.fs_var = ctk.IntVar(value=0)
        self.start_var = ctk.StringVar(value="1")
        self.msteps_var = ctk.StringVar(value="7")
        self._build(tab)
        self.load_steps(mm.default_steps(), 7)

    # ---------------- layout ----------------
    def _build(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)
        top = ctk.CTkFrame(tab, fg_color=CARD)
        top.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        KLabel(top, text="SIDE", text_color=CYAN, font=FONT_B).pack(side="left", padx=(10, 6))
        self.btn_blue = button(top, "BLUE  (Team A)", BLUE, lambda: self.set_side(0), width=140)
        self.btn_blue.pack(side="left", padx=3, pady=6)
        self.btn_red = button(top, "RED  (Team B, mirror)", RED, lambda: self.set_side(1), width=170)
        self.btn_red.pack(side="left", padx=3)
        KLabel(top, text="Start at count", anchor="w").pack(side="left", padx=(16, 4))
        ctk.CTkOptionMenu(top, values=[str(i) for i in range(1, mm.MAX_STEPS + 1)], variable=self.start_var, width=62,
                          command=lambda v: self.app.set_value("start_step", int(v))).pack(side="left")
        check_row(top, "robot already on fire line", self.fd_var,
                  lambda: self.app.set_value("start_fd", self.fd_var.get())).pack(side="left", padx=(12, 0))
        check_row(top, "skip rest after a fire is out (ALT)", self.fs_var,
                  lambda: self.app.set_value("fire_skip", self.fs_var.get())).pack(side="left", padx=(12, 0))
        self.side_label = KLabel(top, text="", anchor="w", font=FONT_B)
        self.side_label.pack(side="right", padx=10)

        self.status = KLabel(tab, text="Not connected.", anchor="w", font=FONT_B, text_color=YELLOW)
        self.status.grid(row=1, column=0, sticky="ew", padx=10)

        body = ctk.CTkScrollableFrame(tab, fg_color=CARD)
        body.grid(row=2, column=0, sticky="nsew", padx=4, pady=4)
        for c, h in enumerate(HEAD):
            KLabel(body, text=h, text_color=CYAN, font=FONT_B).grid(row=0, column=c, padx=3, pady=2)
        for i in range(mm.MAX_STEPS):
            self.rows.append(self._row(body, i))
        self.desc = ctk.CTkTextbox(tab, height=150, fg_color=BG, font=("Consolas", 12), wrap="word")
        self.desc.grid(row=3, column=0, sticky="ew", padx=4, pady=(0, 4))
        self.desc.configure(state="disabled")

        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=4, column=0, sticky="ew", padx=4, pady=(0, 4))
        KLabel(bar, text="Steps used", anchor="w").pack(side="left", padx=(6, 4))
        ctk.CTkOptionMenu(bar, values=[str(i) for i in range(1, mm.MAX_STEPS + 1)], variable=self.msteps_var, width=62,
                          command=self._msteps_changed).pack(side="left")
        ctk.CTkOptionMenu(bar, values=mm.PRESETS, width=190, command=self.preset).pack(side="left", padx=8)
        for text, color, cmd in (("Send table", GREEN, self.send_table), ("Read table", GRID, self.read_table),
                                 ("Default table", GRID, self.defaults), ("Save file", GRID, self.save_file),
                                 ("Load file", GRID, self.load_file)):
            button(bar, text, color, cmd, width=100).pack(side="left", padx=2)
        button(bar, "SKIP this step", ORANGE, self.skip, width=120).pack(side="right", padx=2)
        button(bar, "JUMP to start count", YELLOW, self.jump, width=150).pack(side="right", padx=2)

    def _row(self, body, i):
        r = i + 1
        w = {}
        KLabel(body, text=str(i + 1), font=FONT_B).grid(row=r, column=0, padx=3)
        w["on"] = ctk.IntVar(value=1)
        ctk.CTkSwitch(body, text="", width=40, variable=w["on"], progress_color=GREEN,
                      command=self.refresh_text).grid(row=r, column=1, padx=3)
        w["ev"] = ctk.StringVar()
        w["act"] = ctk.StringVar()
        w["dir"] = ctk.StringVar()
        w["alt_act"] = ctk.StringVar()
        w["alt_dir"] = ctk.StringVar()
        w["adv"] = ctk.StringVar(value="0")
        w["wait"] = ctk.StringVar(value="0")
        w["alt_next"] = ctk.StringVar(value="0")
        for col, key, values, width in ((2, "ev", mm.EVENTS, 80), (3, "act", mm.ACTIONS, 80), (4, "dir", mm.DIRS, 84),
                                        (7, "alt_act", [ALT_NONE_TEXT] + mm.ACTIONS, 80), (8, "alt_dir", mm.DIRS, 84)):
            ctk.CTkOptionMenu(body, values=values, variable=w[key], width=width,
                              command=lambda _v: self.refresh_text()).grid(row=r, column=col, padx=3, pady=1)
        for col, key in ((5, "adv"), (6, "wait"), (9, "alt_next")):
            e = ctk.CTkEntry(body, textvariable=w[key], width=62, justify="center")
            e.grid(row=r, column=col, padx=3)
            e.bind("<KeyRelease>", lambda _e: self.refresh_text())
        return w

    # ---------------- table <-> widgets ----------------
    def load_steps(self, steps, m_steps):
        for w, s in zip(self.rows, steps):
            w["on"].set(s.on)
            w["ev"].set(mm.EVENTS[s.ev])
            w["act"].set(mm.ACTIONS[s.act])
            w["dir"].set(mm.DIRS[s.dir])
            w["adv"].set(str(s.adv))
            w["wait"].set(str(s.wait))
            w["alt_act"].set(ALT_NONE_TEXT if s.alt_act == mm.ALT_NONE else mm.ACTIONS[s.alt_act])
            w["alt_dir"].set(mm.DIRS[s.alt_dir])
            w["alt_next"].set(str(s.alt_next))
        self.m_steps = m_steps
        self.msteps_var.set(str(m_steps))
        self.refresh_text()

    @staticmethod
    def _num(text, hi):
        try:
            return max(0, min(hi, int(float(text))))
        except ValueError:
            return 0

    def steps(self):
        out = []
        for w in self.rows:
            alt = w["alt_act"].get()
            out.append(mm.Step(on=w["on"].get(), ev=mm.EVENTS.index(w["ev"].get()), act=mm.ACTIONS.index(w["act"].get()),
                               dir=mm.DIRS.index(w["dir"].get()), adv=self._num(w["adv"].get(), 5000),
                               wait=self._num(w["wait"].get(), 20000),
                               alt_act=mm.ALT_NONE if alt == ALT_NONE_TEXT else mm.ACTIONS.index(alt),
                               alt_dir=mm.DIRS.index(w["alt_dir"].get()),
                               alt_next=self._num(w["alt_next"].get(), mm.MAX_STEPS)))
        return out

    def refresh_text(self):
        side = self.side_var.get()
        steps = self.steps()
        lines = [mm.describe(s, i + 1, side) for i, s in enumerate(steps[:self.m_steps])]
        lines.append("")
        lines.append(f"After count {self.m_steps} the mission is finished.  Lines with the switch OFF are counted but the robot drives straight.")
        self.desc.configure(state="normal")
        self.desc.delete("1.0", "end")
        self.desc.insert("end", "\n".join(lines))
        self.desc.configure(state="disabled")
        self.side_label.configure(text=("RED side: LEFT/RIGHT are mirrored" if side else "BLUE side: table as written"),
                                  text_color=RED if side else BLUE)

    def _msteps_changed(self, value):
        self.m_steps = int(value)
        self.app.set_value("m_steps", self.m_steps)
        self.refresh_text()

    # ---------------- actions ----------------
    def set_side(self, side):
        self.side_var.set(side)
        self.app.set_value("side", side)
        self.app.command("SIDE", side)
        self.refresh_text()

    def preset(self, name):
        steps, m = mm.preset_steps(name)
        self.load_steps(steps, m)
        self.app.set_value("m_steps", m)
        self.app.say(f"Preset '{name}' loaded - press 'Send table' to upload it to the robot.", YELLOW)

    def defaults(self):
        self.load_steps(mm.default_steps(), 7)
        self.app.set_value("m_steps", 7)
        self.app.command("MDEF")

    def send_table(self):
        steps = self.steps()
        bad = [i + 1 for i, s in enumerate(steps) if not s.valid()]
        if bad:
            return self.app.say(f"Step {bad[0]} is not valid.", RED)
        if not self.app.link.connected:
            return self.app.say("Not connected.", RED)
        for i, s in enumerate(steps):
            self.app.command("MSET", *s.args(i + 1), key=f"m:{i}")
        self.app.set_value("m_steps", self.m_steps)
        self.app.say("Mission table sent. Press 'Save to robot EEPROM' to keep it after power off.", GREEN)

    def read_table(self):
        self.app.command("MGET", key="mget", timeout=1.0)

    def skip(self):
        self.app.command("SKIP")

    def jump(self):
        n = int(self.start_var.get())
        if messagebox.askokcancel("Jump", f"Continue the mission as if {n - 1} line(s) were already counted?\n"
                                          f"(Use after a manual reset of the robot on the field.)"):
            self.app.command("JUMP", n, self.fd_var.get())

    def save_file(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Mission", "*.json")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(mm.to_json(self.steps(), self.m_steps), f, indent=1)

    def load_file(self):
        path = filedialog.askopenfilename(filetypes=[("Mission", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                steps, m = mm.from_json(json.load(f))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return self.app.say(f"Cannot read mission file: {exc}", RED)
        self.load_steps(steps, m)

    # ---------------- events from the robot ----------------
    def on_step(self, values):
        if len(values) != 10:
            return
        idx = values[0]
        if 1 <= idx <= mm.MAX_STEPS:
            self.load_one(idx - 1, mm.Step.from_args(values[1:]))

    def load_one(self, i, s):
        keep = self.m_steps
        tmp = self.steps()
        tmp[i] = s
        self.load_steps(tmp, keep)

    def on_params(self):
        v = self.app.values
        self.side_var.set(int(v["side"]))
        self.fd_var.set(int(v["start_fd"]))
        self.fs_var.set(int(v["fire_skip"]))
        self.start_var.set(str(int(v["start_step"])))
        self.m_steps = int(v["m_steps"])
        self.msteps_var.set(str(self.m_steps))
        self.refresh_text()

    def on_status(self, st):
        side = "RED" if st.side else "BLUE"
        nxt = st.step if st.step <= st.m_steps else "-"
        self.status.configure(text=f"{side}   count {st.count}   waiting for step {nxt}   phase: {st.phase_name}"
                                   f"   ignored lines: {st.ignored}   last line: {proto.LAST_EVENT[st.lastev] if 0 <= st.lastev < 3 else st.lastev}",
                              text_color=GREEN)
