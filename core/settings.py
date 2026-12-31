"""settings.json edited from the app. New keys are merged into older files; a broken file never crashes."""
import copy

from . import paths
from . import version as V
from .store import JsonStore

SETTINGS_VERSION = 2

DEFAULTS = {
    "settings_version": SETTINGS_VERSION,
    "language": "en",                  # en | km
    "auto_check_updates": True,
    "update_repo": V.UPDATE_REPO,
    "last_update_check": 0.0,          # unix time
    "skipped_version": "",
    "start_with_windows": False,
    "last_port": "",
    "check_interval_hours": 24,
    "field_width": 4.8,                # m, both lanes together (Mission tab > FIELD)
    "field_length": 3.6,
    "guide_done": [],                  # steps of the Setup Guide the user ticked
    "guide_language": "",              # "" = same as the app
}


def merge_defaults(data):
    """Return (merged, changed): defaults are added for missing keys, stored values always win."""
    merged = copy.deepcopy(DEFAULTS)
    changed = False
    for key, value in data.items():
        merged[key] = value
    for key in DEFAULTS:
        if key not in data:
            changed = True
    if data.get("settings_version") != SETTINGS_VERSION:
        merged["settings_version"] = SETTINGS_VERSION
        changed = True
    if merged.get("language") not in ("en", "km"):
        merged["language"] = "en"
        changed = True
    return merged, changed


class Settings:
    def __init__(self, path=None):
        self.store = JsonStore(path or paths.settings_file())
        self.data = {}
        self.reload()

    def reload(self):
        raw = self.store.load()
        self.data, changed = merge_defaults(raw if isinstance(raw, dict) else {})
        if changed or not raw:
            self.store.update(lambda d: d.update(merge_defaults(d)[0]))
        return self.data

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, **values):
        self.data.update(values)
        self.store.update(lambda d: d.update(values))
