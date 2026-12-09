"""Used by the GitHub release workflow: the tag (v1.2.3) must equal core/version.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import version as V  # noqa: E402

tag = sys.argv[1] if len(sys.argv) > 1 else ""
if tag.lstrip("v") != V.VERSION:
    raise SystemExit(f"Tag {tag!r} does not match core/version.py ({V.VERSION}). "
                     f"Run tools/set_version.py, commit, then tag again.")
print("Tag matches", V.VERSION)
