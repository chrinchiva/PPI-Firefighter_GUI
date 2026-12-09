"""Opens the real window with a fake display: every page in English and Khmer. Skipped when there is no display."""
import os
import sys
import time

import pytest

from core import i18n, paths
from core.settings import Settings

tk = pytest.importorskip("tkinter")


def _display_ok():
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        return False
    try:
        root = tk.Tk()
        root.destroy()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _display_ok(), reason="no display (run under xvfb-run)")

TABS = ["Dashboard", "Graphs", "PID & Adaptive", "Smart Tuner", "Calibration", "Testing",
        "All Settings", "Debug & Log", "Wiring", "Updates", "Preferences"]


def make_app(lang):
    paths.first_run_setup()
    s = Settings()
    s.set(language=lang, auto_check_updates=False)
    i18n.set_language(lang)
    from firebot.app import App
    return App(s), s


@pytest.mark.parametrize("lang", ["en", "km"])
def test_every_page_opens(lang):
    app, _ = make_app(lang)
    try:
        app.update()
        for tab in TABS:
            app.tabs.set(i18n.tr(tab))
            app._on_tab()
            app.update()
            assert app.current_tab() == tab
    finally:
        app.destroy()


def test_updates_page_shows_a_new_version(github, monkeypatch):
    github.release("v1.1.0")
    app, s = make_app("en")
    try:
        s.set(update_repo="o/r")
        app.tabs.set("Updates")
        app._on_tab()
        app.updates.check(manual=True)
        for _ in range(100):
            app.update()
            app.updates.pump()
            if not app.updates.busy:
                break
            time.sleep(0.05)
        assert app.updates.info and app.updates.info.newer
        assert app.updates.available()
    finally:
        app.destroy()


def test_updates_page_reports_no_internet_calmly(monkeypatch):
    monkeypatch.setenv("PPIFB_UPDATE_API", "http://127.0.0.1:9")
    app, _ = make_app("en")
    try:
        app.updates.check(manual=True)
        for _ in range(100):
            app.update()
            app.updates.pump()
            if not app.updates.busy:
                break
            time.sleep(0.05)
        assert app.updates.error and "Cannot reach GitHub" in app.updates.error
    finally:
        app.destroy()


def test_label_image_is_cleared_when_text_returns_to_english():
    """Lesson: CTkLabel keeps the old picture when image=None is passed."""
    from core import khmer
    if not khmer.available():
        pytest.skip("no Khmer rendering here")
    import customtkinter as ctk
    from firebot.kwidgets import KLabel
    root = ctk.CTk()
    try:
        i18n.set_language("km")
        label = KLabel(root, text="Graphs")
        label.pack()
        root.update()
        assert label._kimage is not None
        i18n.set_language("en")
        label.configure(text="Graphs")
        root.update()
        assert label._kimage is None and label.cget("text") == "Graphs"
        assert str(label._label.cget("image")) == ""
    finally:
        root.destroy()


def test_startup_time_is_reasonable():
    start = time.time()
    app, _ = make_app("en")
    try:
        app.update()
        assert time.time() - start < 15          # software display on a build machine; real PCs are much faster
    finally:
        app.destroy()
