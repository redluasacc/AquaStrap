#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="AquaStrap Version Vet"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOME}/.local/share/aquastrap"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${HOME}/.local/share/applications"
LAUNCHER="${BIN_DIR}/aquastrap"
DESKTOP_FILE="${DESKTOP_DIR}/aquastrap.desktop"

fail() {
    printf 'Error: %s\n' "$1" >&2
    exit 1
}

command -v python3 >/dev/null 2>&1 || fail "Python 3 is required. Install python3 with your distribution package manager."
if ! python3 -c 'import tkinter' >/dev/null 2>&1; then
    printf 'Tkinter is not installed. AquaStrap needs the system Tk bindings.\n' >&2
    if command -v apt-get >/dev/null 2>&1; then
        printf 'Run: sudo apt-get update && sudo apt-get install -y python3-tk\n' >&2
    elif command -v dnf >/dev/null 2>&1; then
        printf 'Run: sudo dnf install python3-tkinter\n' >&2
    elif command -v pacman >/dev/null 2>&1; then
        printf 'Run: sudo pacman -S tk\n' >&2
    else
        printf 'Install the Tkinter package for your distribution, usually named python3-tk or python3-tkinter.\n' >&2
    fi
    exit 1
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$DESKTOP_DIR"

cp -f "$SCRIPT_DIR"/*.py "$INSTALL_DIR"/
mkdir -p "$INSTALL_DIR"/images
cp -rf "$SCRIPT_DIR"/images/. "$INSTALL_DIR"/images/
cp -f "$SCRIPT_DIR"/README.md "$INSTALL_DIR"/
cp -f "$SCRIPT_DIR"/requirements.txt "$INSTALL_DIR/"
chmod 0644 "$INSTALL_DIR"/*.py "$INSTALL_DIR"/*.md "$INSTALL_DIR"/*.txt
find "$INSTALL_DIR"/images -type f -exec chmod 0644 {} +

cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
exec python3 "$INSTALL_DIR/app.py" "\$@"
EOF
chmod 0755 "$LAUNCHER"

cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=${APP_NAME}
Comment=Configure Sober Roblox on Linux
Exec=${LAUNCHER}
Icon=${INSTALL_DIR}/images/AquaStrap/AquaStrap.png
Terminal=false
Categories=Game;Utility;Settings;
StartupNotify=true
EOF
chmod 0644 "$DESKTOP_FILE"

printf '\n%s installed successfully.\n' "$APP_NAME"
printf 'Launch it with: %s\n' "$LAUNCHER"
printf 'If ~/.local/bin is not in PATH, use the desktop application menu or run:\n'
printf '  python3 %s/app.py\n' "$INSTALL_DIR"
