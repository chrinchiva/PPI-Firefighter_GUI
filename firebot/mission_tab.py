"""The Mission tab: choose the side (BLUE / RED), edit the line-count table, skip steps, jump, watch the status."""
import json
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import ImageTk

from . import checks
from . import field_model as fm
from . import mission_model as mm
from . import protocol as proto
from .kwidgets import KLabel
from .mission_views import CheckView, SensorsView, StepsView
from .ui import FONT_B, button, check_row, switch_row
from .widgets import BG, BLUE, CARD, CYAN, DIM, GREEN, GRID, ORANGE, RED, TEXT, YELLOW, canvas

ALT_NONE_TEXT = "-"
HEAD = ["#", "BLUE  RED", "LINE", "ACTION", "DIR", "ADV ms", "WAIT ms", "IF FIRE OUT", "ALT DIR", "GO TO"]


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
        self.next_step = 0                   # the count the robot is waiting for (yellow in the field picture)
        self._field_job = self._field_photo = self._field_key = None
        self.field = self._saved_field()
        self.view = ""
        self.count = 0                       # lines counted in this run
        self.driving = False
        self.robot_steps = {}                # the table as the robot has it (read back or confirmed)
        self.unsaved = False                 # something was sent but not saved in the robot
        self.seen_black = self.seen_white = 0
        self._build(tab)
        self.load_steps(mm.default_steps(), 7)
        self.show_view("STEPS")
        self._check_loop()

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

        line = ctk.CTkFrame(tab, fg_color="transparent")
        line.grid(row=1, column=0, sticky="ew", padx=10)
        self.view_btns = {}
        for key, text in (("SENSORS", "1 SENSORS"), ("STEPS", "2 STEPS"), ("FIELD", "3 FIELD"), ("CHECK", "4 CHECK"),
                          ("TABLE", "Expert table")):
            b = self.view_btns[key] = button(line, text, GRID, lambda k=key: self.show_view(k), width=100, height=30)
            b.pack(side="left", padx=(0, 4))
        self.status = KLabel(line, text="Not connected.", anchor="w", font=FONT_B, text_color=YELLOW)
        self.status.pack(side="left", fill="x", expand=True, padx=(8, 0))

        self.table_box = body = ctk.CTkScrollableFrame(tab, fg_color=CARD)
        for c, h in enumerate(HEAD):
            KLabel(body, text=h, text_color=CYAN, font=FONT_B).grid(row=0, column=c, padx=3, pady=2)
        for i in range(mm.MAX_STEPS):
            self.rows.append(self._row(body, i))
        self.desc = ctk.CTkTextbox(tab, height=150, fg_color=BG, font=("Consolas", 12), wrap="word")
        self.desc.configure(state="disabled")
        self._build_field(tab)
        self.sensors_view = SensorsView(tab, self.app)
        self.steps_view = StepsView(tab, self)
        self.check_view = CheckView(tab, self)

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

    # ---------------- the field picture ----------------
    def _saved_field(self):
        s = self.app.settings
        try:
            return fm.Field(s.get("field_width"), s.get("field_length"))
        except ValueError:                                    # settings.json was edited by hand
            return fm.Field(4.8, 3.6)

    def _build_field(self, tab):
        self.field_box = ctk.CTkFrame(tab, fg_color=CARD)     # shown in place of the table by toggle_view
        bar = ctk.CTkFrame(self.field_box, fg_color="transparent")
        bar.pack(fill="x", padx=6, pady=(6, 2))
        KLabel(bar, text="FIELD SIZE", text_color=CYAN, font=FONT_B).pack(side="left", padx=(4, 8))
        self.layout_var = ctk.StringVar()
        ctk.CTkOptionMenu(bar, values=list(fm.LAYOUTS), variable=self.layout_var, width=260,
                          command=self._layout_picked).pack(side="left")
        self.width_var, self.length_var = ctk.StringVar(), ctk.StringVar()
        for text, var in (("Width m (both lanes)", self.width_var), ("Length m", self.length_var)):
            KLabel(bar, text=text).pack(side="left", padx=(14, 4))
            e = ctk.CTkEntry(bar, textvariable=var, width=62, justify="center")
            e.pack(side="left")
            e.bind("<Return>", lambda _e: self.apply_field())
        button(bar, "Redraw", GREEN, self.apply_field, width=90, height=28).pack(side="left", padx=8)
        button(bar, "Save picture", GRID, self.save_picture, width=110, height=28).pack(side="left")
        self.field_note = KLabel(self.field_box, text="", anchor="w", text_color=DIM)
        self.field_note.pack(fill="x", padx=12)
        self.field_canvas = canvas(self.field_box, width=400, height=300)
        self.field_canvas.pack(fill="both", expand=True, padx=6, pady=(2, 6))
        self.field_canvas.bind("<Configure>", lambda _e: self._queue_field())
        self._show_size()

    def _show_size(self):
        self.width_var.set(f"{self.field.width:g}")
        self.length_var.set(f"{self.field.length:g}")
        self.layout_var.set(fm.layout_name(self.field.width, self.field.length))

    # ---------------- which screen is shown ----------------
    def show_view(self, name):
        """SENSORS, STEPS, FIELD, CHECK or TABLE."""
        for w in (self.table_box, self.desc, self.field_box, self.sensors_view, self.steps_view, self.check_view):
            w.grid_forget()
        self.view = name
        for key, b in self.view_btns.items():
            on = key == name
            b.configure(fg_color=CYAN if on else GRID, text_color=BG if on else "white")
        if name == "TABLE":
            self.table_box.grid(row=2, column=0, sticky="nsew", padx=4, pady=4)
            self.desc.grid(row=3, column=0, sticky="ew", padx=4, pady=(0, 4))
            return
        box = {"SENSORS": self.sensors_view, "STEPS": self.steps_view, "FIELD": self.field_box, "CHECK": self.check_view}[name]
        box.grid(row=2, column=0, rowspan=2, sticky="nsew", padx=4, pady=4)
        if name == "SENSORS":
            self.sensors_view.sync()
        elif name == "STEPS":
            self.steps_view.sync()
        elif name == "FIELD":
            self._queue_field()
        else:
            self.check_view.refresh()

    def _layout_picked(self, name):
        width, length = fm.LAYOUTS[name][:2]
        self.width_var.set(f"{width:g}")
        self.length_var.set(f"{length:g}")
        self.apply_field()

    def apply_field(self):
        """Take the typed size, remember it on this PC and draw the field again."""
        try:
            self.field = fm.Field(self.width_var.get(), self.length_var.get())
        except ValueError as exc:
            return self.app.say(str(exc), RED)
        self.app.settings.set(field_width=self.field.width, field_length=self.field.length)
        self._show_size()
        self._queue_field()

    def _queue_field(self):
        """Draw once when things are quiet (resizing and typing send many events)."""
        if not self.field_box.winfo_manager():
            return
        if self._field_job:
            self.field_canvas.after_cancel(self._field_job)
        self._field_job = self.field_canvas.after(60, self.draw_field)

    def draw_field(self):
        self._field_job = None
        size = (self.field_canvas.winfo_width(), self.field_canvas.winfo_height())
        if size[0] < 100 or size[1] < 100:
            return
        side = self.side_var.get()
        plans = [fm.walk(self.steps(), self.m_steps, k) for k in (0, 1)]
        counts, complete = (plans[0].counts, plans[1].counts), plans[side].complete
        key = (size, self.field.width, self.field.length, str(counts), side, self.next_step)
        if key == self._field_key:
            return
        self._field_key = key
        self._field_photo = ImageTk.PhotoImage(fm.render(self.field, size, counts, side, self.next_step),
                                               master=self.field_canvas)
        self.field_canvas.delete("all")
        self.field_canvas.create_image(size[0] // 2, size[1] // 2, image=self._field_photo)
        if complete:
            self.field_note.configure(text="Numbers = line counts of the mission table. Yellow = the line the robot is waiting for.",
                                      text_color=DIM)
        else:
            self.field_note.configure(text="This plan does not reach the water stop. Open 2 STEPS: it says at which count it goes wrong.",
                                      text_color=ORANGE)

    def save_picture(self):
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("Picture", "*.png")],
                                            initialfile=f"field_{self.field.width:g}x{self.field.length:g}m.png")
        if not path:
            return
        scale = 1600 / max(self.field.width, self.field.length)
        size = (self.field.width * scale + 160, self.field.length * scale + 200)
        try:
            fm.render(self.field, size, tuple(fm.route(self.steps(), self.m_steps, k)[0] for k in (0, 1))).save(path)
        except (OSError, ValueError) as exc:
            return self.app.say(f"Cannot write file: {exc}", RED)
        self.app.say(f"Saved {path}", GREEN)

    def _row(self, body, i):
        r = i + 1
        w = {}
        KLabel(body, text=str(i + 1), font=FONT_B).grid(row=r, column=0, padx=3)
        w["on"] = ctk.IntVar(value=1)                # 0 nobody, 1 both teams, 2 BLUE only, 3 RED only
        w["opt"] = ctk.IntVar(value=mm.O_ALL)        # switches of a FIRE step (shown in 2 STEPS)
        for key in ("blue", "red", "o1", "o2", "o4"):
            w[key] = ctk.IntVar(value=1)
        w["on"].trace_add("write", lambda *_: (w["blue"].set(int(w["on"].get() in (1, 2))), w["red"].set(int(w["on"].get() in (1, 3)))))
        w["opt"].trace_add("write", lambda *_: [w[f"o{b}"].set(int(bool(w["opt"].get() & b))) for b in (1, 2, 4)])
        teams = ctk.CTkFrame(body, fg_color="transparent")
        teams.grid(row=r, column=1, padx=3)
        for key, color in (("blue", BLUE), ("red", RED)):
            ctk.CTkCheckBox(teams, text="", width=28, variable=w[key], fg_color=color,
                            command=lambda: self.team_clicked(i)).pack(side="left")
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
            w["opt"].set(s.opt)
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
                               alt_next=self._num(w["alt_next"].get(), mm.MAX_STEPS), opt=w["opt"].get()))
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
        self._queue_field()
        if self.view == "STEPS":
            self.steps_view.sync()

    def _msteps_changed(self, value):
        self.set_count(int(value))

    def set_count(self, n):
        """How many steps of the table are used."""
        self.m_steps = max(1, min(mm.MAX_STEPS, n))
        self.msteps_var.set(str(self.m_steps))
        self.app.set_value("m_steps", self.m_steps)
        self.refresh_text()

    def team_clicked(self, i):
        w = self.rows[i]
        w["on"].set({(1, 1): mm.BOTH, (1, 0): mm.ONLY_BLUE, (0, 1): mm.ONLY_RED}.get((w["blue"].get(), w["red"].get()), mm.OFF))
        self.refresh_text()

    def option_clicked(self, i):
        w = self.rows[i]
        w["opt"].set(sum(b for b in (1, 2, 4) if w[f"o{b}"].get()))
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
        if not self.new_firmware() and not all(mm.works_on_old_firmware(s) for s in steps[:self.m_steps]):
            return self.app.say("Team-only steps and fire switches need the new firmware (2.1). Upload it to the robot first.", RED)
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
        if len(values) not in (10, 11):                       # firmware 2.0 does not send the fire switches
            return
        idx = values[0]
        if 1 <= idx <= mm.MAX_STEPS:
            self.robot_steps[idx] = mm.Step.from_args(values[1:])
            self.load_one(idx - 1, self.robot_steps[idx])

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
        self.sensors_view.sync()

    def new_firmware(self):
        return "order5" in self.app.robot_params

    def on_ack(self, parts):
        """The robot accepted a command."""
        name = parts[0]
        if name == "MSET":
            self.robot_steps[int(parts[1])] = mm.Step.from_args(parts[2:])
        if name in ("SET", "MSET", "MDEF", "DEF", "SIDE", "JUMP"):
            self.unsaved = True
        elif name == "SAVE":
            self.unsaved = False
        if name == "DEF":
            self.read_table()

    def on_disconnect(self):
        self.robot_steps.clear()
        self.unsaved = self.driving = False
        self.seen_black = self.seen_white = self.count = self.next_step = 0
        self.sensors_view.stop_learning()
        self.sensors_view.idle_text()
        self.sensors_view.draw()
        self.steps_view.live()
        self.status.configure(text="Not connected.", text_color=YELLOW)

    def on_setting(self, name):
        """A setting changed, from any tab or from the robot."""
        if name == "n_sens":
            self.seen_black = self.seen_white = 0
        if name in ("n_sens", "order5", "order8", "sens_rev"):
            self.sensors_view.sync()

    def on_tele(self, t):
        """Every telemetry frame (20 per second)."""
        self.seen_black |= t.mask
        self.seen_white |= ~t.mask
        self.sensors_view.feed(t)
        if self.view == "SENSORS":
            self.sensors_view.draw()

    def situation(self):
        app, t = self.app, self.app.tele
        return checks.Situation(
            connected=app.link.connected, read=bool(app.robot_params), new_firmware=self.new_firmware(), values=app.values,
            steps=self.steps(), m_steps=self.m_steps, robot_steps=dict(self.robot_steps), seen_black=self.seen_black,
            seen_white=self.seen_white, flame=bool(t.flags & proto.F_FLAME) if t else None,
            error=t.error_name if t and t.error else "", unsaved=self.unsaved)

    def _check_loop(self):
        try:
            if self.view == "CHECK" and self.check_view.winfo_ismapped():
                self.check_view.refresh()
        finally:
            self.check_view.after(500, self._check_loop)

    def on_status(self, st):
        side = "RED" if st.side else "BLUE"
        nxt = st.step if st.step <= st.m_steps else "-"
        driving = st.phase_name not in ("WAIT", "DONE", "ERROR", "TEST", "NO FIRE FOUND")
        if (self.next_step, self.count, self.driving) != (st.step, st.count, driving):
            self.next_step, self.count, self.driving = st.step, st.count, driving
            self._queue_field()
            if self.view == "STEPS":
                self.steps_view.live()
        self.status.configure(text=f"{side}   count {st.count}   waiting for step {nxt}   phase: {st.phase_name}"
                                   f"   ignored lines: {st.ignored}   last line: {proto.LAST_EVENT[st.lastev] if 0 <= st.lastev < 3 else st.lastev}",
                              text_color=GREEN)
