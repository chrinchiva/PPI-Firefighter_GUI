"""English / Khmer text. English is the key; assets/lang/km.json holds the Khmer.

Anyone can improve the Khmer: put a km.json with the same keys in <data folder>/lang/ and it is merged
on top of the bundled one (no rebuild needed). A string with no translation is shown in English.
"""
import json
import re

from . import paths

_lang = "en"
_table = {}
KHMER_RE = re.compile("[ក-៿᧠-᧿]")


def has_khmer(text):
    return bool(KHMER_RE.search(text or ""))


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {str(k): str(v) for k, v in data.items() if str(v).strip()}
    except (OSError, ValueError):
        return {}


def load_table(lang):
    if lang == "en":
        return {}
    table = _read(paths.asset("lang", f"{lang}.json"))
    table.update(_read(paths.data_dir() / "lang" / f"{lang}.json"))
    return table


def set_language(lang):
    global _lang, _table
    _lang = lang if lang in ("en", "km") else "en"
    _table = load_table(_lang)
    return _lang


def language():
    return _lang


def say(template, *values):
    """Translate a sentence with {} places in it, then fill in the values."""
    return tr(template).format(*values)


def tr(text):
    """Translate an English UI string. Unknown strings are returned unchanged."""
    if _lang == "en" or not text:
        return text
    hit = _table.get(text)
    if hit:
        return hit
    stripped = text.strip()
    if stripped != text and stripped in _table:          # keep the caller's padding
        lead = text[: len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        return lead + _table[stripped] + tail
    return text
