#!/usr/bin/env bash
set -Eeuo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
command -v python3 >/dev/null || { echo 'Install Python 3.11+ first.' >&2; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || { echo 'Python 3.11+ is required.' >&2; exit 1; }
if [[ ! -x "$HERE/.venv/bin/python" ]]; then
    printf '\nAquaStrap version RIP · Creating a local Python environment…\n'
    python3 -m venv "$HERE/.venv" || {
        printf '\nCould not create a venv. On Parrot/Debian/Ubuntu run:\n  sudo apt install python3-venv\nThen run this script again.\n' >&2
        exit 1
    }
fi
PYTHON="$HERE/.venv/bin/python"
if ! "$PYTHON" -c 'from importlib.metadata import version; import PySide6, PIL; assert version("PySide6-Essentials") == "6.12.1" and version("Pillow") == "13.0.0"' >/dev/null 2>&1; then
    printf '\nInstalling Qt and image support into .venv (internet needed on first run)…\n'
    "$PYTHON" -m pip install -r "$HERE/requirements.txt"
fi
if ! "$PYTHON" -c 'from PySide6.QtWidgets import QApplication' >/dev/null; then
    printf '\nQt could not load its system libraries. On Parrot/Debian/Ubuntu try:\n  sudo apt install libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1 libdbus-1-3\n' >&2
    exit 1
fi
exec "$PYTHON" "$HERE/app.py" "$@"
