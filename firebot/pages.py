"""Pages added around the FireBot tuning tabs: Wiring, Updates, Preferences (built when first opened)."""
import os
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox
from urllib.parse import quote

import customtkinter as ctk
from PIL import Image

from core import autostart, i18n, logs, paths, proc, updater
from core import version as V
from core.i18n import tr
from .kwidgets import KLabel
from .ui import append, button, switch_row, textbox, replace
from .widgets import BG, BLUE, CARD, CYAN, DIM, GREEN, GRID, ORANGE, PURPLE, RED, TEXT, YELLOW, Card

IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".bmp")


# ======================================================================================
# update service: checks and downloads on a worker thread, the GUI polls the queue
# ======================================================================================
class UpdateService:
    def __init__(self, app, settings, check=None, download=None):
        self.app, self.settings = app, settings
        self._check = check or (lambda: updater.check_and_record(settings))
        self._download = download or updater.download
        self.q = queue.Queue()
        self.info = None              # latest UpdateInfo
        self.error = ""
        self.busy = False
        self.downloading = False
        self.progress = (0, 0)
        self.file = None              # verified installer path
        self.cancel_flag = False
        self.listeners = []           # callables run in the GUI thread after every change

    # -- start work --
    def check(self, manual=False):
        if self.busy:
            return False
        self.busy, self.error = True, ""

        def work():
            try:
                self.q.put(("info", self._check(), manual))
            except updater.UpdateError as exc:
                logs.network_problem("update check", exc)
                self.q.put(("error", str(exc), manual))
            except Exception:                                   # a real bug: keep the traceback
                logs.unexpected("update check failed")
                self.q.put(("error", "Unexpected error. See logs/app.log.", manual))
        threading.Thread(target=work, daemon=True).start()
        return True

    def download(self):
        if self.busy or not self.info:
            return False
        self.busy, self.downloading, self.error, self.file, self.cancel_flag = True, True, "", None, False
        self.progress = (0, 0)
        info = self.info

        def work():
            try:
                path = self._download(info, progress=lambda a, b: self.q.put(("progress", (a, b), True)),
                                      cancel=lambda: self.cancel_flag)
                self.q.put(("downloaded", path, True))
            except updater.UpdateError as exc:
                logs.network_problem("update download", exc)
                self.q.put(("error", str(exc), True))
            except Exception:
                logs.unexpected("update download failed")
                self.q.put(("error", "Unexpected error. See logs/app.log.", True))
        threading.Thread(target=work, daemon=True).start()
        return True

    # -- GUI side --
    def pump(self):
        changed = False
        while True:
            try:
                kind, value, manual = self.q.get_nowait()
            except queue.Empty:
                break
            changed = True
            if kind == "progress":
                self.progress = value
                continue
            self.busy = self.downloading = False
            if kind == "info":
                self.info, self.error = value, ""
            elif kind == "downloaded":
                self.file = value
            else:
                self.error = value
        if changed:
            for listener in list(self.listeners):
                try:
                    listener()
                except tk.TclError:
                    self.listeners.remove(listener)
        return changed

    def available(self):
        """The update to announce in the sidebar, or None."""
        info = self.info
        if info and info.newer and info.sha256 and info.asset_url and info.tag != self.settings.get("skipped_version"):
            return info
        return None


# ======================================================================================
# Updates page
# ======================================================================================
def build_updates(app, tab):
    svc, settings = app.updates, app.settings
    tab.grid_columnconfigure(0, weight=1)
    tab.grid_rowconfigure(1, weight=1)
    top = Card(tab, "UPDATES  -  new versions from GitHub Releases", GREEN)
    top.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
    grid = ctk.CTkFrame(top, fg_color="transparent")
    grid.pack(fill="x", padx=12, pady=4)
    labels = {}
    for r, (key, text) in enumerate((("current", "Installed version"), ("latest", "Latest on GitHub"),
                                     ("repo", "Repository"), ("status", "Status"))):
        KLabel(grid, text=text, text_color=DIM, width=170, anchor="w").grid(row=r, column=0, sticky="w")
        labels[key] = KLabel(grid, text="", anchor="w", font=("Segoe UI", 13, "bold"), justify="left", wraplength=760)
        labels[key].grid(row=r, column=1, sticky="w", padx=8)
    bar = ctk.CTkProgressBar(top, progress_color=GREEN)
    bar.set(0)
    bar.pack(fill="x", padx=14, pady=(6, 2))
    row = ctk.CTkFrame(top, fg_color="transparent")
    row.pack(fill="x", padx=8, pady=6)
    check_btn = button(row, "Check now", BLUE, lambda: svc.check(manual=True))
    check_btn.pack(side="left", padx=4)
    install_btn = button(row, "Download and install", GREEN, lambda: install(app))
    install_btn.pack(side="left", padx=4)
    button(row, "Open release page", GRID, lambda: open_release_page(app)).pack(side="left", padx=4)
    skip_btn = button(row, "Skip this version", GRID, lambda: skip(app))
    skip_btn.pack(side="left", padx=4)
    notes_card = Card(tab, "RELEASE NOTES", CYAN)
    notes_card.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
    notes = textbox(notes_card)
    notes.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def refresh():
        labels["current"].configure(text="v" + V.VERSION)
        labels["repo"].configure(text=f"github.com/{settings.get('update_repo')}")
        info = svc.info
        labels["latest"].configure(text=("v" + updater.version_text(info.version) if info else "-"))
        if svc.downloading:
            pct = f" {svc.progress[0] * 100 // svc.progress[1]} %" if svc.progress[1] else ""
            status, color = tr("Downloading ...") + pct, YELLOW
        elif svc.busy:
            status, color = "Working ...", YELLOW
        elif svc.error:
            status, color = svc.error, RED
        elif info is None:
            status, color = "Not checked yet.", DIM
        elif svc.file:
            status, color = "Downloaded and verified (SHA256). Press the button to install.", GREEN
        elif info.newer and info.problems:
            status, color = " ".join(info.problems), ORANGE
        elif info.newer:
            status, color = "A new version is available.", GREEN
        else:
            status, color = "You have the latest version.", GREEN
        labels["status"].configure(text=status, text_color=color)
        done, total = svc.progress
        bar.set(done / total if total else (1.0 if svc.file else 0))
        can_install = bool(info and info.newer and info.sha256 and info.asset_url and not svc.busy)
        install_btn.configure(state="normal" if can_install else "disabled",
                              text="Install now" if svc.file else "Download and install")
        check_btn.configure(state="disabled" if svc.busy else "normal")
        skip_btn.configure(state="normal" if info and info.newer else "disabled")
        replace(notes, (info.notes if info else "") or tr("No notes."))
    svc.listeners.append(refresh)
    refresh()


def open_release_page(app):
    info = app.updates.info
    url = (info.page_url if info and info.page_url else f"https://github.com/{app.settings.get('update_repo')}/releases")
    webbrowser.open(url)


def skip(app):
    info = app.updates.info
    if info:
        app.settings.set(skipped_version=info.tag)
        app.updates.pump()
        app.refresh_update_banner()


def install(app):
    svc = app.updates
    if svc.file:
        if not messagebox.askyesno(tr("Install update"), tr("The app will close and the installer will start. Continue?")):
            return
        try:
            updater.launch_installer(svc.file)
        except updater.UpdateError as exc:
            svc.error = str(exc)
            svc.pump()
            for listener in svc.listeners:
                listener()
            return
        app.on_close()
        return
    svc.download()


# ======================================================================================
# Wiring page
# ======================================================================================
def diagram_files():
    found = []
    for folder in (paths.asset("wiring"), paths.data_dir() / "wiring"):
        if folder.is_dir():
            found += sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_TYPES)
    return found


def build_wiring(app, tab):
    files = diagram_files()
    tab.grid_columnconfigure(1, weight=1)
    tab.grid_rowconfigure(0, weight=1)
    side = Card(tab, "WIRING DIAGRAMS", ORANGE)
    side.grid(row=0, column=0, sticky="ns", padx=4, pady=4)
    state = {"index": 0, "zoom": 1.0, "image": None, "job": None}
    view = ctk.CTkScrollableFrame(tab, fg_color=CARD, orientation="vertical")
    view.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
    picture = KLabel(view, text="")
    picture.pack(padx=4, pady=4)

    def show():
        if not files:
            picture.configure(text="No diagram found.")
            return
        path = files[state["index"]]
        try:
            with Image.open(path) as im:
                state["image"] = im.convert("RGB")
        except (OSError, ValueError):
            picture.configure(text="Cannot open this picture.")
            return
        draw()

    def draw():
        img = state["image"]
        if img is None:
            return
        width = max(300, view.winfo_width() - 40)
        w = int(width * state["zoom"])
        h = int(w * img.height / img.width)
        small = img.resize((w, h), Image.LANCZOS)
        photo = ctk.CTkImage(light_image=small, dark_image=small, size=(w, h))
        picture.configure(image=photo, text="")
        picture._photo = photo

    def later(_event=None):
        if state["job"]:
            view.after_cancel(state["job"])
        state["job"] = view.after(250, draw)
    view.bind("<Configure>", later)

    def choose(i):
        state["index"], state["zoom"] = i, 1.0
        show()

    for i, p in enumerate(files):
        button(side, p.stem, BLUE, lambda i=i: choose(i), height=34, width=210).pack(padx=10, pady=3)

    def zoom(factor):
        state["zoom"] = max(0.4, min(3.0, state["zoom"] * factor if factor else 1.0))
        draw()

    row = ctk.CTkFrame(side, fg_color="transparent")
    row.pack(pady=(10, 2))
    button(row, "−", GRID, lambda: zoom(0.8), width=44).pack(side="left", padx=2)
    button(row, "Fit", GRID, lambda: zoom(0), width=60).pack(side="left", padx=2)
    button(row, "+", GRID, lambda: zoom(1.25), width=44).pack(side="left", padx=2)

    def save_copy():
        if not files:
            return
        src = files[state["index"]]
        target = filedialog.asksaveasfilename(initialdir=str(paths.export_dir()), initialfile=src.name,
                                              defaultextension=src.suffix)
        if target:
            Image.open(src).save(target)
            app.say(f"{tr('Saved')}: {target}", GREEN)

    def github_folder():
        repo = app.settings.get("update_repo")
        webbrowser.open(f"https://github.com/{repo}/tree/master/{quote(V.DIAGRAM_FOLDER)}")

    button(side, "Save a copy ...", GRID, save_copy, width=210).pack(padx=10, pady=3)
    button(side, "Open on GitHub", GRID, github_folder, width=210).pack(padx=10, pady=3)
    button(side, "Open my diagrams folder", GRID, lambda: open_folder(paths.data_dir() / "wiring"), width=210).pack(padx=10, pady=3)
    KLabel(side, text="Put your own .png / .jpg pictures in that folder and they appear here after a restart.",
           text_color=DIM, wraplength=210, justify="left").pack(padx=10, pady=6)
    tab.after(150, show)


# ======================================================================================
# Preferences page
# ======================================================================================
def open_folder(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "win32":
            os.startfile(str(path))                          # noqa: S606  (a folder the app itself owns)
        else:
            proc.start_background(["xdg-open", str(path)], detached=True)
    except OSError:
        webbrowser.open(path.as_uri())


def build_prefs(app, tab):
    st = app.settings
    tab.grid_columnconfigure((0, 1), weight=1, uniform="p")
    c = Card(tab, "LANGUAGE", PURPLE)
    c.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
    row = ctk.CTkFrame(c, fg_color="transparent")
    row.pack(padx=12, pady=8)
    lang_buttons = {}
    for text, code in (("English", "en"), ("ខ្មែរ", "km")):
        lang_buttons[code] = button(row, text, BLUE if st.get("language") == code else GRID,
                                    lambda code=code: change_language(app, code), width=120)
        lang_buttons[code].pack(side="left", padx=4)
    app.lang_buttons = lang_buttons
    KLabel(c, text="The language changes after the app restarts.", text_color=DIM, wraplength=420,
           justify="left").pack(padx=12, pady=(0, 8))

    c = Card(tab, "UPDATES AND STARTUP", GREEN)
    c.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)
    auto = tk.BooleanVar(value=bool(st.get("auto_check_updates")))
    switch_row(c, "Check for updates when the app starts", auto,
               lambda: st.set(auto_check_updates=bool(auto.get()))).pack(anchor="w", padx=14, pady=6)
    boot = tk.BooleanVar(value=autostart.is_enabled())

    def toggled():
        try:
            autostart.set_enabled(bool(boot.get()))
            st.set(start_with_windows=bool(boot.get()))
        except OSError as exc:
            boot.set(autostart.is_enabled())
            app.say(str(exc), RED)
    switch_row(c, "Start when the computer starts", boot, toggled).pack(anchor="w", padx=14, pady=6)
    KLabel(c, text="GitHub repository (owner/name)", text_color=DIM).pack(anchor="w", padx=14)
    repo = ctk.CTkEntry(c, width=330)
    repo.insert(0, st.get("update_repo"))
    repo.pack(anchor="w", padx=14, pady=(0, 8))

    def save_repo(_e=None):
        text = repo.get().strip()
        if updater.REPO_RE.match(text):
            st.set(update_repo=text)
        else:
            repo.delete(0, "end")
            repo.insert(0, st.get("update_repo"))
    repo.bind("<FocusOut>", save_repo)
    repo.bind("<Return>", save_repo)

    c = Card(tab, "FILES", BLUE)
    c.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
    KLabel(c, text=f"{tr('Data folder')}:\n{paths.data_dir()}", justify="left", anchor="w", wraplength=480).pack(fill="x", padx=14, pady=4)
    KLabel(c, text=f"{tr('Exports folder')}:\n{paths.export_dir()}", justify="left", anchor="w", wraplength=480).pack(fill="x", padx=14, pady=4)
    row = ctk.CTkFrame(c, fg_color="transparent")
    row.pack(padx=8, pady=6, anchor="w")
    button(row, "Open data folder", GRID, lambda: open_folder(paths.data_dir())).pack(side="left", padx=4)
    button(row, "Open exports folder", GRID, lambda: open_folder(paths.export_dir())).pack(side="left", padx=4)

    c = Card(tab, "ABOUT", ORANGE)
    c.grid(row=1, column=1, sticky="nsew", padx=4, pady=4)
    KLabel(c, text=f"{V.APP_NAME}\nv{V.VERSION}", font=("Segoe UI", 18, "bold"), justify="left").pack(anchor="w", padx=14, pady=(6, 2))
    KLabel(c, text="Control, tuning and debugging of the PPI fire-fighting robot (Arduino / STM32).",
           text_color=DIM, wraplength=420, justify="left").pack(anchor="w", padx=14, pady=2)
    KLabel(c, text=f"{V.COMPANY}  ·  github.com/{st.get('update_repo')}", text_color=DIM).pack(anchor="w", padx=14, pady=2)


def change_language(app, lang):
    if lang == app.settings.get("language"):
        return
    app.settings.set(language=lang)
    for code, btn in getattr(app, "lang_buttons", {}).items():
        btn.configure(fg_color=BLUE if code == lang else GRID)
    if messagebox.askyesno(tr("Language"), tr("Restart now to change the language?")):
        app.restart()
