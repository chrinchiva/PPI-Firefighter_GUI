"""Mission tab: edit the table, send it to the robot, read it back (model: missiontable.py)."""
from tkinter import filedialog

import customtkinter as ctk

from .kwidgets import KLabel
from .missiontable import (ACTIONS, DEFAULT_ROWS, DEFAULT_USED, DIRS, FIELDS, IFOUT, LINES, MAX_STEPS, PRESETS,
                           SIDE_TEXT, clamp_row, describe, row_command, table_from_json, table_to_json)
from .ui import FONT_B, button, check_row
from .widgets import BG, BLUE, CARD, CYAN, GREEN, ORANGE, RED, TEXT, YELLOW


# ---------------------------------------------------------------- the tab
class MissionTab:
    HEAD = ("#", "ON", "LINE", "ACTION", "DIR", "ADV ms", "WAIT ms", "IF FIRE OUT", "ALT DIR", "GO TO")

    def __init__(self, app, tab):
        self.app = app
        self.rows = [list(r) for r in DEFAULT_ROWS]          # what the table shows
        self.cells = []
        self.loading = False
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        self._top(tab)
        self._table(tab)
        self._bottom(tab)
        self.refresh()

    # ----- layout -----
    def _top(self, tab):
        bar = ctk.CTkFrame(tab, fg_color=CARD, corner_radius=10)
        bar.grid(row=0, column=0, sticky="ew", padx=4, pady=(4, 2))
        KLabel(bar, text="SIDE", text_color=CYAN, font=FONT_B).pack(side="left", padx=(12, 8), pady=8)
        self.blue = button(bar, "BLUE  (Team A)", BLUE, lambda: self.set_side(0), width=130)
        self.blue.pack(side="left", padx=2)
        self.red = button(bar, "RED  (Team B, mirror)", RED, lambda: self.set_side(1), width=170)
        self.red.pack(side="left", padx=2)
        KLabel(bar, text="Start at count").pack(side="left", padx=(18, 4))
        self.start_at = ctk.CTkOptionMenu(bar, values=[str(i) for i in range(1, MAX_STEPS + 1)], width=64,
                                          command=lambda v: self.app.set_value("start_at", int(v)))
        self.start_at.pack(side="left")
        self.on_fire_var = ctk.BooleanVar(value=False)
        self.alt_var = ctk.BooleanVar(value=True)
        check_row(bar, "robot already on fire line", self.on_fire_var,
                  lambda: self.app.set_value("on_fire", int(self.on_fire_var.get()))).pack(side="left", padx=(18, 4))
        check_row(bar, "skip rest after a fire is out (ALT)", self.alt_var,
                  lambda: self.app.set_value("alt_en", int(self.alt_var.get()))).pack(side="left", padx=4)
        self.side_text = KLabel(bar, text=SIDE_TEXT[0], text_color=BLUE, font=FONT_B)
        self.side_text.pack(side="right", padx=12)

    def _table(self, tab):
        box = ctk.CTkScrollableFrame(tab, fg_color=CARD)
        box.grid(row=1, column=0, sticky="nsew", padx=4, pady=2)
        for c, h in enumerate(self.HEAD):
            KLabel(box, text=h, text_color=CYAN, font=FONT_B).grid(row=0, column=c, padx=4, pady=(4, 6))
        for i in range(MAX_STEPS):
            cells = {}
            KLabel(box, text=str(i + 1), font=FONT_B).grid(row=i + 1, column=0, padx=4, pady=2)
            cells["on"] = ctk.CTkSwitch(box, text="", width=46, progress_color=GREEN, command=lambda i=i: self._edit(i))
            cells["on"].grid(row=i + 1, column=1, padx=4)
            for col, (name, values, width) in enumerate((("line", LINES, 84), ("act", ACTIONS, 84), ("dir", DIRS, 90)), 2):
                cells[name] = ctk.CTkOptionMenu(box, values=list(values), width=width, command=lambda v, i=i: self._edit(i))
                cells[name].grid(row=i + 1, column=col, padx=4, pady=2)
            for col, name in ((5, "adv"), (6, "wait")):
                cells[name] = ctk.CTkEntry(box, width=62, justify="center")
                cells[name].grid(row=i + 1, column=col, padx=4)
                cells[name].bind("<FocusOut>", lambda e, i=i: self._edit(i))
                cells[name].bind("<Return>", lambda e, i=i: self._edit(i))
            cells["ifout"] = ctk.CTkOptionMenu(box, values=list(IFOUT), width=84, command=lambda v, i=i: self._edit(i))
            cells["ifout"].grid(row=i + 1, column=7, padx=4)
            cells["altdir"] = ctk.CTkOptionMenu(box, values=list(DIRS), width=90, command=lambda v, i=i: self._edit(i))
            cells["altdir"].grid(row=i + 1, column=8, padx=4)
            cells["goto"] = ctk.CTkEntry(box, width=62, justify="center")
            cells["goto"].grid(row=i + 1, column=9, padx=4)
            cells["goto"].bind("<FocusOut>", lambda e, i=i: self._edit(i))
            cells["goto"].bind("<Return>", lambda e, i=i: self._edit(i))
            self.cells.append(cells)

    def _bottom(self, tab):
        self.help = ctk.CTkTextbox(tab, fg_color=BG, font=("Consolas", 12), height=170, wrap="none")
        self.help.grid(row=2, column=0, sticky="ew", padx=4, pady=2)
        bar = ctk.CTkFrame(tab, fg_color="transparent")
        bar.grid(row=3, column=0, sticky="ew", padx=4, pady=(2, 4))
        KLabel(bar, text="Steps used").pack(side="left", padx=(6, 4))
        self.used = ctk.CTkOptionMenu(bar, values=[str(i) for i in range(1, MAX_STEPS + 1)], width=64, command=self._used)
        self.used.pack(side="left")
        self.preset = ctk.CTkOptionMenu(bar, values=list(PRESETS), width=190, command=self.apply_preset)
        self.preset.pack(side="left", padx=8)
        button(bar, "Send table", GREEN, self.send, width=100).pack(side="left", padx=2)
        button(bar, "Read table", "#1f2a4d", self.read, width=100).pack(side="left", padx=2)
        button(bar, "Default table", "#1f2a4d", self.default, width=110).pack(side="left", padx=2)
        button(bar, "Save file", "#1f2a4d", self.save_file, width=90).pack(side="left", padx=2)
        button(bar, "Load file", "#1f2a4d", self.load_file, width=90).pack(side="left", padx=2)
        button(bar, "SKIP this step", ORANGE, lambda: self.app.command("MSKIP"), width=130).pack(side="right", padx=2)
        button(bar, "JUMP to start count", YELLOW, lambda: self.app.command("MJUMP"), width=170).pack(side="right", padx=2)

    # ----- values <-> cells -----
    def _read_cell(self, i):
        c = self.cells[i]
        text = {"line": c["line"].get(), "act": c["act"].get(), "dir": c["dir"].get(),
                "ifout": c["ifout"].get(), "altdir": c["altdir"].get()}
        row = [int(c["on"].get()), LINES.index(text["line"]), ACTIONS.index(text["act"]), DIRS.index(text["dir"])]
        for name in ("adv", "wait"):
            row.append(self._number(c[name], self.rows[i][FIELDS.index(name)]))
        row += [IFOUT.index(text["ifout"]), DIRS.index(text["altdir"]), self._number(c["goto"], self.rows[i][8])]
        return list(clamp_row(row))

    @staticmethod
    def _number(entry, old):
        try:
            return int(float(entry.get().strip()))
        except ValueError:
            return old

    def _show_row(self, i):
        c, row = self.cells[i], clamp_row(self.rows[i])
        for w in c.values():                      # a greyed-out row can still be filled in
            w.configure(state="normal")
        (c["on"].select if row[0] else c["on"].deselect)()
        c["line"].set(LINES[row[1]])
        c["act"].set(ACTIONS[row[2]])
        c["dir"].set(DIRS[row[3]])
        c["ifout"].set(IFOUT[row[6]])
        c["altdir"].set(DIRS[row[7]])
        for name, value in (("adv", row[4]), ("wait", row[5]), ("goto", row[8])):
            c[name].delete(0, "end")
            c[name].insert(0, str(value))

    def _edit(self, i):
        if self.loading:
            return
        self.rows[i] = self._read_cell(i)
        self._show_row(i)                       # shows the clamped numbers
        self.describe()

    def _used(self, value):
        self.app.set_value("mis_steps", int(value))
        self.describe()

    def describe(self):
        side = int(self.app.values.get("side", 0))
        used = int(self.app.values.get("mis_steps", DEFAULT_USED))
        lines = [describe(self.rows[i], i + 1, side) for i in range(used)]
        lines += ["", f"After count {used} the mission is finished. Lines with the switch OFF are counted "
                      "but the robot drives straight."]
        self.help.configure(state="normal")
        self.help.delete("1.0", "end")
        self.help.insert("end", "\n".join(lines))
        self.help.configure(state="disabled")
        for i, cells in enumerate(self.cells):                # rows after "steps used" are never reached
            for w in cells.values():
                w.configure(state="normal" if i < used else "disabled")

    def refresh(self):
        """Redraw everything from the model and the settings (called after a read from the robot)."""
        self.loading = True
        try:
            for i in range(MAX_STEPS):
                self._show_row(i)
            v = self.app.values
            self.start_at.set(str(int(v.get("start_at", 1))))
            self.used.set(str(int(v.get("mis_steps", DEFAULT_USED))))
            self.on_fire_var.set(bool(v.get("on_fire", 0)))
            self.alt_var.set(bool(v.get("alt_en", 1)))
            side = int(v.get("side", 0))
            self.side_text.configure(text=SIDE_TEXT[side], text_color=RED if side else BLUE)
            self.blue.configure(border_width=0 if side else 3, border_color=TEXT)
            self.red.configure(border_width=3 if side else 0, border_color=TEXT)
        finally:
            self.loading = False
        self.describe()

    # ----- actions -----
    def set_side(self, side):
        self.app.set_value("side", side)
        self.refresh()

    def set_table(self, rows, used):
        self.rows = [list(clamp_row(r)) for r in rows]
        self.app.set_value("mis_steps", used)
        self.refresh()

    def apply_preset(self, name):
        rows, used = PRESETS[name]
        self.set_table(rows, used)

    def default(self):
        self.apply_preset("Both fires (default)")
        self.preset.set("Both fires (default)")

    def send(self):
        if not self.app.link.connected:
            return self.app.say("Not connected.", RED)
        for i, row in enumerate(self.rows):
            self.app.link.send(*row_command(i, row), key=f"m{i}", timeout=0.5)
        self.app.set_value("mis_steps", int(self.used.get()))
        self.app.say("Table sent. Press 'Save to robot EEPROM' to keep it after power off.", GREEN)

    def read(self):
        if not self.app.link.connected:
            return self.app.say("Not connected.", RED)
        if self.app.robot_params and "mis_steps" not in self.app.robot_params:
            return self.app.say("This robot has no mission table (STM32 firmware).", YELLOW)
        self.app.link.send("MGET", key="mget", timeout=1.5)

    def on_row(self, index, row):
        """A row arrived from the robot."""
        self.rows[index] = list(row)
        self._show_row(index)
        self.describe()

    def on_done(self):
        self.refresh()
        self.app.say("Mission table read from the robot.", GREEN)

    def save_file(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Mission table", "*.json")],
                                            initialfile="mission_table.json")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(table_to_json(self.rows, int(self.used.get()), int(self.app.values.get("side", 0))))
            self.app.say(f"Saved {path}", GREEN)

    def load_file(self):
        path = filedialog.askopenfilename(filetypes=[("Mission table", "*.json")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                rows, used, side = table_from_json(f.read())
        except (OSError, ValueError) as exc:
            return self.app.say(str(exc), RED)
        self.app.set_value("side", side)
        self.set_table(rows, used)
        self.app.say("Table loaded. Press 'Send table' to give it to the robot.", GREEN)


def build_mission(app, tab):
    app.mission = MissionTab(app, tab)
