#!/usr/bin/env bash
set -Eeuo pipefail
APP_NAME="AquaStrap version RIP"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOME}/.local/share/aquastrap"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${HOME}/.local/share/applications"
command -v python3 >/dev/null || { echo 'Python 3.11+ is required.' >&2; exit 1; }
if [[ "$SCRIPT_DIR" != "$INSTALL_DIR" ]]; then
    mkdir -p "$INSTALL_DIR/images" "$BIN_DIR" "$DESKTOP_DIR"
    cp -f "$SCRIPT_DIR"/*.py "$INSTALL_DIR/"
    cp -rf "$SCRIPT_DIR/images/." "$INSTALL_DIR/images/"
    cp -f "$SCRIPT_DIR/requirements.txt" "$SCRIPT_DIR/run.sh" "$SCRIPT_DIR/README.md" "$SCRIPT_DIR/LICENSE-NEW-WORK" "$SCRIPT_DIR/THIRD_PARTY.md" "$SCRIPT_DIR/SECURITY.md" "$INSTALL_DIR/"
    if [[ -f "$SCRIPT_DIR/LICENSE" ]]; then cp -f "$SCRIPT_DIR/LICENSE" "$INSTALL_DIR/"; fi
else
    mkdir -p "$BIN_DIR" "$DESKTOP_DIR"
fi
chmod +x "$INSTALL_DIR/run.sh"
cat > "$BIN_DIR/aquastrap" <<EOF
#!/usr/bin/env bash
exec "$INSTALL_DIR/run.sh" "\$@"
EOF
chmod +x "$BIN_DIR/aquastrap"
cat > "$DESKTOP_DIR/aquastrap.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=${APP_NAME}
Comment=Personalize and launch Sober on Linux
Exec="${BIN_DIR}/aquastrap"
Icon=${INSTALL_DIR}/images/AquaStrap/Version-R-Icon.png
Terminal=false
Categories=Game;Utility;Settings;
StartupNotify=true
EOF
printf '\n%s installed.\n' "$APP_NAME"
printf 'Run this once in your terminal to set up the local environment:\n  %s\n' "$BIN_DIR/aquastrap"
printf 'After setup, launch AquaStrap version RIP from your application menu.\n'
printf 'Your existing Sober configuration and AquaStrap preferences are not replaced.\n'
