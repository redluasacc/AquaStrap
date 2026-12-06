#!/usr/bin/env bash
set -Eeuo pipefail

APP_NAME="AquaStrap Version Vet"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="${HOME}/.local/share/aquastrap"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${HOME}/.local/share/applications"
LAUNCHER="${BIN_DIR}/aquastrap"
DESKTOP_FILE="${DESKTOP_DIR}/aquastrap.desktop"
CONFIG_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/aquastrap"
CACHE_DIR="${XDG_CACHE_HOME:-${HOME}/.cache}/aquastrap"

fail() {
    printf 'Error: %s\n' "$1" >&2
    exit 1
}

usage() {
    cat <<EOF
${APP_NAME} installer

  ./installer.sh              install for the current user
  ./installer.sh --uninstall  remove the installed program
  ./installer.sh --purge      remove the program and AquaStrap's own data
  ./installer.sh --help       show this message

Sober's configuration, and the backups AquaStrap keeps beside it, are never removed.
EOF
}

UNINSTALL=0
PURGE=0
for argument in "$@"; do
    case "$argument" in
        --uninstall|-u) UNINSTALL=1 ;;
        --purge) UNINSTALL=1 ; PURGE=1 ;;
        --help|-h) usage; exit 0 ;;
        *) usage >&2; fail "Unknown option: $argument" ;;
    esac
done

remove_path() {
    if [ -e "$1" ] || [ -L "$1" ]; then
        rm -rf -- "$1"
        printf 'Removed %s\n' "$1"
    else
        printf 'Not found: %s\n' "$1"
    fi
}

if [ "$UNINSTALL" -eq 1 ]; then
    printf 'Uninstalling %s\n' "$APP_NAME"
    remove_path "$LAUNCHER"
    remove_path "$DESKTOP_FILE"
    remove_path "$INSTALL_DIR"
    if [ "$PURGE" -eq 1 ]; then
        remove_path "$CONFIG_DIR"
        remove_path "$CACHE_DIR"
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
    fi
    printf '\nDone. '
    if [ "$PURGE" -eq 0 ]; then
        printf 'Settings and overlay cache were kept; rerun with --purge to remove them.\n'
    else
        printf 'Program, settings and cache were removed.\n'
    fi
    exit 0
fi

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
mkdir -p "$INSTALL_DIR"/images "$INSTALL_DIR"/sounds
cp -rf "$SCRIPT_DIR"/images/. "$INSTALL_DIR"/images/
cp -rf "$SCRIPT_DIR"/sounds/. "$INSTALL_DIR"/sounds/
cp -f "$SCRIPT_DIR"/README.md "$INSTALL_DIR"/
cp -f "$SCRIPT_DIR"/requirements.txt "$INSTALL_DIR/"
chmod 0644 "$INSTALL_DIR"/*.py "$INSTALL_DIR"/*.md "$INSTALL_DIR"/*.txt
find "$INSTALL_DIR"/images -type f -exec chmod 0644 {} +
find "$INSTALL_DIR"/sounds -type f -exec chmod 0644 {} +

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
