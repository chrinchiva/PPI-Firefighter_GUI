#!/usr/bin/env bash
# Adds PPI FireBot Studio to the Ubuntu application menu (current user only).
HERE="$(cd "$(dirname "$0")" && pwd)"
chmod +x "$HERE/run_linux.sh"
DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$DIR"
cat > "$DIR/ppi-firebot.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=PPI FireBot Studio
Comment=Control and tuning of the PPI fire-fighting robot
Exec="$HERE/run_linux.sh"
Icon=$HERE/assets/defaults/logo.png
Terminal=false
Categories=Development;Electronics;
DESKTOP
echo "Added: $DIR/ppi-firebot.desktop"
