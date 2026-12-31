"""PPI FireBot Studio - CustomTkinter control and tuning application."""
import csv
import json
import sys
import queue
import time
import tkinter as tk
from collections import deque
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from core import khmer, paths, proc, updater
from core import version as V
from core.i18n import tr
from . import pages
from . import protocol as proto
from .kwidgets import KLabel
from .link import RobotLink, available_ports, WIFI_PORT
from .params import ARDUINO_COUNT, BOOLS, BY_NAME, GROUPS, HIDDEN, PARAMS, clamp, fmt, sensor_count
from .tuner import SmartTuner, advice, metrics
from .widgets import (BG, BLUE, CARD, CYAN, DIM, GREEN, GRID, ORANGE, PINK, PURPLE, RED, TEXT, YELLOW,
                      Bar, Card, FlameRadar, SensorView, StripChart)
from .guide import GuideTab
from .mission_tab import MissionTab
from .ui import FONT_B, append, button, check_row, replace, textbox

STATE_COLORS = ["#475569", "#059669", "#d97706", "#7c3aed", "#9333ea", "#2563eb",
                "#0891b2", "#16a34a", "#ca8a04", "#dc2626", "#db2777",
                "#0ea5e9", "#a855f7", "#0d9488", "#65a30d", "#64748b", "#ea580c"]


class ParamRow(ctk.CTkFrame):
    def __init__(self, parent, app, name):
        super().__init__(parent, fg_color="transparent")
        self.app, self.name = app, name
        p = BY_NAME[name]
        self.grid_columnconfigure(1, weight=1)
        KLabel(self, text=p.label, width=205, anchor="w").grid(row=0, column=0, sticky="w", padx=(4, 6))
        if name in BOOLS:
            self.switch = ctk.CTkSwitch(self, text="", progress_color=GREEN, command=self._switched)
            self.switch.grid(row=0, column=1, sticky="w")
            self.slider = self.entry = None
        else:
            self.switch = None
            steps = max(1, int(round((p.hi - p.lo) / p.step)))
            self.slider = ctk.CTkSlider(self, from_=p.lo, to=p.hi, number_of_steps=steps, width=120,
                                        progress_color=CYAN, command=self._slid)
            self.slider.grid(row=0, column=1, sticky="ew", padx=4)
            self.entry = ctk.CTkEntry(self, width=68, justify="right")
            self.entry.grid(row=0, column=2, padx=(4, 2))
            self.entry.bind("<Return>", self._typed)
            self.entry.bind("<FocusOut>", self._typed)
        self.shown = None
        self.show(app.values[name])

    def show(self, value):
        self.shown = fmt(self.name, value)
        if self.switch is not None:
            self.switch.select() if value > 0.5 else self.switch.deselect()
            return
        self.slider.set(value)
        self.entry.delete(0, "end")
        self.entry.insert(0, self.shown)

    def _switched(self):
        self.app.set_value(self.name, float(self.switch.get()))

    def _slid(self, v):
        step = BY_NAME[self.name].step
        self.app.set_value(self.name, round(round(v / step) * step, 3))

    def _typed(self, _event=None):
        text = self.entry.get().strip()
        if text == self.shown:
            return
        try:
            value = float(text)
            if value != value:
                raise ValueError
        except ValueError:
            self.show(self.app.values[self.name])
            return
        self.app.set_value(self.name, value)


class App(ctk.CTk):
    def __init__(self, settings):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=BG)
        self.settings = settings
        self.updates = pages.UpdateService(self, settings)
        self.title(f"{V.APP_NAME}  -  v{V.VERSION}")
        self.geometry("1340x820")
        self._set_icon()
        self.minsize(1000, 600)
        if self.tk.call("tk", "windowingsystem") == "win32":
            self.after(300, lambda: self.state("zoomed"))
        self.link = RobotLink()
        self.values = {p.name: float(p.default) for p in PARAMS}
        self.rows = {}
        self.robot_params = set()    # setting names the connected robot reported
        self.tele = None
        self.history = deque(maxlen=2500)
        self.tuner = None
        self.csv_file = self.csv_writer = None
        self.recording = {}          # name -> (end_time, samples, callback)
        self.test_dir = None
        self.sweeping = None
        self.paused = False
        self.last_state = None
        self.dirty = False
        self.conn_state = "disconnected"

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_sidebar()
        self._build_banner()
        self.tabs = ctk.CTkTabview(self, fg_color=BG, segmented_button_selected_color=BLUE,
                                   segmented_button_fg_color=CARD, command=self._on_tab)
        self.tabs.grid(row=1, column=1, sticky="nsew", padx=8)
        names = ["Dashboard", "Setup Guide", "Mission", "Graphs", "PID & Adaptive", "Smart Tuner", "Calibration", "Testing", "All Settings", "Debug & Log"]
        extra = ["Wiring", "Updates", "Preferences"]          # built when first opened
        self._tab_keys = {tr(n): n for n in names + extra}
        self._lazy = {"Wiring": pages.build_wiring, "Updates": pages.build_updates, "Preferences": pages.build_prefs}
        for n in names + extra:
            self.tabs.add(tr(n))
        self._khmer_tab_buttons()
        self._tab_dashboard(self.tabs.tab(tr("Dashboard")))
        self.mission = MissionTab(self, self.tabs.tab(tr("Mission")))
        self._tab_graphs(self.tabs.tab(tr("Graphs")))
        self._tab_pid(self.tabs.tab(tr("PID & Adaptive")))
        self._tab_tuner(self.tabs.tab(tr("Smart Tuner")))
        self._tab_calibration(self.tabs.tab(tr("Calibration")))
        self._tab_testing(self.tabs.tab(tr("Testing")))
        self._tab_settings(self.tabs.tab(tr("All Settings")))
        self._tab_debug(self.tabs.tab(tr("Debug & Log")))
        self.guide = GuideTab(self, self.tabs.tab(tr("Setup Guide")))
        self.message = KLabel(self, text="Choose the COM port and press CONNECT.", anchor="w", text_color=YELLOW)
        self.message.grid(row=2, column=1, sticky="ew", padx=16, pady=(0, 4))

        self.bind("<Escape>", lambda e: self.stop_robot())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh_ports()
        self.after(20, self._poll)
        self.after(80, self._draw)
        self.after(150, self._periodic)
        self.after(2500, self._auto_update)
        self.after(250, self._pump_updates)

    # ================= WINDOW, TABS, UPDATES =================
    def _set_icon(self):
        try:
            if sys.platform == "win32":
                self.iconbitmap(str(paths.user_asset("icon.ico")))
            else:
                from PIL import ImageTk
                with Image.open(paths.user_asset("logo.png")) as im:
                    self._icon = ImageTk.PhotoImage(im.convert("RGBA").resize((64, 64)))
                self.iconphoto(True, self._icon)
        except Exception:                      # a missing or broken icon must never stop the app
            pass

    def current_tab(self):
        """The English name of the open tab (the tab text itself may be Khmer)."""
        name = self.tabs.get()
        return self._tab_keys.get(name, name)

    def _on_tab(self):
        key = self.current_tab()
        build = self._lazy.pop(key, None)
        if build:
            build(self, self.tabs.tab(tr(key)))
            if key == "Updates":
                self.updates.pump()
                for listener in list(self.updates.listeners):
                    listener()

    def _khmer_tab_buttons(self):
        """Linux cannot shape Khmer in Tk: draw the tab names as pictures. Windows draws normal text."""
        if not khmer.available():
            return
        try:
            for name, btn in self.tabs._segmented_button._buttons_dict.items():
                if khmer.needs_image(name):
                    pil = khmer.render(name, int(13 * 96 / 72), "#ffffff", True)
                    img = ctk.CTkImage(light_image=pil, dark_image=pil, size=pil.size)
                    btn.configure(text="", image=img)
                    btn._k_img = img
        except Exception:
            pass

    def _auto_update(self):
        if updater.should_check(self.settings):
            self.updates.check(manual=False)

    def _pump_updates(self):
        try:
            if self.updates.pump():
                self.refresh_update_banner()
        finally:
            self.after(250, self._pump_updates)

    def refresh_update_banner(self):
        info = self.updates.available()
        if info:
            self.update_btn.configure(text=f"{tr('Update available')}  v{updater.version_text(info.version)}")
            if not self.update_btn.winfo_ismapped():
                self.update_btn.pack(fill="x", padx=10, pady=3, after=self.stats_label)
        else:
            self.update_btn.pack_forget()

    def restart(self):
        """Start a new copy of the app and close this one (used after changing the language)."""
        try:
            proc.start_background(proc.restart_command(), detached=True)
        except OSError as exc:
            self.say(str(exc), RED)
            return
        self.on_close()

    # ================= LAYOUT =================
    def _build_sidebar(self):
        side = ctk.CTkScrollableFrame(self, width=218, fg_color=CARD, corner_radius=0)
        side.grid(row=0, column=0, rowspan=3, sticky="nsw")
        self.logo = None
        try:
            with Image.open(paths.user_asset("logo.png")) as im:
                im = im.convert("RGBA")
                self.logo = ctk.CTkImage(light_image=im, dark_image=im, size=(64, 64))
        except Exception:
            pass
        if self.logo is not None:
            KLabel(side, text="", image=self.logo).pack(pady=(10, 0))
        KLabel(side, text="PPI FireBot", font=("Segoe UI", 20, "bold"), text_color=ORANGE).pack(pady=(4, 0))
        KLabel(side, text="Studio · Adaptive PID", text_color=DIM).pack()
        row = ctk.CTkFrame(side, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(8, 2))
        self.port_box = ctk.CTkComboBox(row, values=[""], width=165)
        self.port_box.pack(side="left")
        button(row, "⟳", BLUE, self.refresh_ports, width=38, height=28).pack(side="right")
        self.connect_btn = button(side, "CONNECT", BLUE, self.toggle_connection)
        self.connect_btn.pack(fill="x", padx=10, pady=3)
        self.dot = KLabel(side, text="● Disconnected", text_color=RED, font=FONT_B)
        self.dot.pack()
        self.stats_label = KLabel(side, text="", font=("Consolas", 11), justify="left", text_color=DIM)
        self.stats_label.pack(pady=2)
        self.update_btn = button(side, "Update available", ORANGE, lambda: self.tabs.set(tr("Updates")), height=30)

        def add(text, color, cmd, h=32):
            b = button(side, text, color, cmd, height=h)
            b.pack(fill="x", padx=10, pady=2)
            return b
        add("▶  START MISSION", GREEN, self.start_mission, 38)
        add("∞  TUNE RUN (no stop)", CYAN, self.start_tune_run)
        add("◎  FIRE SCAN TEST", PURPLE, self.start_scan)
        add("■  STOP   (Esc)", RED, self.stop_robot, 52)
        KLabel(side, text="Settings", text_color=DIM).pack(pady=(6, 0))
        add("Read from robot", GRID, lambda: self.command("GET", key="get", timeout=1.0), 28)
        add("Upload all to robot", GRID, self.upload_all, 28)
        add("▣ Save to robot EEPROM", ORANGE, lambda: self.command("SAVE", timeout=2.5, retries=2), 30)
        add("Factory defaults", GRID, self.factory_defaults, 28)
        add("Save profile (PC file)", GRID, self.save_profile, 28)
        add("Load profile (PC file)", GRID, self.load_profile, 28)

    def _build_banner(self):
        bar = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        bar.grid(row=0, column=1, sticky="ew", padx=8, pady=(8, 0))
        self.state_label = KLabel(bar, text="OFFLINE", width=215, height=46, corner_radius=10,
                                        fg_color="#475569", font=("Segoe UI", 19, "bold"))
        self.state_label.pack(side="left", padx=8, pady=8)
        self.info_label = KLabel(bar, text="Error: -     Cross: -     Sprays: -", font=("Segoe UI", 14, "bold"))
        self.info_label.pack(side="left", padx=10)
        self.chips = {}
        for text, bit, color in (("PUMP", proto.F_PUMP, BLUE), ("FLAME", proto.F_FLAME, RED), ("CROSS", proto.F_CROSS, PINK),
                                 ("FAST", proto.F_FAST, GREEN), ("ZIG-ZAG", proto.F_OSC, ORANGE), ("ADAPTIVE", proto.F_ADAPT, PURPLE)):
            chip = KLabel(bar, text=text, width=74, height=26, corner_radius=8, fg_color=GRID, text_color=DIM, font=("Segoe UI", 11, "bold"))
            chip.pack(side="right", padx=3)
            self.chips[bit] = (chip, color)

    def _rows(self, parent, names):
        for n in names:
            row = ParamRow(parent, self, n)
            row.pack(fill="x", padx=6, pady=2)
            self.rows.setdefault(n, []).append(row)

    def _tab_dashboard(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="d")
        tab.grid_rowconfigure(1, weight=1)
        c = Card(tab, "LINE SENSORS  &  POSITION", GREEN)
        c.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self.sensor_view = SensorView(c)
        self.sensor_view.pack(fill="x", padx=8, pady=4)
        c = Card(tab, "FLAME SENSOR  (servo turns the sensor only)", RED)
        c.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        self.radar = FlameRadar(c, height=170)
        self.radar.pack(fill="both", expand=True, padx=8, pady=4)
        c = Card(tab, "MOTORS", BLUE)
        c.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        body = ctk.CTkFrame(c, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=8, pady=4)
        self.bar_l = Bar(body, "LEFT", BLUE)
        self.bar_r = Bar(body, "RIGHT", CYAN)
        self.bar_l.pack(side="left", fill="y")
        self.bar_r.pack(side="left", fill="y", padx=8)
        self.readout = KLabel(body, text="", font=("Consolas", 14), justify="left", anchor="nw")
        self.readout.pack(side="left", fill="both", expand=True, padx=10)
        c = Card(tab, "ERROR (live)  &  EVENTS", YELLOW)
        c.grid(row=1, column=1, sticky="nsew", padx=4, pady=4)
        self.mini = StripChart(c, "error", [("err", YELLOW)], yrange=(-2.2, 2.2), height=130)
        self.mini.pack(fill="x", padx=8, pady=4)
        self.events_box = textbox(c, height=100)
        self.events_box.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _tab_graphs(self, tab):
        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.pack(fill="x")
        self.pause_btn = button(top, "Pause", ORANGE, self.toggle_pause, width=90)
        self.pause_btn.pack(side="left", padx=4)
        button(top, "Clear", GRID, self.clear_graphs, width=90).pack(side="left", padx=4)
        KLabel(top, text="Time window (s)").pack(side="left", padx=(16, 4))
        ctk.CTkSegmentedButton(top, values=["5", "10", "20", "40"], command=self.set_window).pack(side="left")
        self.charts = [
            StripChart(tab, "Line position error", [("pos", CYAN), ("err", YELLOW)], yrange=(-2.2, 2.2), height=80),
            StripChart(tab, "PID terms (PWM)", [("P", RED), ("I", GREEN), ("D", BLUE), ("corr", YELLOW)], height=80),
            StripChart(tab, "Adaptive gains", [("Kp", RED), ("Ki", GREEN), ("Kd", BLUE)], height=80),
            StripChart(tab, "Motor PWM & base speed", [("left", BLUE), ("right", PINK), ("base", GREEN)], height=80),
            StripChart(tab, "Flame sensor A0 (dashed = threshold)", [("A0", ORANGE)], yrange=(0, 1023), height=80),
        ]
        for chart in self.charts:
            chart.pack(fill="both", expand=True, padx=4, pady=3)

    def _tab_pid(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="p")
        tab.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(tab, fg_color=CARD, label_text="PID gains, limits, speed")
        left.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        self._rows(left, [p.name for p in PARAMS if p.group in ("PID base gains", "Gain limits & filter", "Speed")])
        right = ctk.CTkScrollableFrame(tab, fg_color=CARD, label_text="Adaptive rules")
        right.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        KLabel(right, justify="left", anchor="w", font=("Consolas", 12), text_color=CYAN, text=(
            "error = line position (-2..+2),  + = line on RIGHT\n"
            "P = Kp·e    I = Ki·∫e·dt    D = Kd·filtered(de/dt)\n"
            "left = base + (P+I+D)     right = base - (P+I+D)\n"
            "zig-zag : Kp×kp_calm, Kd×kd_calm, Ki=0, slower\n"
            "sharp turn : Kp×kp_boost, Kd×kd_boost, slower\n"
            "calm : Kp×0.9, speed -> spd_max")).pack(fill="x", padx=8, pady=8)
        self._rows(right, [p.name for p in PARAMS if p.group == "Adaptive rules"])
        cmp_card = Card(tab, "COMPARE FIXED vs ADAPTIVE  (press TUNE RUN first, same track section)", PURPLE)
        cmp_card.grid(row=1, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        row = ctk.CTkFrame(cmp_card, fg_color="transparent")
        row.pack(fill="x", padx=8)
        button(row, "Record FIXED 10 s", BLUE, lambda: self.compare(0)).pack(side="left", padx=4)
        button(row, "Record ADAPTIVE 10 s", PURPLE, lambda: self.compare(1)).pack(side="left", padx=4)
        self.compare_box = textbox(cmp_card, height=95)
        self.compare_box.pack(fill="x", padx=8, pady=8)
        self.compare_data = {}

    def _tab_tuner(self, tab):
        c = Card(tab, "SMART TUNER  -  tests gains on the real robot and keeps the better ones", GREEN)
        c.pack(fill="x", padx=4, pady=4)
        KLabel(c, justify="left", anchor="w", wraplength=1000, text=(
            "Use a closed loop track (or a very long line). Stay next to the robot. Each trial runs fixed PID, "
            "measures error, zig-zag, line loss and speed, then keeps or rejects the change. "
            "It cannot guarantee a perfect tune: check the result with real mission runs.")).pack(fill="x", padx=12)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=6)
        self.tune_vars = {}
        for name, on in (("kp", True), ("kd", True), ("ki", False), ("spd_base", False)):
            var = tk.BooleanVar(value=on)
            ctk.CTkCheckBox(row, text=name, variable=var, width=90).pack(side="left", padx=4)
            self.tune_vars[name] = var
        KLabel(row, text="seconds/trial").pack(side="left", padx=(10, 2))
        self.trial_entry = ctk.CTkEntry(row, width=50)
        self.trial_entry.insert(0, "8")
        self.trial_entry.pack(side="left")
        KLabel(row, text="max trials").pack(side="left", padx=(10, 2))
        self.max_entry = ctk.CTkEntry(row, width=50)
        self.max_entry.insert(0, "24")
        self.max_entry.pack(side="left")
        button(row, "▶ Start tuning", GREEN, self.start_tuner).pack(side="left", padx=10)
        button(row, "■ Abort (keep best)", RED, self.abort_tuner).pack(side="left")
        button(row, "★ Analyse", PURPLE, self.analyse, width=100).pack(side="right", padx=4)
        self.cost_canvas = tk.Canvas(tab, bg=CARD, height=150, highlightthickness=0)
        self.cost_canvas.pack(fill="x", padx=4, pady=4)
        low = ctk.CTkFrame(tab, fg_color="transparent")
        low.pack(fill="both", expand=True)
        self.tune_log = textbox(low)
        self.tune_log.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        self.advice_box = textbox(low)
        self.advice_box.pack(side="left", fill="both", expand=True, padx=4, pady=4)

    def _tab_calibration(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="c")
        tab.grid_rowconfigure(1, weight=1)
        c = Card(tab, "1. LINE SENSOR LEVEL", GREEN)
        c.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        KLabel(c, text="Choose 5 or 8 sensors, put ALL sensors on the floor (no line), then press the button.", wraplength=430).pack(padx=10)
        button(c, "Check floor reading", GREEN, self.check_floor).pack(pady=6)
        self._rows(c, ["n_sens", "line_level", "pitch", "line_w"])
        button(c, "Set the sensor order", CYAN, self.open_sensor_order).pack(pady=(4, 0))
        self.line_result = KLabel(c, text="", wraplength=430, text_color=YELLOW)
        self.line_result.pack(padx=10, pady=(0, 8))
        c = Card(tab, "2. FLAME THRESHOLD from real readings", RED)
        c.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack()
        button(row, "Record NO FIRE (4 s)", BLUE, lambda: self.flame_record("none")).pack(side="left", padx=4)
        button(row, "Record WITH FIRE (4 s)", RED, lambda: self.flame_record("fire")).pack(side="left", padx=4)
        button(row, "Apply", GREEN, self.flame_apply, width=80).pack(side="left", padx=4)
        self.flame_result = KLabel(c, text="Aim the sensor at the candle position for the fire reading.", wraplength=460, text_color=YELLOW)
        self.flame_result.pack(padx=10, pady=4)
        self._rows(c, ["fire_low", "fire_th"])
        self.flame_data = {}
        self.flame_suggest = None
        c = Card(tab, "3. SERVO SWEEP PLOT (enters TEST mode)", ORANGE)
        c.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        button(c, "Run sweep", ORANGE, self.start_sweep).pack(pady=4)
        self.sweep_radar = FlameRadar(c, height=230)
        self.sweep_radar.pack(fill="both", expand=True, padx=8, pady=8)
        c = ctk.CTkScrollableFrame(tab, fg_color=CARD, label_text="4. Scan & aim settings")
        c.grid(row=1, column=1, sticky="nsew", padx=4, pady=4)
        self._rows(c, [p.name for p in PARAMS if p.group in ("Fire scan", "Aiming") and p.name not in ("fire_low", "fire_th")])

    def _tab_testing(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="t")
        top = ctk.CTkFrame(tab, fg_color=CARD)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=4)
        button(top, "Enter TEST mode", PINK, lambda: self.command("TEST", 1)).pack(side="left", padx=8, pady=8)
        button(top, "Leave TEST mode", GRID, lambda: self.command("TEST", 0)).pack(side="left", padx=4)
        KLabel(top, text="(!) Lift the wheels off the ground. Motors run only while a button is held.", text_color=YELLOW).pack(side="left", padx=12)
        c = Card(tab, "MOTORS (hold to run)", BLUE)
        c.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        self.speed_label = KLabel(c, text="Test PWM: 130", font=FONT_B)
        self.speed_label.pack()
        self.test_speed = ctk.CTkSlider(c, from_=0, to=255, number_of_steps=255,
                                        command=lambda v: self.speed_label.configure(text=f"Test PWM: {int(v)}"))
        self.test_speed.set(130)
        self.test_speed.pack(fill="x", padx=20, pady=4)
        pad = ctk.CTkFrame(c, fg_color="transparent")
        pad.pack(pady=4)
        for text, r, col, d in (("▲ Forward", 0, 1, (1, 1)), ("◀ Spin L", 1, 0, (-1, 1)), ("Spin R ▶", 1, 2, (1, -1)),
                                ("▼ Backward", 2, 1, (-1, -1)), ("Left wheel", 3, 0, (1, 0)), ("Right wheel", 3, 2, (0, 1))):
            b = button(pad, text, BLUE if r < 3 else CYAN, width=130, height=40)
            b.grid(row=r, column=col, padx=4, pady=4)
            b.bind("<ButtonPress-1>", lambda e, d=d: self.hold(d))
            b.bind("<ButtonRelease-1>", lambda e: self.release())
        self._rows(c, ["inv_l", "inv_r", "trim_l", "trim_r"])
        c = Card(tab, "SERVO  &  PUMP", ORANGE)
        c.grid(row=1, column=1, sticky="nsew", padx=4, pady=4)
        self.servo_label = KLabel(c, text="Servo: 90°", font=FONT_B)
        self.servo_label.pack()
        self.servo_slider = ctk.CTkSlider(c, from_=0, to=180, number_of_steps=180, command=self.servo_to, progress_color=ORANGE)
        self.servo_slider.set(90)
        self.servo_slider.pack(fill="x", padx=20, pady=4)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(pady=6)
        for a in (45, 90, 135):
            button(row, f"{a}°", ORANGE, lambda a=a: self.servo_to(a, True), width=80).pack(side="left", padx=4)
        button(row, "Sweep", PURPLE, self.start_sweep, width=80).pack(side="left", padx=4)
        KLabel(c, text="Pump test: nozzle into a container. Max 500 ms, 3 s cool-down.", text_color=YELLOW).pack(pady=(16, 4))
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack()
        button(row, "◆ Pulse 200 ms", BLUE, lambda: self.pump_test(200)).pack(side="left", padx=4)
        button(row, "◆ Pulse 500 ms", BLUE, lambda: self.pump_test(500)).pack(side="left", padx=4)
        button(row, "Pump OFF", RED, lambda: self.command("PUMP", 0)).pack(side="left", padx=4)
        self.test_view = KLabel(c, text="", font=("Consolas", 13), justify="left")
        self.test_view.pack(pady=14)

    def _tab_settings(self, tab):
        tab.grid_columnconfigure((0, 1), weight=1, uniform="s")
        tab.grid_rowconfigure(0, weight=1)
        cols = [ctk.CTkScrollableFrame(tab, fg_color=CARD) for _ in range(2)]
        for i, col in enumerate(cols):
            col.grid(row=0, column=i, sticky="nsew", padx=4, pady=4)
        layout = (("Motors & sensors", "Speed", "Cross line", "Line recovery", "Pump & mission", "STM32 options"),
                  ("PID base gains", "Gain limits & filter", "Adaptive rules", "Fire scan", "Aiming", "Mission"))
        assert sorted(layout[0] + layout[1]) == sorted(GROUPS)
        for col, groups in zip(cols, layout):
            for g in groups:
                KLabel(col, text=g.upper(), text_color=CYAN, font=FONT_B, anchor="w").pack(fill="x", padx=6, pady=(10, 2))
                self._rows(col, [p.name for p in PARAMS if p.group == g and p.name not in HIDDEN])

    def _tab_debug(self, tab):
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(fill="x")
        self.cmd_entry = ctk.CTkEntry(row, placeholder_text="command, e.g.  SET,kp,40   or   GET", width=320)
        self.cmd_entry.pack(side="left", padx=4, pady=4)
        self.cmd_entry.bind("<Return>", lambda e: self.manual_command())
        button(row, "Send", BLUE, self.manual_command, width=70).pack(side="left")
        self.show_tele = tk.BooleanVar(value=False)
        check_row(row, "show telemetry", self.show_tele).pack(side="left", padx=10)
        self.csv_btn = button(row, "● Record CSV", RED, self.toggle_csv)
        self.csv_btn.pack(side="right", padx=4)
        button(row, "Export last data", GRID, self.export_history).pack(side="right", padx=4)
        self.log_box = textbox(tab)
        self.log_box.pack(fill="both", expand=True, padx=4, pady=4)
        self.diag_label = KLabel(tab, text="", font=("Consolas", 12), anchor="w", justify="left")
        self.diag_label.pack(fill="x", padx=8)

    # ================= ACTIONS =================
    def say(self, text, color=YELLOW):
        self.message.configure(text=text, text_color=color)

    def event(self, text):
        line = f"{time.strftime('%H:%M:%S')}  {text}"
        append(self.events_box, line, 200)

    def refresh_ports(self):
        ports = available_ports()
        current = self.port_box.get()
        self.port_box.configure(values=ports + [WIFI_PORT])
        if not current or (current not in ports and current.upper().startswith("COM")):
            last = self.settings.get("last_port")
            self.port_box.set(last if last in ports else (ports[0] if ports else ""))

    def toggle_connection(self):
        if self.conn_state != "disconnected":
            self.link.disconnect()
            return
        port = self.port_box.get().strip()
        if not port:
            self.say("No serial port. Plug in the USB cable and press ⟳.", RED)
            return
        self.settings.set(last_port=port)
        self.conn_state = "connecting"
        self.connect_btn.configure(text="CANCEL")
        self.link.connect(port)

    def command(self, *parts, **kw):
        if not self.link.send(*parts, **kw):
            self.say("Not connected.", RED)
            return False
        return True

    def is_driving(self):
        return bool(self.tele) and self.tele.state_name not in ("WAIT_START", "COMPLETE", "NO_FIRE_FOUND", "ERROR", "TEST")

    def open_sensor_order(self):
        self.open_tab("Mission")
        self.mission.show_view("SENSORS")

    def open_tab(self, name):
        self.tabs.set(tr(name))
        self._on_tab()

    def stop_robot(self):
        self.release(send=False)
        self.sweeping = None
        sent = self.link.stop_robot()          # STOP goes first, before anything else
        if self.tuner and self.tuner.active:
            self.do_actions(self.tuner.finish("Stopped by user."))
        if sent:
            self.say("STOP sent.", RED)
        else:
            self.say("Not connected - use the robot's button or power switch.", RED)

    def start_mission(self):
        if self.tuner and self.tuner.active:
            return self.say("Abort the Smart Tuner first.")
        self.command("START")

    def start_tune_run(self):
        self.command("TUNE")

    def start_scan(self):
        if messagebox.askokcancel("Fire scan test", "The robot may turn and run the PUMP if it sees fire.\nIs the area ready?"):
            self.command("SCAN")

    def set_value(self, name, value, send=True):
        value = clamp(name, float(value))
        self.values[name] = value
        for row in self.rows.get(name, []):
            row.show(value)
        if send and self.link.connected:
            if self.robot_params and name not in self.robot_params:
                self.say(f"This robot has no setting '{name}' (STM32 only).", YELLOW)
            else:
                self.link.set_param(name, value)
        if name == "fire_th":
            self.charts[4].ref = value
        if hasattr(self, "mission"):
            self.mission.on_setting(name)

    def upload_all(self):
        if not self.link.connected:
            return self.say("Not connected.", RED)
        names = self.robot_params or {p.name for p in PARAMS[:ARDUINO_COUNT]}
        for p in PARAMS:
            if p.name in names:
                self.link.set_param(p.name, self.values[p.name])
        self.say("Uploading all settings... then press 'Save to robot EEPROM'.", GREEN)

    def factory_defaults(self):
        if not messagebox.askokcancel("Defaults", "Replace all settings with factory defaults?"):
            return
        if self.link.connected:
            self.command("DEF", timeout=1.0)
        else:
            for p in PARAMS:
                self.set_value(p.name, p.default)

    def save_profile(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Profile", "*.json")], initialfile="firebot_profile.json")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.values, f, indent=2)
            self.say(f"Profile saved: {path}", GREEN)

    def load_profile(self, path=None):
        path = path or filedialog.askopenfilename(filetypes=[("Profile", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            items = {k: float(v) for k, v in data.items() if k in BY_NAME}
            if not items:
                raise ValueError("no known settings in this file")
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            return self.say(f"Cannot load profile: {exc}", RED)
        for k, v in items.items():
            self.set_value(k, v)
        self.say(f"Loaded {len(items)} settings" + (" and sent to robot." if self.link.connected else " (offline)."), GREEN)

    # ---- testing ----
    def need_test(self):
        if not self.tele or not self.link.connected:
            self.say("Not connected.", RED)
        elif self.tele.state != 10:
            self.say("Press 'Enter TEST mode' first.")
        else:
            return True
        return False

    def hold(self, direction):
        if self.need_test():
            self.test_dir = direction
            self._send_motor()

    def _send_motor(self):
        if self.test_dir:
            s = int(self.test_speed.get())
            self.link.send("MOT", self.test_dir[0] * s, self.test_dir[1] * s, key="mot", retries=1)

    def release(self, send=True):
        if self.test_dir and send:
            self.link.send("MOT", 0, 0, key="mot")
        self.test_dir = None

    def servo_to(self, angle, move_slider=False):
        angle = int(float(angle))
        if move_slider:
            self.servo_slider.set(angle)
        self.servo_label.configure(text=f"Servo: {angle}°")
        if self.need_test():
            self.link.send("SRV", angle, key="srv")

    def pump_test(self, ms):
        if self.need_test() and messagebox.askokcancel("Pump test", f"Run the pump for {ms} ms?"):
            self.command("PUMP", ms, retries=2)

    def start_sweep(self):
        if not self.link.connected or not self.tele:
            return self.say("Not connected.", RED)
        if self.tele.state != 10:
            self.command("TEST", 1)
        self.sweep_radar.sweep.clear()
        angles = list(range(int(self.values["scan_lo"]), int(self.values["scan_hi"]) + 1, 5))
        self.sweeping = dict(angles=angles, i=-1, at=time.monotonic() + 0.4, readings=[])

    def _step_sweep(self):
        s = self.sweeping
        if not s or time.monotonic() < s["at"]:
            return
        if s["i"] >= 0 and self.tele:
            a = s["angles"][s["i"]]
            if self.tele.state != 10:
                self.sweeping = None
                return self.say("Sweep cancelled: robot is not in TEST mode.", RED)
            low = self.values["fire_low"] > 0.5
            self.sweep_radar.sweep[a] = 1023 - self.tele.flame if low else self.tele.flame
        s["i"] += 1
        if s["i"] >= len(s["angles"]):
            best = max(self.sweep_radar.sweep, key=self.sweep_radar.sweep.get)
            self.sweeping = None
            self.link.send("SRV", int(self.values["noz_ang"]), key="srv")
            return self.say(f"Sweep done. Strongest reading at {best}°.", GREEN)
        self.link.send("SRV", s["angles"][s["i"]], key="srv")
        s["at"] = time.monotonic() + 0.3

    # ---- calibration ----
    def record(self, key, seconds, callback):
        if not self.link.connected:
            return self.say("Not connected.", RED)
        self.recording[key] = (time.monotonic() + seconds, [], callback)
        self.say(f"Recording {seconds:.0f} s...")

    def flame_record(self, kind):
        def done(samples):
            vals = [t.flame for t in samples]
            if len(vals) < 10:
                return self.say("Too few samples.", RED)
            self.flame_data[kind] = (min(vals), sum(vals) / len(vals), max(vals))
            text = "   ".join(f"{k}: min {v[0]} avg {v[1]:.0f} max {v[2]}" for k, v in self.flame_data.items())
            self.flame_suggest = None
            if len(self.flame_data) == 2:
                n, f = self.flame_data["none"], self.flame_data["fire"]
                low = f[1] < n[1]
                fire_edge, none_edge = (f[2], n[0]) if low else (f[0], n[2])
                gap = none_edge - fire_edge if low else fire_edge - none_edge
                if gap <= 15:
                    text += "\nReadings overlap or are too close: shield the sensor and repeat."
                else:
                    self.flame_suggest = (int(low), int((fire_edge + none_edge) / 2))
                    text += f"\nSuggested: fire_low = {int(low)}, fire_th = {self.flame_suggest[1]}  (gap {gap}). Press Apply."
            self.flame_result.configure(text=text)
            self.say("Flame recording finished.", GREEN)
        self.record("flame", 4, done)

    def flame_apply(self):
        if not self.flame_suggest:
            return self.say("Record both NO FIRE and WITH FIRE first (with a clear gap).")
        self.set_value("fire_low", self.flame_suggest[0])
        self.set_value("fire_th", self.flame_suggest[1])
        self.say("Applied. Press 'Save to robot EEPROM'.", GREEN)

    def check_floor(self):
        if not self.tele or not self.link.connected:
            return self.say("Not connected.", RED)
        count = sensor_count(self.values)
        n = bin(self.tele.mask & ((1 << count) - 1)).count("1")
        if n >= count - 1:
            self.set_value("line_level", 1 - self.values["line_level"])
            text = f"{n} sensors claimed a line on bare floor, so the level was flipped. Check again."
        elif n == 0:
            text = f"Correct: no sensor sees a line on the floor. Now slide the line under S1..S{count}."
        else:
            text = f"{n} sensor(s) still see a line: adjust their potentiometer or height."
        self.line_result.configure(text=text)

    # ---- comparison / analysis / tuner ----
    def compare(self, adaptive):
        if not self.tele or self.tele.state not in (1, 2):
            return self.say("The robot must be following the line (press TUNE RUN).")
        self.set_value("adapt", adaptive)
        name = "ADAPTIVE" if adaptive else "FIXED"

        def done(samples):
            m = metrics(samples[len(samples) // 10:])
            if not m:
                return self.say("Not enough line-following data.", RED)
            self.compare_data[name] = m
            lines = [f"{'mode':10}{'rms err':>9}{'peak':>7}{'zigzag/s':>10}{'lost':>6}{'avg speed':>11}"]
            for k, v in self.compare_data.items():
                lines.append(f"{k:10}{v['rms']:9.3f}{v['peak']:7.2f}{v['zigzag']:10.2f}{v['lost']:6d}{v['speed']:11.0f}")
            replace(self.compare_box, "\n".join(lines))
            self.say(f"{name} recorded.", GREEN)
        self.record("compare", 10, done)

    def analyse(self):
        if not self.history:
            return self.say("No data yet.")
        end = self.history[-1].ms
        m = metrics([t for t in self.history if end - t.ms <= 10000])
        head = "" if not m else (f"rms {m['rms']:.2f}  peak {m['peak']:.2f}  zig-zag {m['zigzag']:.1f}/s  "
                                 f"lost {m['lost']}  speed {m['speed']:.0f}\n\n")
        replace(self.advice_box, head + "\n\n".join("• " + a for a in advice(m, self.values)))

    def start_tuner(self):
        if not self.link.connected or not self.tele:
            return self.say("Not connected.", RED)
        if self.tele.state not in (0, 7, 8, 9):
            return self.say("Press STOP first, put the robot on the line, then start tuning.")
        try:
            trial = max(3.0, min(60.0, float(self.trial_entry.get())))
            trials = max(3, min(100, int(self.max_entry.get())))
        except ValueError:
            return self.say("Trial time and max trials must be numbers.", RED)
        names = [n for n, v in self.tune_vars.items() if v.get()]
        if not names:
            return self.say("Tick at least one setting to tune.")
        if not messagebox.askokcancel("Smart Tuner", "The robot will START DRIVING and follow the line without stopping at cross lines.\nContinue?"):
            return
        self.tuner = SmartTuner(self.values, names, trial_s=trial, max_trials=trials)
        replace(self.tune_log, "")
        self.do_actions(self.tuner.start())

    def abort_tuner(self):
        if self.tuner and self.tuner.active:
            self.do_actions(self.tuner.finish("Aborted by user."))

    def do_actions(self, actions):
        for a in actions:
            if a[0] == "set":
                self.set_value(a[1], a[2])
            elif a[0] == "run":
                self.link.send("TUNE")
            elif a[0] == "stop":
                self.link.send("STOP")
            elif a[0] == "log":
                append(self.tune_log, a[1])
            elif a[0] == "done":
                append(self.tune_log, a[1])
                self.say("Smart Tuner finished.", GREEN)

    def draw_cost(self):
        c = self.cost_canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        c.create_text(10, 12, text="Cost per trial (lower is better, red = line lost)", fill=TEXT, anchor="w")
        if not self.tuner or not self.tuner.history:
            return
        finite = [x for _, _, x in self.tuner.history if x != float("inf")]
        top = max(finite or [1]) * 1.15
        bw = min(46, (w - 20) / len(self.tuner.history))
        best = min(finite) if finite else None
        for k, (n, _, score) in enumerate(self.tuner.history):
            lost = score == float("inf")
            height = (h - 45) * (1 if lost else score / top)
            x = 10 + k * bw
            color = RED if lost else GREEN if score == best else BLUE
            c.create_rectangle(x + 2, h - 18 - height, x + bw - 2, h - 18, fill=color, outline="")
            c.create_text(x + bw / 2, h - 9, text=str(n), fill=DIM, font=("Consolas", 8))

    # ---- graphs / logging ----
    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.configure(text="Resume" if self.paused else "Pause")

    def clear_graphs(self):
        for c in self.charts + [self.mini]:
            c.data.clear()
        self.history.clear()

    def set_window(self, value):
        for c in self.charts:
            c.window = float(value)

    def manual_command(self):
        parts = [p.strip() for p in self.cmd_entry.get().replace(" ", ",").split(",") if p.strip()]
        if not parts:
            return
        parts[0] = parts[0].upper()
        text = ",".join(parts)
        if len(text) > 36 or any(ch in text for ch in "$*") or not text.isascii():
            return self.say("Invalid command.", RED)
        if parts[0] == "STOP":
            self.stop_robot()
        else:
            self.command(*parts)
        self.cmd_entry.delete(0, "end")

    CSV_FIELDS = list(proto.Telemetry.__dataclass_fields__)

    def toggle_csv(self):
        if self.csv_file:
            self.csv_file.close()
            self.csv_file = self.csv_writer = None
            self.csv_btn.configure(text="● Record CSV")
            return self.say("CSV saved.", GREEN)
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=time.strftime("firebot_%Y%m%d_%H%M%S.csv"))
        if path:
            self.start_csv(path)

    def start_csv(self, path):
        try:
            self.csv_file = open(path, "w", newline="", encoding="utf-8")
        except OSError as exc:
            return self.say(f"Cannot write file: {exc}", RED)
        self.csv_writer = csv.writer(self.csv_file)
        self.csv_writer.writerow(["state_name", "error_name"] + self.CSV_FIELDS)
        self.csv_btn.configure(text="■ Stop recording")

    def export_history(self):
        if not self.history:
            return self.say("No data yet.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="firebot_history.csv")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["state_name", "error_name"] + self.CSV_FIELDS)
            for t in self.history:
                w.writerow([t.state_name, t.error_name] + [getattr(t, n) for n in self.CSV_FIELDS])
        self.say(f"Exported {len(self.history)} rows.", GREEN)

    # ================= LOOPS =================
    def _poll(self):
        try:
            for _ in range(400):
                self._handle(self.link.events.get_nowait())
        except queue.Empty:
            pass
        finally:
            self.after(20, self._poll)

    def _handle(self, ev):
        kind = ev[0]
        if kind == "tele":
            t = ev[1]
            self.tele = t
            self.dirty = True
            self.mission.on_tele(t)
            self.history.append(t)
            for samples in (r[1] for r in self.recording.values()):
                samples.append(t)
            if not self.paused:
                s = t.ms / 1000.0
                self.mini.push(s, (t.err,))
                for chart, values in zip(self.charts, ((t.pos, t.err), (t.p, t.i, t.d, t.corr), (t.kp, t.ki, t.kd),
                                                       (t.pwm_l, t.pwm_r, t.base), (t.flame,))):
                    chart.push(s, values)
            key = (t.state, t.cross, t.spray, t.error)
            if key != self.last_state:
                self.event(f"{t.state_name}  cross={t.cross} spray={t.spray}" + (f"  reason={t.error_name}" if t.error else ""))
                self.last_state = key
            if self.csv_writer:
                self.csv_writer.writerow([t.state_name, t.error_name] + [getattr(t, n) for n in self.CSV_FIELDS])
            if self.tuner and self.tuner.active:
                acts = self.tuner.feed(t)
                if acts:
                    self.do_actions(acts)
                    self.draw_cost()
            if self.show_tele.get():
                append(self.log_box, "RX " + ev[2])
        elif kind == "line":
            append(self.log_box, f"{ev[1]} {ev[2]}")
        elif kind == "param":
            if ev[1] in BY_NAME:
                self.robot_params.add(ev[1])
                if not self.link.has_queued("p:" + ev[1]):
                    self.set_value(ev[1], ev[2], send=False)
        elif kind == "params_done":
            self.say(f"Settings read from robot ({ev[1]}).", GREEN)
            self.mission.on_params()
        elif kind == "mission":
            self.mission.on_status(ev[1])
            self.last_mission = ev[1]
        elif kind == "mstep":
            self.mission.on_step(ev[1])
        elif kind == "info":
            self.robot_params.clear()
            if not ARDUINO_COUNT <= ev[2] <= len(PARAMS):      # new settings are only ever appended
                messagebox.showwarning("Version mismatch", "Firmware and GUI have different settings. Upload the firmware from this package.")
        elif kind == "ack":
            parts, code = ev[1], ev[2]
            if code:
                reason = proto.ACKS[code] if code < len(proto.ACKS) else str(code)
                self.say(f"Robot refused {','.join(parts)}: {reason}", RED)
                if parts[0] == "TUNE" and self.tuner and self.tuner.active:
                    self.do_actions(self.tuner.finish("Robot refused to start.", keep=False))
            else:
                self.mission.on_ack(parts)
                if parts[0] not in ("MOT", "SRV"):
                    self.say(f"OK: {','.join(parts)}", GREEN)
        elif kind == "fail":
            self.say(f"No answer to {','.join(ev[1])} - check the cable.", RED)
        elif kind == "status":
            self.conn_state = ev[1]
            color = {"connected": GREEN, "connecting": YELLOW, "disconnected": RED}[ev[1]]
            self.dot.configure(text="● " + ev[1].capitalize(), text_color=color)
            self.connect_btn.configure(text={"connected": "DISCONNECT", "connecting": "CANCEL", "disconnected": "CONNECT"}[ev[1]])
            self.say(ev[2], color)
            self.event(ev[2])
            if ev[1] == "disconnected":
                self.robot_params.clear()
                self.tele = None
                self.mission.on_disconnect()
                self.last_state = None
                self.recording.clear()
                self.sweeping = None
                self.test_dir = None
                if self.tuner and self.tuner.active:
                    self.tuner.active = False
                    append(self.tune_log, "Connection lost - tuning cancelled (the robot stops by itself).")
                self.last_mission = None
                self.state_label.configure(text="OFFLINE", fg_color="#475569")

    def _periodic(self):
        """Timers that must run even without telemetry."""
        try:
            self._send_motor()
            self._step_sweep()
            now = time.monotonic()
            for key, (end, samples, callback) in list(self.recording.items()):
                if now >= end:
                    del self.recording[key]
                    callback(samples)
            s = self.link.stats
            if self.link.connected:
                self.stats_label.configure(text=f"telemetry {s['hz']:4.1f} Hz\nping      {s['ping']:4.0f} ms\n"
                                                f"bad {s['bad']}  lost {s['lost']}\nretries {s['retries']}  failed {s['failed']}")
            else:
                self.stats_label.configure(text="")
        finally:
            self.after(120, self._periodic)

    def _draw(self):
        try:
            t = self.tele
            if t and self.dirty:
                self.dirty = False
                self._show(t)
            if self.current_tab() == "Graphs" and not self.paused:
                self.charts[4].ref = self.values["fire_th"]
                for c in self.charts:
                    c.redraw()
            elif self.current_tab() == "Dashboard":
                self.mini.redraw()
        finally:
            self.after(66, self._draw)

    def _show(self, t):
        self.state_label.configure(text=t.state_name, fg_color=STATE_COLORS[t.state])
        ms = getattr(self, "last_mission", None)
        if t.flags & proto.F_TUNE:
            goal = "tune run"
        elif ms is not None:
            goal = f"{'RED' if ms.side else 'BLUE'}, step {ms.step}/{ms.m_steps}"
        else:
            goal = f"target {int(self.values['target'])}"
        self.info_label.configure(text=f"Error: {t.error_name}     Cross: {t.cross} ({goal})     Sprays: {t.spray}",
                                  text_color=RED if t.error else TEXT)
        for bit, (chip, color) in self.chips.items():
            on = bool(t.flags & bit)
            chip.configure(fg_color=color if on else GRID, text_color="white" if on else DIM)
        tab = self.current_tab()
        fire = bool(t.flags & proto.F_FLAME)
        v = self.values
        if tab == "Dashboard":
            self.sensor_view.show(t.mask, t.pos, t.mask != 0, sensor_count(v))
            self.radar.show(t.servo, t.flame, fire, v["fire_th"], v["fire_low"] > 0.5, v["left_hi"] > 0.5)
            self.bar_l.show(t.pwm_l)
            self.bar_r.show(t.pwm_r)
            self.readout.configure(text=(
                f"position {t.pos:+.2f}   error {t.err:+.2f}\n\n"
                f"P {t.p:+7.1f}\nI {t.i:+7.1f}\nD {t.d:+7.1f}\ncorrection {t.corr:+.1f}\n\n"
                f"Kp {t.kp:6.2f}\nKi {t.ki:6.2f}\nKd {t.kd:6.2f}\nbase speed {t.base}"))
        elif tab == "Calibration":
            self.sweep_radar.show(t.servo, t.flame, fire, v["fire_th"], v["fire_low"] > 0.5, v["left_hi"] > 0.5)
        elif tab == "Testing":
            self.test_view.configure(text=(
                f"sensors S{sensor_count(v)}..S1 : {' '.join('■' if t.sensor(i) else '□' for i in range(sensor_count(v)))}\n"
                f"flame A0      : {t.flame}  {'FIRE' if fire else ''}\n"
                f"servo         : {t.servo}°\n"
                f"motors L / R  : {t.pwm_l} / {t.pwm_r}\n"
                f"pump          : {'ON' if t.flags & proto.F_PUMP else 'off'}"))
        elif tab == "Debug & Log":
            s = self.link.stats
            self.diag_label.configure(text=f"robot time {t.ms / 1000:.1f} s   worst control step {t.loop_us} us (budget 5000)   "
                                           f"lines {s['rx']}   telemetry age {s['age'] * 1000:.0f} ms")

    def on_close(self):
        if self.tuner and self.tuner.active:
            self.do_actions(self.tuner.finish("Application closed."))
            time.sleep(0.3)
        if self.csv_file:
            self.csv_file.close()
        self.link.disconnect()
        self.destroy()
