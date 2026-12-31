"""The competition field at any size: geometry, the route of the mission table, and the picture.  No Tk code here.

The sample is the Rev B field of firmware/sim/sim.cpp (two mirrored lanes, 4000 x 4000 mm).  For another size every
position is scaled with the width / length.  What the robot touches keeps its real size: 38 mm tape, 250 mm stop
bars, 600 mm Safe Zone; curves stay true circles.  Lane coordinates are mm, x from the outer edge, y from the start edge.
"""
from dataclasses import dataclass
from math import cos, radians, sin, sqrt

from PIL import Image, ImageDraw, ImageFont

from core.i18n import say, tr

from . import mission_model as mm

SAMPLE = 4000.0
TAPE, BAR, SAFE = 38, 250, 600
MIN_M, MAX_M, MAX_RATIO = 2.4, 12.0, 1.7
# name -> (width m, length m, board width m, board length m); 6 boards of 1.2 x 2.4 m for both lanes together
LAYOUTS = {
    "4.8 x 3.6 m (6 boards, 3 per team)": (4.8, 3.6, 2.4, 1.2),
    "3.6 x 4.8 m (6 boards upright)": (3.6, 4.8, 1.2, 2.4),
    "4.0 x 4.0 m (sample)": (4.0, 4.0, 0, 0),
}
CUSTOM = "Custom size"


def layout_name(width, length):
    for name, (w, l, _bw, _bl) in LAYOUTS.items():
        if abs(w - width) < 0.001 and abs(l - length) < 0.001:
            return name
    return CUSTOM


def check_size(width, length):
    """(width, length) in metres as floats, or ValueError with a sentence for the user."""
    try:
        w, l = float(str(width).replace(",", ".")), float(str(length).replace(",", "."))
    except ValueError:
        raise ValueError("Field width and length must be numbers in metres.") from None
    if not (MIN_M <= w <= MAX_M and MIN_M <= l <= MAX_M):
        raise ValueError(f"Field width and length must be {MIN_M:g} to {MAX_M:g} m.")
    if max(w / l, l / w) > MAX_RATIO:
        raise ValueError("The field is too long and narrow for this line layout.")
    return w, l


def _arc(cx, cy, r, a, b, n=48):
    return [(cx + r * cos(radians(a + (b - a) * i / n)), cy + r * sin(radians(a + (b - a) * i / n))) for i in range(n + 1)]


@dataclass
class Field:
    width: float            # m, both lanes together
    length: float           # m

    def __post_init__(self):
        self.width, self.length = check_size(self.width, self.length)
        self.W, self.L = self.width * 1000, self.length * 1000
        sx, sy = self.W / SAMPLE, self.L / SAMPLE
        k = min(sx, sy)
        self.x_fire1, self.x_water, self.x_t, self.x_start = 450 * sx, 500 * sx, 1060 * sx, 1540 * sx
        self.y_end, self.y_water, self.y_t = 250 * sy, 1100 * sy, 3100 * sy
        self.y_bar, self.y_fire = 3500 * sy, 3850 * sy
        self.r_fire, self.r_curve = 300 * k, 600 * k
        r = self.r_curve
        drop = r * (1 - 1 / sqrt(2))                              # sideways move of one 45 degree curve
        top = 2757 * sy
        diag = self.x_t - self.x_water - 2 * drop                 # 45 degree straight: same in x and y
        self.y_curve_top = top
        self.y_curve_end = top - r * sqrt(2) - diag
        self.lines = [
            [(self.x_start, self.y_end), (self.x_start, self.y_bar)],
            [(self.x_start, self.y_t)] + _arc(self.x_fire1 + self.r_fire, self.y_t + self.r_fire, self.r_fire, -90, -180)
            + [(self.x_fire1, self.y_bar)],
            [(self.x_t, self.y_t)] + _arc(self.x_t - r, top, r, 0, -45)
            + _arc(self.x_water + r, self.y_curve_end, r, 135, 180) + [(self.x_water, self.y_end)],
        ]
        self.bars = [(self.x_start, self.y_bar), (self.x_fire1, self.y_bar), (self.x_water, self.y_water),
                     (self.x_water, self.y_end)]
        self.fires = [(self.x_fire1, self.y_fire), (self.x_start, self.y_fire)]
        y0 = max(20.0, self.y_end - 150)                           # the finish bar is 150 mm inside the zone
        self.safe = (self.x_water - SAFE / 2, y0, self.x_water + SAFE / 2, y0 + SAFE)

    def boards(self):
        """(columns x, rows y) of the board joints in mm; empty when the size is not a known board layout."""
        name = layout_name(self.width, self.length)
        _w, _l, bw, bl = LAYOUTS.get(name, (0, 0, 0, 0))
        if not bw:
            return [], []
        return ([bw * 1000 * i for i in range(1, round(self.width / bw))],
                [bl * 1000 * i for i in range(1, round(self.length / bl))])


PLACES = {"J": "Junction J", "T": "T-junction", "F1": "Fire 1", "F2": "Fire 2", "WATER": "Water stop", "END": "Finish bar"}
# (place, heading) -> {action: (next place, heading)}, BLUE lane, north = toward the fires
_MOVES = {
    ("J", "N"): {"GO": ("F2", "N"), "LEFT": ("T", "W")},
    ("J", "S"): {"RIGHT": ("T", "W")},
    ("J", "E"): {"LEFT": ("F2", "N")},
    ("T", "W"): {"GO": ("F1", "N"), "LEFT": ("WATER", "S")},
    ("T", "E"): {"GO": ("J", "E"), "RIGHT": ("WATER", "S")},
    ("F2", "N"): {"UTURN": ("J", "S")},
    ("F1", "N"): {"UTURN": ("T", "E")},
    ("WATER", "S"): {"GO": ("END", "S"), "WAIT": ("END", "S")},
}


@dataclass
class Walk:
    places: list            # places[count - 1] = place code of every count that is reached
    complete: bool          # ends at the water stop or the finish bar
    problem: str            # one sentence for the user, "" when complete
    bad_count: int = 0

    @property
    def counts(self):
        out = {}
        for n, place in enumerate(self.places, 1):
            out.setdefault(place, []).append(n)
        return out


def walk(steps, m_steps, side=0):
    """Follow the mission table over the field like the robot does (the IF FIRE OUT column is not followed)."""
    at, places, n = ("J", "N"), [], 0

    def stop(problem):
        return Walk(places, False, problem, max(n, 1))
    while n < m_steps:
        s = steps[n]
        name = tr(PLACES[at[0]])
        if s.ev == 1 and at[0] in ("J", "T"):                    # waits for a STOP BAR, so this crossing is not counted
            at = _MOVES[at].get("GO")
            if at is None:
                n += 1
                return stop(say("Count {} waits for a STOP BAR, but the robot is at {}, a CROSS line.", n, name))
            continue
        n += 1
        places.append(at[0])
        act = mm.ACTIONS[s.act] if s.used_by(side) else "GO"
        if act in ("END", "STOP"):
            done = at[0] in ("WATER", "END")
            return Walk(places, True, "") if done else stop(
                say("Count {} finishes the mission already at {}.", n, name))
        if act == "TURN":
            key, what = mm.DIRS[s.dir], f"turns {mm.DIRS[s.dir ^ side]}"
        elif act == "FIRE":
            key = "UTURN" if s.opt & mm.O_UTURN else "GO"
            what = "makes a U-turn" if key == "UTURN" else "does not make a U-turn"
        elif act == "WAIT":
            key, what = "WAIT", "waits and drives on"
        else:
            key, what = "GO", "drives straight on"
        nxt = _MOVES.get(at, {}).get(key)
        if nxt is None:
            return stop(say("Count {} at {}: the robot {}, but there is no line that way.", n, name, tr(what)))
        at = nxt
    return stop(say("The plan ends after count {}, before the water stop is reached.", n))


def route(steps, m_steps, side=0):
    """({place: [count, ...]}, complete)"""
    w = walk(steps, m_steps, side)
    return w.counts, w.complete


def _font(size, bold=False):
    for name in (("arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("arial.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def render(field, size, counts=None, side=None, current=0):
    """PIL picture of the field that fits in `size` pixels.  side 0/1 = the lane in use (the other one is paler);
    current = the count the robot is waiting for (yellow).  counts = one dict, or (BLUE, RED)."""
    ss = 2                                                                       # drawn double size, then smoothed
    w, h = max(200, int(size[0])) * ss, max(200, int(size[1])) * ss
    im = Image.new("RGB", (w, h), "#151c33")
    d = ImageDraw.Draw(im)
    f = max(18, min(w, h) // 46)
    small, bold = _font(f), _font(f, True)
    left, top, bottom = f * 4, f * 2, f * 4
    k = min((w - left - 2 * f) / field.W, (h - top - bottom) / field.L)
    ox, oy = left + (w - left - 2 * f - field.W * k) / 2, top + field.L * k

    def pt(x, y):
        return ox + x * k, oy - y * k

    def box(x1, y1, x2, y2, **kw):
        d.rectangle([pt(min(x1, x2), max(y1, y2)), pt(max(x1, x2), min(y1, y2))], **kw)

    box(0, 0, field.W, field.L, fill="#f5f5f0")
    cols, rows = field.boards()
    for x in cols:
        d.line([pt(x, 0), pt(x, field.L)], fill="#c9a26b", width=2 * ss)
    for y in rows:
        d.line([pt(0, y), pt(field.W, y)], fill="#c9a26b", width=2 * ss)
    d.line([pt(field.W / 2, 0), pt(field.W / 2, field.L)], fill="#555555", width=2 * ss)

    tape = max(3, round(TAPE * k))
    for red in (0, 1):
        def lx(x, red=red):
            return field.W - x if red else x
        active = side is None or side == red
        color = ("#c62828" if red else "#1565c0") if active else "#9aa0ad"
        ink = "#000000" if active else "#8a8a8a"
        out = 1 if red else -1                                                   # screen direction of the outer edge
        a, b, c, e = field.safe
        box(lx(a), b, lx(c), e, fill="#cdeccf", outline="#2e7d32", width=ss)
        for line in field.lines:
            pts = [pt(lx(x), y) for x, y in line]
            d.line(pts, fill=ink, width=tape, joint="curve")
            for px, py in pts[1:-1]:
                q = tape / 2 - 0.5
                d.ellipse([px - q, py - q, px + q, py + q], fill=ink)
        for x, y in field.bars:
            box(lx(x) - BAR / 2, y - TAPE / 2, lx(x) + BAR / 2, y + TAPE / 2, fill=ink)
        for name, (x, y) in zip(("FIRE 1", "FIRE 2"), field.fires):
            px, py = pt(lx(x), y)
            d.ellipse([px - f * .6, py - f * .6, px + f * .6, py + f * .6], fill="#ff7043", outline="#bf360c", width=ss)
            d.text((px - out * f, py), name, font=bold, fill="#bf360c", anchor="lm" if out < 0 else "rm")
        px, py = pt(lx((field.x_t + field.x_start) / 2), field.y_curve_end)
        d.text((px, py), "RED" if red else "BLUE", font=_font(int(f * 1.4), True), fill=color, anchor="mm")
        px, py = pt(lx(field.x_start), field.y_end / 2)
        d.text((px, py), "START", font=bold, fill=color, anchor="mm")
        px, py = pt(lx(field.safe[2]), (field.safe[1] + field.safe[3]) / 2)
        d.text((px - out * f * .5, py), "SAFE ZONE", font=bold, fill="#2e7d32", anchor="lm" if out < 0 else "rm")
        px, py = pt(lx(field.x_water), field.y_water)
        d.text((px - out * f * .8, py - f * 1.7), "WATER", font=bold, fill="#0277bd", anchor="lm" if out < 0 else "rm")
        # the counts, always on the inner side of the line they belong to
        gap = BAR / 2 * k + f * 1.2
        for place, x, y, shift_x, shift_y in (("J", field.x_start, field.y_t, f * 2, 0), ("T", field.x_t, field.y_t, 0, -f * 1.6),
                                              ("F2", field.x_start, field.y_bar, gap, 0), ("F1", field.x_fire1, field.y_bar, gap, 0),
                                              ("WATER", field.x_water, field.y_water, gap, 0), ("END", field.x_water, field.y_end, gap, 0)):
            nums = ((counts[red] if isinstance(counts, tuple) else counts) or {}).get(place)
            if not nums:
                continue
            text = ",".join(map(str, nums))
            px, py = pt(lx(x), y)
            px, py = px - out * shift_x, py + shift_y
            half = f * (.85 + .32 * (len(text) - 1))
            hot = active and current in nums
            d.rounded_rectangle([px - half, py - f * .85, px + half, py + f * .85], f * .85, fill="#ffd23f" if hot else color)
            d.text((px, py), text, font=bold, fill="#000000" if hot else "#ffffff", anchor="mm")

    # measurements in cm: left = height above the start edge, below = distance from the outer edge (BLUE lane)
    for y in (0, field.y_end, field.y_water, field.y_t, field.y_bar, field.y_fire, field.L):
        px, py = pt(0, y)
        d.line([(px - f * .4, py), (px, py)], fill="#8b95bd", width=ss)
        d.text((px - f * .6, py), f"{round(y / 10, 1):g}", font=small, fill="#e8ecff", anchor="rm")
    for x, row in ((0, 0), (field.x_fire1, 0), (field.x_water, 1), (field.x_t, 0), (field.x_start, 0), (field.W / 2, 0), (field.W, 0)):
        px, py = pt(x, 0)
        d.line([(px, py), (px, py + f * (.4 + row))], fill="#8b95bd", width=ss)
        d.text((px, py + f * (1 + row)), f"{round(x / 10, 1):g}", font=small, fill="#e8ecff", anchor="mm")
    d.text((w / 2, h - f * .9), f"{field.width:g} x {field.length:g} m   (numbers on the edges: cm)", font=small,
           fill="#8b95bd", anchor="mm")
    return im.resize((w // ss, h // ss), Image.LANCZOS)
