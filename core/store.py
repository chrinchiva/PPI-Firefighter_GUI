"""JSON files that are safe to share between two programs: cross-process lock + atomic write."""
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl


@contextmanager
def file_lock(path, timeout=10.0):
    """Exclusive lock on <path>.lock, shared by all processes. Raises TimeoutError."""
    lock_path = Path(str(path) + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, "a+b")
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                if sys.platform == "win32":
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"could not lock {lock_path}")
                time.sleep(0.02)
        yield
    finally:
        try:
            if sys.platform == "win32":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        handle.close()


def atomic_write_json(path, data):
    """Write to a temp file in the same folder, flush to disk, then replace. A crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(8):               # Windows: antivirus or an indexer may hold the file for a moment
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def read_json(path, default=None):
    """Read JSON. A broken file is renamed to <name>.broken (kept for you) and `default` is returned."""
    path = Path(path)
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, UnicodeDecodeError):
        broken = path.with_name(path.name + ".broken")
        try:
            os.replace(path, broken)
        except OSError:
            pass
        return default


class JsonStore:
    """A dict stored in one JSON file. update() is a locked read-modify-write, so two programs can both change it."""

    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        with file_lock(self.path):
            return read_json(self.path, {}) or {}

    def update(self, func):
        with file_lock(self.path):
            data = read_json(self.path, {}) or {}
            result = func(data)
            atomic_write_json(self.path, data)
            return result
