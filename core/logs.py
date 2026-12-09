"""Logging that also works when the app has no console (windowed .exe, pythonw)."""
import logging
import logging.handlers
import os
import sys

from . import paths

LOG = logging.getLogger("firebot")


def fix_missing_streams():
    """A windowed program has sys.stdout / sys.stderr = None: print() or a library would crash."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r", encoding="utf-8")


def setup(level=logging.INFO):
    fix_missing_streams()
    LOG.setLevel(level)
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in LOG.handlers):
        try:
            handler = logging.handlers.RotatingFileHandler(
                paths.log_dir() / "app.log", maxBytes=500_000, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            LOG.addHandler(handler)
        except OSError:
            pass
    return LOG


def network_problem(what, exc):
    """Network errors are expected (no internet): one short line, no traceback."""
    LOG.warning("%s: %s", what, str(exc).splitlines()[0][:160] if str(exc) else type(exc).__name__)


def unexpected(what):
    """A real bug keeps its traceback."""
    LOG.exception("%s", what)
