"""Small shared GUI helpers."""
import customtkinter as ctk

from .kwidgets import KButton, KLabel
from .widgets import BG, CYAN, GREEN, GRID, ORANGE, YELLOW

FONT_B = ("Segoe UI", 13, "bold")


def button(parent, text, color, command=None, **kw):
    kw.setdefault("height", 32)
    kw.setdefault("font", FONT_B)
    dark_text = color in (GREEN, YELLOW, CYAN, ORANGE)
    kw.setdefault("text_color", BG if dark_text else "white")
    return KButton(parent, text=text, fg_color=color, hover_color=GRID, command=command, **kw)


def textbox(parent, **kw):
    box = ctk.CTkTextbox(parent, fg_color=BG, font=("Consolas", 12), wrap="word", **kw)
    box.configure(state="disabled")
    return box


def append(box, text, limit=600):
    box.configure(state="normal")
    box.insert("end", text + "\n")
    lines = int(box.index("end-1c").split(".")[0])
    if lines > limit:
        box.delete("1.0", f"{lines - limit}.0")
    box.see("end")
    box.configure(state="disabled")


def replace(box, text):
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("end", text)
    box.configure(state="disabled")


def switch_row(parent, text, variable, command=None):
    """A switch with its text in a KLabel (so Khmer is drawn correctly on Linux too)."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkSwitch(row, text="", width=46, variable=variable, progress_color=GREEN, command=command).pack(side="left")
    KLabel(row, text=text, anchor="w").pack(side="left", padx=(6, 0))
    return row


def check_row(parent, text, variable, command=None, **kw):
    row = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkCheckBox(row, text="", width=24, variable=variable, command=command).pack(side="left")
    KLabel(row, text=text, anchor="w").pack(side="left")
    return row
