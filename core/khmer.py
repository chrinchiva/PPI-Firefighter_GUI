"""Khmer text as an image, for Linux.

Tk on Linux cannot shape Khmer (letters come out as separate boxes). Pillow + raqm can, so on Linux a
Khmer label/button is drawn as a picture; Latin runs inside it use a Latin font. Windows uses normal text.
"""
import sys
from functools import lru_cache

from .i18n import KHMER_RE, has_khmer

KHMER_FONTS = (
    "/usr/share/fonts/truetype/noto/NotoSansKhmer-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansKhmer-Bold.ttf",
    "/usr/share/fonts/truetype/ttf-khmeros-core/KhmerOS.ttf",
    "/usr/share/fonts/truetype/ttf-khmeros/KhmerOSsiemreap.ttf",
)
KHMER_BOLD = ("/usr/share/fonts/truetype/noto/NotoSansKhmer-Bold.ttf",)
LATIN_FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
LATIN_BOLD = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def needs_image(text):
    """True where Tk cannot draw this text correctly: Khmer on a non-Windows system."""
    return sys.platform != "win32" and has_khmer(text)


def _first(paths_):
    import os
    for p in paths_:
        if os.path.exists(p):
            return p
    return None


def available():
    try:
        from PIL import ImageFont, features
    except ImportError:
        return False
    return bool(features.check("raqm") and _first(KHMER_FONTS))


def split_runs(text):
    """[(is_khmer, run)]. Spaces join the run before them; digits, brackets and other signs use the Latin font."""
    runs = []
    for ch in text:
        if KHMER_RE.match(ch):
            kind = True
        elif ch.isspace():
            kind = runs[-1][0] if runs else False
        else:
            kind = False
        if runs and runs[-1][0] == kind:
            runs[-1][1] += ch
        else:
            runs.append([kind, ch])
    return [(k, r) for k, r in runs]


COMBINING = set(range(0x17B6, 0x17D2)) | {0x17D3, 0x17DD}      # vowel signs and marks: never start a line
COENG = 0x17D2                                                  # subscript joiner: stays with the next consonant


def clusters(word):
    """Split a word into letter groups that must not be torn apart when a line is broken."""
    out = []
    for ch in word:
        if out and (ord(ch) in COMBINING or ord(out[-1][-1]) == COENG):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def _fonts(px, bold):
    from PIL import ImageFont
    kh_path = _first(KHMER_BOLD if bold else ()) or _first(KHMER_FONTS)
    la_path = _first(LATIN_BOLD if bold else ()) or _first(LATIN_FONTS) or kh_path
    layout = ImageFont.Layout.RAQM
    return {True: ImageFont.truetype(kh_path, px, layout_engine=layout),
            False: ImageFont.truetype(la_path, px, layout_engine=layout)}


def _widths(line, fonts):
    runs = split_runs(line)
    return runs, [fonts[k].getlength(r) for k, r in runs]


def wrap_lines(text, fonts, wrap):
    """Split text into lines: on newlines, and (when wrap > 0 pixels) at spaces so each line fits.
    A single word longer than the line is broken between letter groups."""
    def width(t):
        return sum(_widths(t, fonts)[1])
    lines = []
    for paragraph in text.split("\n"):
        if wrap <= 0 or not paragraph:
            lines.append(paragraph)
            continue
        current = ""
        for word in paragraph.split(" "):
            pieces = [word]
            if width(word) > wrap:                       # no space to break at: break between letter groups
                pieces, part = [], ""
                for c in clusters(word):
                    if part and width(part + c) > wrap:
                        pieces.append(part)
                        part = c
                    else:
                        part += c
                pieces.append(part)
            for k, piece in enumerate(pieces):
                trial = piece if not current else current + (" " if k == 0 else "") + piece
                if current and width(trial) > wrap:
                    lines.append(current)
                    current = piece
                else:
                    current = trial
        lines.append(current)
    return lines


@lru_cache(maxsize=512)
def render(text, px, color, bold=False, wrap=0, center=False):
    """RGBA PIL image of `text` (several lines allowed), font size `px` pixels, colour like '#ffffff'."""
    from PIL import Image, ImageDraw
    fonts = _fonts(px, bold)
    lines = wrap_lines(text, fonts, wrap)
    measured = [_widths(line, fonts) for line in lines]
    width = max([int(sum(w)) for _, w in measured] + [1]) + 4
    line_h = int(px * 1.9) if len(lines) == 1 else int(px * 1.75)
    image = Image.new("RGBA", (width, line_h * len(lines)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for n, (runs, widths) in enumerate(measured):
        x = 2.0 + ((width - 4 - sum(widths)) / 2 if center else 0)
        for (kind, run), w in zip(runs, widths):
            if run:
                draw.text((x, n * line_h + px * 0.35), run, font=fonts[kind], fill=color,
                          language="km" if kind else None)
            x += w
    return image
