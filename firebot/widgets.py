"""Light-weight canvas widgets (much faster than redrawing plotting libraries)."""
import math
import tkinter as tk
from collections import deque

import customtkinter as ctk

from .kwidgets import KLabel

BG, CARD, GRID, TEXT, DIM = "#0b1020", "#151c33", "#2a3354", "#e8ecff", "#8b95bd"
RED, GREEN, BLUE, YELLOW, PURPLE, CYAN, ORANGE, PINK = (
    "#ff4d6d", "#2ee59d", "#4d9fff", "#ffd23f", "#a78bfa", "#22d3ee", "#ff9f43", "#f472b6")


def canvas(parent, **kw):
    kw.setdefault("bg", CARD)
    return tk.Canvas(parent, highlightthickness=0, **kw)


class Card(ctk.CTkFrame):
    def __init__(self, parent, title, color=BLUE, **kw):
        super().__init__(parent, fg_color=CARD, corner_radius=12, **kw)
        KLabel(self, text=title, text_color=color, font=("Segoe UI", 13, "bold"),
                     anchor="w").pack(fill="x", padx=12, pady=(8, 2))


class StripChart(tk.Canvas):
    """series = [(name, color)], data = (time_s, [values])"""

    def __init__(self, parent, title, series, yrange=None, height=150):
        super().__init__(parent, bg=CARD, highlightthickness=0, height=height, width=300)
        self.title, self.series, self.yrange = title, series, yrange
        self.data = deque(maxlen=3000)
        self.window = 10.0
        self.ref = None                # optional horizontal reference line

    def push(self, t, values):
        if self.data and t < self.data[-1][0]:
            self.data.clear()          # robot restarted
        self.data.append((t, values))

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 60 or h < 40:
            return
        left, top, bottom = 46, 24, h - 8
        pts = []
        if self.data:
            t1 = self.data[-1][0]
            t0 = t1 - self.window
            for item in reversed(self.data):
                if item[0] < t0:
                    break
                pts.append(item)
            pts.reverse()
        if self.yrange:
            lo, hi = self.yrange
        else:
            vals = [v for _, vs in pts for v in vs] or [0]
            if self.ref is not None:
                vals.append(self.ref)
            lo, hi = min(vals), max(vals)
            pad = max((hi - lo) * 0.12, 1.0)
            lo, hi = lo - pad, hi + pad
        def ys(v):
            return bottom - (max(lo, min(hi, v)) - lo) / (hi - lo) * (bottom - top)
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            y = ys(v)
            self.create_line(left, y, w - 6, y, fill=GRID)
            self.create_text(left - 4, y, text=f"{v:.1f}" if hi - lo < 20 else f"{v:.0f}",
                             fill=DIM, anchor="e", font=("Consolas", 8))
        if self.ref is not None:
            self.create_line(left, ys(self.ref), w - 6, ys(self.ref), fill=RED, dash=(5, 3))
        self.create_text(8, 11, text=self.title, fill=TEXT, anchor="w", font=("Segoe UI", 10, "bold"))
        x = w - 8
        latest = pts[-1][1] if pts else None
        for n in range(len(self.series) - 1, -1, -1):
            name, color = self.series[n]
            label = f"{name} {latest[n]:.1f}" if latest else name
            item = self.create_text(x, 11, text=label, fill=color, anchor="e", font=("Consolas", 9, "bold"))
            x = self.bbox(item)[0] - 12
        if len(pts) < 2:
            return
        stride = max(1, len(pts) // max(1, int(w - left)))
        shown = pts[::stride]
        t1 = pts[-1][0]
        xs = [w - 6 - (t1 - t) / self.window * (w - 6 - left) for t, _ in shown]
        for n, (_, color) in enumerate(self.series):
            line = []
            for x_, (_, vs) in zip(xs, shown):
                line += (x_, ys(vs[n]))
            self.create_line(*line, fill=color, width=2)


class SensorView(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=CARD, highlightthickness=0, height=135, width=420)
        self.last = None

    def show(self, mask, pos, seen_any, count=5):
        """count = number of line sensors (5 or 8). pos is always -2..+2 (the firmware scales 8 sensors to it).
        mask bit0 = far LEFT; the far RIGHT sensor is named S1."""
        w = max(self.winfo_width(), 200)
        key = (mask, round(pos, 2), seen_any, w, count)
        if key == self.last:
            return
        self.last = key
        self.delete("all")
        gap = w / count
        r = min(26, gap * 0.42)
        for i in range(count):
            x = gap * (i + 0.5)
            on = mask >> i & 1
            self.create_oval(x - r, 34 - r, x + r, 34 + r, fill=GREEN if on else "#242d4d", outline=CYAN, width=2)
            # S1 = far RIGHT sensor (the robot's pin labels): left to right the circles read S{count}..S1
            self.create_text(x, 34, text=f"S{count - i}", fill=BG if on else DIM,
                             font=("Segoe UI", 13 if count <= 5 else 11, "bold"))
        a, b = gap * 0.5, gap * (count - 0.5)
        self.create_line(a, 95, b, 95, fill=GRID, width=8, capstyle="round")
        for k in range(-2, 3):
            x = a + (k + 2) / 4 * (b - a)
            self.create_text(x, 118, text=f"{k:+d}" if k else "0", fill=DIM)
        x = a + (pos + 2) / 4 * (b - a)
        self.create_oval(x - 10, 85, x + 10, 105, fill=YELLOW if seen_any else RED, outline="")


class Bar(tk.Canvas):
    """Signed motor bar, -255..255."""

    def __init__(self, parent, label, color):
        super().__init__(parent, bg=CARD, highlightthickness=0, width=90, height=190)
        self.label, self.color, self.last = label, color, None

    def show(self, v):
        w, h = max(self.winfo_width(), 60), max(self.winfo_height(), 120)
        if (v, w, h) == self.last:
            return
        self.last = (v, w, h)
        self.delete("all")
        top, bot = 22, h - 22
        mid = (top + bot) / 2
        self.create_rectangle(w / 2 - 20, top, w / 2 + 20, bot, fill="#242d4d", outline="")
        y = mid - v / 255 * (bot - top) / 2
        self.create_rectangle(w / 2 - 20, min(mid, y), w / 2 + 20, max(mid, y), fill=self.color if v >= 0 else RED, outline="")
        self.create_line(w / 2 - 26, mid, w / 2 + 26, mid, fill=TEXT)
        self.create_text(w / 2, 10, text=self.label, fill=TEXT, font=("Segoe UI", 10, "bold"))
        self.create_text(w / 2, h - 10, text=f"{v:+d}", fill=TEXT, font=("Consolas", 11, "bold"))


class FlameRadar(tk.Canvas):
    """Servo direction plus flame strength; also keeps a sweep plot (angle -> strength)."""

    def __init__(self, parent, width=300, height=190):
        super().__init__(parent, bg=CARD, highlightthickness=0, width=width, height=height)
        self.sweep = {}
        self.last = None

    def show(self, angle, flame, fire, th, low, left_hi, force=False):
        w, h = max(self.winfo_width(), 200), max(self.winfo_height(), 150)
        key = (angle, flame // 4, fire, th, w, h, len(self.sweep))
        if key == self.last and not force:
            return
        self.last = key
        self.delete("all")
        cx, cy = w / 2, h - 28
        r = min(w / 2 - 20, h - 50)

        def xy(a, k):
            screen = a if left_hi else 180 - a     # 180 = left side of the screen
            rad = math.radians(screen)
            return cx + math.cos(rad) * r * k, cy - math.sin(rad) * r * k
        for k in (0.33, 0.66, 1.0):
            self.create_arc(cx - r * k, cy - r * k, cx + r * k, cy + r * k, start=0, extent=180, style="arc", outline=GRID)
        for a in (0, 45, 90, 135, 180):
            self.create_line(cx, cy, *xy(a, 1), fill=GRID)
            self.create_text(*xy(a, 1.12), text=str(a), fill=DIM, font=("Consolas", 8))
        if len(self.sweep) > 1:
            poly = [cx, cy]
            for a in sorted(self.sweep):
                poly += xy(a, self.sweep[a] / 1023)
            poly += [cx, cy]
            self.create_polygon(*poly, fill="#5a2a3a", outline=ORANGE, width=2)
        strength = 1023 - flame if low else flame
        self.create_line(cx, cy, *xy(angle, max(0.15, strength / 1023)), fill=RED if fire else CYAN, width=5, capstyle="round")
        self.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, fill=TEXT, outline="")
        self.create_text(w / 2, h - 10, fill=RED if fire else TEXT, font=("Segoe UI", 11, "bold"),
                         text=f"servo {angle}°   A0 = {flame}   th {int(th)}   {'FIRE' if fire else 'no fire'}")
