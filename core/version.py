"""The ONE place where the app version and identity live.

tools/set_version.py rewrites the copies in build_windows.py, installer/PPI-FireBot.iss,
the .bat titles and README.md. tests/test_packaging.py fails if any copy differs.
"""

VERSION = "1.1.0"

APP_NAME = "PPI FireBot Studio"
SHORT_NAME = "PPI-FireBot"
COMPANY = "PPI"
EXE_NAME = "PPI-FireBot"
ENV_PREFIX = "PPIFB_"

# GitHub repository that publishes the releases (Setup .exe + .sha256 as release assets).
UPDATE_REPO = "chrinchiva/PPI-Firefighter_GUI"
DIAGRAM_FOLDER = "Circuit Diagram"          # folder in the repo that holds the wiring pictures
