"""Beginner screens of the Mission tab: 1 SENSORS (order of the wires), 2 STEPS (what happens at every line), 4 CHECK."""
import tkinter as tk

import customtkinter as ctk

from . import checks
from . import field_model as fm
from . import mission_model as mm
from . import sensors
from .kwidgets import KLabel
from .params import sensor_count
from .ui import FONT_B, button, check_row
from .widgets import BG, BLUE, CARD, CYAN, DIM, GREEN, GRID, ORANGE, RED, TEXT, YELLOW, canvas

BIG = ("Segoe UI", 17, "bold")


# =================================================================== 1 SENSORS
class SensorsView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=CARD)
        self.app = app
        self.learner = None
        self.order = []
        self.menus = []
        self.last = None
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(10, 4))
        KLabel(top, text="How many line sensors?", font=FONT_B, text_color=CYAN).pack(side="left", padx=(0, 8))
        self.btn = {}
        for n in (5, 8):
            self.btn[n] = button(top, f"{n} sensors", GRID, lambda n=n: self.set_count(n), width=110)
            self.btn[n].pack(side="left", padx=3)
        KLabel(self, text="Look at the robot from BEHIND. S1 is the far RIGHT sensor. A circle turns green when that sensor sees black.",
               text_color=DIM, anchor="w").pack(fill="x", padx=12)
        self.view = canvas(self, height=120)
        self.view.pack(fill="x", padx=10, pady=(6, 0))
        self.view.bind("<Configure>", lambda _e: self.draw(True))
        self.row = ctk.CTkFrame(self, fg_color="transparent")
        self.row.pack(fill="x", padx=10)
        KLabel(self, text="Under each circle: the input (pin) that this sensor is plugged into. Changing one swaps it with the other place.",
               text_color=DIM, anchor="w").pack(fill="x", padx=12, pady=(4, 8))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=10)
        self.learn_btn = button(bar, "Find the order for me", GREEN, self.learn, width=200, height=38)
        self.learn_btn.pack(side="left", padx=(0, 6))
        button(bar, "Normal order", GRID, lambda: self.apply(list(range(self.count))), width=130, height=38).pack(side="left", padx=3)
        button(bar, "Left and right swapped", GRID, lambda: self.apply(self.order[::-1]), width=190, height=38).pack(side="left", padx=3)
        self.note = KLabel(self, text="", font=BIG, text_color=YELLOW, anchor="w", justify="left", wraplength=900)
        self.note.pack(fill="x", padx=12, pady=(14, 4))
        self.sub = KLabel(self, text="", anchor="w", justify="left", wraplength=900)
        self.sub.pack(fill="x", padx=12)
        self.sync()

    @property
    def count(self):
        return sensor_count(self.app.values)

    def set_count(self, n):
        self.stop_learning()
        self.app.set_value("n_sens", n)

    def current_order(self):
        """The order the robot uses now; the old 'reverse' switch is part of it."""
        v, n = self.app.values, self.count
        order = sensors.decode(v[sensors.order_name(n)], n)
        return order[::-1] if v["sens_rev"] > 0.5 else order

    def sync(self):
        """Show the settings (after a read from the robot or any change)."""
        n, order = self.count, self.current_order()
        if self.learner and self.learner.count != n:
            self.stop_learning()
        for k, b in self.btn.items():
            b.configure(fg_color=BLUE if k == n else GRID)
        if len(self.menus) != n:
            for w in self.row.winfo_children():
                w.destroy()
            self.menus = []
            self.row.grid_columnconfigure(tuple(range(8)), weight=0, uniform="")
            for col in range(n):                              # left to right: Sn ... S1
                place = n - 1 - col
                self.row.grid_columnconfigure(col, weight=1, uniform="s")
                m = ctk.CTkOptionMenu(self.row, width=70, values=[self.wire_name(i) for i in range(n)],
                                      command=lambda text, p=place: self.pick(p, text))
                m.grid(row=0, column=col, padx=3, pady=4)
                self.menus.append(m)
        self.order = order
        for col, m in enumerate(self.menus):
            m.set(self.wire_name(order[n - 1 - col]))
        if not self.learner:
            self.idle_text()
        self.draw(True)

    @staticmethod
    def wire_name(i):
        return f"{i + 1}: {sensors.PINS_STM32[i]}"

    def idle_text(self):
        if self.order == list(range(self.count)):
            self.say("Normal order.", "If a wrong circle lights up when you slide black under the sensors, press 'Find the order for me'.")
        else:
            self.say("Your own order is used.", "Test it: slide black under the sensors from right to left. The circles must light from right to left too.")

    def say(self, big, small="", color=YELLOW):
        self.note.configure(text=big, text_color=color)
        self.sub.configure(text=small)

    def pick(self, place, text):
        self.stop_learning()
        self.apply(sensors.swap_to(self.order, place, int(text.split(":")[0]) - 1))

    def apply(self, order):
        self.stop_learning()
        app, name = self.app, sensors.order_name(self.count)
        if app.link.connected and app.robot_params and name not in app.robot_params:
            self.sync()
            return app.say("This robot has old firmware: upload the new firmware to change the sensor order.", RED)
        app.set_value("sens_rev", 0)
        app.set_value(name, sensors.encode(order))
        if app.link.connected:
            app.say("Sensor order sent. Press 'Save to robot EEPROM' to keep it after power off.", GREEN)

    # ----- find the order -----
    def learn(self):
        if self.learner:
            self.stop_learning()
            return self.idle_text()
        t = self.app.tele
        if not self.app.link.connected or not t:
            return self.say("Connect the robot first.", "Then press the button again.", RED)
        if self.app.is_driving():
            return self.say("The robot is driving. Press STOP first.", "", RED)
        self.learner = sensors.OrderLearner(self.count)
        self.learn_btn.configure(text="Cancel")
        self.show_learning()

    def stop_learning(self):
        self.learner = None
        self.learn_btn.configure(text="Find the order for me")

    def show_learning(self):
        k = self.learner
        if not k.ready:
            self.say("1. Put all sensors over WHITE floor.", k.note or "Use a black card or black tape. Keep it away from the sensors for now. "
                     "If all circles are green on white floor, change 'Line detect level' (Calibration tab).")
        else:
            got = ", ".join(f"S{i + 1} = input {w + 1}" for i, w in enumerate(k.order))
            self.say("2. Slide BLACK slowly under the sensors, from the RIGHT side to the LEFT side.",
                     f"Found {len(k.order)} of {k.count}.  {got}" if got else "Start outside the bar, on the right.")

    def feed(self, t):
        """Every telemetry frame."""
        k = self.learner
        if not k:
            return
        if not k.feed(sensors.lit_inputs(t.mask, self.order)):
            return
        if k.done:
            order = list(k.order)
            self.apply(order)
            self.say("Done. The order was found and sent to the robot.",
                     "Test it: slide black from right to left again. Then press 'Save to robot EEPROM'.", GREEN)
        else:
            self.show_learning()

    def draw(self, force=False):
        t = self.app.tele
        mask = t.mask if t else None
        n = self.count
        w = self.view.winfo_width()
        key = (mask, n, w)
        if w < 50 or key == self.last and not force:
            return
        self.last = key
        c = self.view
        c.delete("all")
        gap, r = w / n, min(34, w / n * .36)
        c.create_text(6, 12, text="LEFT", fill=DIM, anchor="w", font=("Segoe UI", 11, "bold"))
        c.create_text(w - 6, 12, text="RIGHT", fill=DIM, anchor="e", font=("Segoe UI", 11, "bold"))
        for i in range(n):
            x, on = gap * (i + .5), bool(mask is not None and mask >> i & 1)
            c.create_oval(x - r, 62 - r, x + r, 62 + r, fill=GREEN if on else "#242d4d", outline=CYAN if mask is not None else GRID, width=3)
            c.create_text(x, 62, text=f"S{n - i}", fill=BG if on else TEXT, font=("Segoe UI", 15, "bold"))


# =================================================================== 2 STEPS
SEE = ["CROSS line", "STOP BAR"]
DO = ["Drive straight", "Turn", "Put out the fire", "Stop and wait", "Stop, then go to the Safe Zone", "Stop here (end)"]
WAY = ["BLUE left / RED right", "BLUE right / RED left"]


class StepsView(ctk.CTkFrame):
    """One card per line the robot meets. The cards edit the same variables as the expert table."""

    def __init__(self, parent, tab):
        super().__init__(parent, fg_color="transparent")
        self.tab = tab
        head = ctk.CTkFrame(self, fg_color=CARD)
        head.pack(fill="x", pady=(0, 4))
        self.banner = KLabel(head, text="", font=FONT_B, anchor="w", justify="left")
        self.banner.pack(side="left", padx=12, pady=8)
        button(head, "Add a step", GRID, lambda: tab.set_count(tab.m_steps + 1), width=110, height=28).pack(side="right", padx=(3, 10))
        button(head, "Remove last step", GRID, lambda: tab.set_count(tab.m_steps - 1), width=150, height=28).pack(side="right", padx=3)
        self.box = ctk.CTkScrollableFrame(self, fg_color=BG)
        self.box.pack(fill="both", expand=True)
        self.cards = []

    def _card(self, i):
        w, tab, c = self.tab.rows[i], self.tab, {}
        f = c["frame"] = ctk.CTkFrame(self.box, fg_color=CARD, corner_radius=12, border_width=2, border_color=CARD)
        f.grid_columnconfigure(1, weight=1)
        c["num"] = KLabel(f, text=str(i + 1), width=46, height=46, corner_radius=23, fg_color=BLUE, text_color="white", font=BIG)
        c["num"].grid(row=0, column=0, rowspan=2, padx=12, pady=8)
        line = ctk.CTkFrame(f, fg_color="transparent")
        line.grid(row=0, column=1, sticky="ew", pady=(8, 0))
        c["place"] = KLabel(line, text="", font=FONT_B, text_color=CYAN, anchor="w")
        c["place"].pack(side="left")
        c["state"] = KLabel(line, text="", font=FONT_B, anchor="e")
        c["state"].pack(side="right", padx=12)
        check_row(line, "RED team", w["red"], lambda: tab.team_clicked(i)).pack(side="right", padx=6)
        check_row(line, "BLUE team", w["blue"], lambda: tab.team_clicked(i)).pack(side="right", padx=6)
        do = ctk.CTkFrame(f, fg_color="transparent")
        do.grid(row=1, column=1, sticky="ew", pady=(4, 8))
        KLabel(do, text="When the sensors see a").pack(side="left")
        c["see"] = ctk.CTkOptionMenu(do, values=SEE, width=116, command=lambda t: self._set(w["ev"], mm.EVENTS[SEE.index(t)]))
        c["see"].pack(side="left", padx=6)
        KLabel(do, text="then").pack(side="left")
        c["do"] = ctk.CTkOptionMenu(do, values=DO, width=236, command=lambda t: self._set(w["act"], mm.ACTIONS[DO.index(t)]))
        c["do"].pack(side="left", padx=6)
        c["way"] = ctk.CTkOptionMenu(do, values=WAY, width=190, command=lambda t: self._set(w["dir"], mm.DIRS[WAY.index(t)]))
        c["time"] = ctk.CTkFrame(do, fg_color="transparent")
        KLabel(c["time"], text="for").pack(side="left", padx=(0, 4))
        c["sec"] = ctk.CTkEntry(c["time"], width=56, justify="center")
        c["sec"].pack(side="left")
        c["sec"].bind("<KeyRelease>", lambda _e: self._seconds(i))
        c["sec"].bind("<FocusOut>", lambda _e: self.sync())
        KLabel(c["time"], text="seconds").pack(side="left", padx=4)
        c["fire"] = ctk.CTkFrame(do, fg_color="transparent")
        for key, text in (("o1", "check flame"), ("o2", "spray water"), ("o4", "U-turn after")):
            check_row(c["fire"], text, w[key], lambda: tab.option_clicked(i)).pack(side="left", padx=4)
        return c

    def _set(self, var, value):
        var.set(value)
        self.tab.refresh_text()

    def _seconds(self, i):
        try:
            ms = round(float(self.cards[i]["sec"].get().replace(",", ".")) * 1000)
        except ValueError:
            return
        self.tab.rows[i]["wait"].set(str(max(0, min(20000, ms))))
        self.tab.refresh_text()

    def sync(self):
        """Show the table of the Mission tab in the cards."""
        tab = self.tab
        steps, side = tab.steps(), tab.side_var.get()
        w = fm.walk(steps, tab.m_steps, side)
        while len(self.cards) < tab.m_steps:
            self.cards.append(self._card(len(self.cards)))
        for i, c in enumerate(self.cards):
            if i >= tab.m_steps:
                c["frame"].pack_forget()
                continue
            if not c["frame"].winfo_manager():
                c["frame"].pack(fill="x", padx=4, pady=3)
            s = steps[i]
            act, used = mm.ACTIONS[s.act], s.used_by(side)
            c["place"].configure(text=(fm.PLACES[w.places[i]] if i < len(w.places) else "Not reached")
                                 + ("" if used else "   (switched off: drives straight over the line)"),
                                 text_color=CYAN if used and i < len(w.places) else ORANGE)
            c["see"].set(SEE[s.ev])
            c["do"].set(DO[s.act])
            c["way"].set(WAY[s.dir])
            if self.focus_get() is not c["sec"]._entry:
                c["sec"].delete(0, "end")
                c["sec"].insert(0, f"{(s.wait or tab.app.values['refill_ms']) / 1000:g}")
            show = {"way": act == "TURN" or act == "FIRE" and s.opt & mm.O_UTURN, "time": act in ("WAIT", "END"), "fire": act == "FIRE"}
            for key in ("fire", "way", "time"):                # always in this order
                c[key].pack_forget()
            for key in ("fire", "way", "time"):
                if show[key]:
                    c[key].pack(side="left", padx=6)
        if w.complete:
            self.banner.configure(text="The plan is complete: START > ... > water stop > Safe Zone.", text_color=GREEN)
        else:
            self.banner.configure(text=w.problem, text_color=ORANGE)
        self.live()

    def live(self):
        """Colours that follow the robot."""
        tab = self.tab
        team = RED if tab.side_var.get() else BLUE
        for i, c in enumerate(self.cards[:tab.m_steps], 1):
            now = tab.driving and i == tab.next_step
            done = i <= tab.count and tab.count > 0
            state = "NOW" if now else "done" if done else ""
            if c.get("shown") != (state, team):
                c["shown"] = (state, team)
                c["num"].configure(fg_color=YELLOW if now else GREEN if done else team, text_color=BG if now or done else "white")
                c["frame"].configure(border_color=YELLOW if now else CARD)
                c["state"].configure(text=state, text_color=YELLOW if now else GREEN)


# =================================================================== 4 CHECK
STYLE = {checks.OK: ("✔", GREEN), checks.WARN: ("!", YELLOW), checks.BAD: ("✘", RED), checks.WAIT: ("…", DIM)}


class CheckView(ctk.CTkFrame):
    def __init__(self, parent, tab):
        super().__init__(parent, fg_color=CARD)
        self.tab = tab
        self.rows, self.shown = [], None
        self.big = KLabel(self, text="", font=("Segoe UI", 20, "bold"), anchor="w")
        self.big.pack(fill="x", padx=14, pady=(12, 0))
        KLabel(self, text="Green = good.  Yellow = look at it.  Red = fix it before the run.  The list updates by itself.",
               text_color=DIM, anchor="w").pack(fill="x", padx=14, pady=(0, 6))
        self.box = ctk.CTkScrollableFrame(self, fg_color=BG)
        self.box.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.box.grid_columnconfigure(2, weight=1)

    def refresh(self):
        result = checks.run(self.tab.situation())
        if result == self.shown:
            return
        self.shown = result
        state, text = checks.summary(result)
        self.big.configure(text=text, text_color=STYLE[state][1])
        while len(self.rows) < len(result):
            r = len(self.rows)
            icon = KLabel(self.box, text="", width=36, font=BIG)
            icon.grid(row=r, column=0, padx=(6, 2), pady=5)
            title = KLabel(self.box, text="", font=FONT_B, anchor="w", width=230)
            title.grid(row=r, column=1, sticky="w")
            info = KLabel(self.box, text="", anchor="w", justify="left", wraplength=640)
            info.grid(row=r, column=2, sticky="w", padx=8)
            go = button(self.box, "Open", GRID, None, width=64, height=26)
            go.grid(row=r, column=3, padx=8)
            self.rows.append((icon, title, info, go))
        for r, widgets in enumerate(self.rows):
            if r >= len(result):
                for w in widgets:
                    w.grid_remove()
                continue
            c, (icon, title, info, go) = result[r], widgets
            for w in widgets:
                w.grid()
            icon.configure(text=STYLE[c.state][0], text_color=STYLE[c.state][1])
            title.configure(text=c.title)
            info.configure(text=c.text)
            if c.goto and c.state != checks.OK:
                go.configure(command=lambda v=c.goto: self.tab.show_view(v))
            else:
                go.grid_remove()
