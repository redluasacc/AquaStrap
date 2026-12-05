#!/usr/bin/env bash
set -Eeuo pipefail

main() {
    umask 022
    local app_name="AquaStrap version RIP"
    local archive_url="https://codeload.github.com/redluasacc/AquaStrap/tar.gz/refs/heads/main"
    local data_home="${XDG_DATA_HOME:-${HOME:?HOME is not set}/.local/share}"
    local install_dir="$data_home/aquastrap"
    local bin_dir="$HOME/.local/bin"
    local desktop_dir="$data_home/applications"
    local python="" candidate source_dir="" script_path="${BASH_SOURCE[0]:-}"
    local work="" lock_dir="$data_home/.aquastrap-install.lock"
    local locked=0 swapped=0 previous=0 finished=0

    fail() { printf '\nAquaStrap: %s\n' "$*" >&2; exit 1; }

    cleanup() {
        local status=$?
        trap - EXIT
        if [[ "$swapped" == 1 && "$finished" != 1 ]]; then
            printf '\nInstallation did not complete. Rolling back application files…\n' >&2
            rm -rf -- "$install_dir"
            if [[ "$previous" == 1 ]]; then
                if ! mv -- "$work/previous" "$install_dir"; then
                    printf 'Could not restore the previous installation. It is preserved at: %s/previous\n' "$work" >&2
                    [[ "$locked" != 1 ]] || rmdir -- "$lock_dir" 2>/dev/null || true
                    exit 1
                fi
            fi
            if [[ -f "$work/launcher-written" ]]; then
                if [[ -f "$work/old-launcher" ]]; then
                    cp -p -- "$work/old-launcher" "$bin_dir/aquastrap" || true
                else
                    rm -f -- "$bin_dir/aquastrap"
                fi
            fi
            if [[ -f "$work/desktop-written" ]]; then
                if [[ -f "$work/old-desktop" ]]; then
                    cp -p -- "$work/old-desktop" "$desktop_dir/aquastrap.desktop" || true
                else
                    rm -f -- "$desktop_dir/aquastrap.desktop"
                fi
            fi
        fi
        [[ -z "$work" ]] || rm -rf -- "$work"
        [[ "$locked" != 1 ]] || rmdir -- "$lock_dir" 2>/dev/null || true
        if [[ "$status" != 0 ]]; then
            printf 'Sober data and AquaStrap preferences were not changed.\n' >&2
        fi
        exit "$status"
    }

    [[ "$(uname -s)" == Linux ]] || fail 'This installer supports Linux only.'
    [[ "$EUID" != 0 ]] || fail 'Run this as your normal user, not with sudo or as root.'
    [[ "$HOME" == /* && "$data_home" == /* ]] || fail 'HOME and XDG_DATA_HOME must be absolute paths.'
    case "$HOME$data_home" in
        *$'\n'*|*$'\r'*) fail 'Installation paths must not contain newlines.' ;;
    esac
    for candidate in python3 python3.14 python3.13 python3.12 python3.11; do
        if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
            python="$(command -v "$candidate")"
            break
        fi
    done
    [[ -n "$python" ]] || fail 'Python 3.11+ is required. Install a supported Python through your distribution, then retry.'
    "$python" -c 'import venv, ensurepip' 2>/dev/null || fail 'Python venv/ensurepip is missing. On Debian/Ubuntu/Parrot, install the matching python3-venv package, then retry.'
    [[ ! -L "$install_dir" && ! -L "$bin_dir/aquastrap" && ! -L "$desktop_dir/aquastrap.desktop" ]] || fail 'An installation destination is a symbolic link. Review it manually before installing.'
    [[ ! -e "$install_dir" || -d "$install_dir" ]] || fail 'The application destination exists but is not a directory.'
    [[ ! -d "$bin_dir/aquastrap" && ! -d "$desktop_dir/aquastrap.desktop" ]] || fail 'A launcher destination is a directory. Review it manually.'

    mkdir -p -- "$data_home" "$bin_dir" "$desktop_dir"
    mkdir -- "$lock_dir" 2>/dev/null || fail "Another installation may be running. If a previous run was interrupted, remove this empty lock directory after checking: $lock_dir"
    locked=1
    trap cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    work="$(mktemp -d "$data_home/.aquastrap-install.XXXXXXXX")"

    if [[ -n "$script_path" && -f "$script_path" ]]; then
        source_dir="$(cd -- "$(dirname -- "$script_path")" && pwd -P)"
        if [[ ! -f "$source_dir/app.py" || ! -f "$source_dir/game_links.py" || ! -f "$source_dir/requirements.txt" || ! -d "$source_dir/images" ]]; then
            source_dir=""
        fi
    fi
    if [[ -z "$source_dir" ]]; then
        command -v curl >/dev/null || fail 'curl is required to download AquaStrap.'
        printf '\n%s · Downloading application files from GitHub…\n' "$app_name"
        curl --fail --show-error --location --retry 3 --connect-timeout 20 --max-time 180 \
            --max-filesize 67108864 --proto '=https' --proto-redir '=https' \
            "$archive_url" --output "$work/source.tar.gz" || fail 'Download failed. Check your connection and retry.'
        "$python" - "$work/source.tar.gz" "$work/source" <<'PY'
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile

archive, destination = Path(sys.argv[1]), Path(sys.argv[2])
if archive.stat().st_size > 67_108_864:
    raise SystemExit("Archive exceeds the download limit")
with tarfile.open(archive, "r:gz") as source:
    total = 0
    count = 0
    for member in source:
        count += 1
        total += member.size
        if count > 10_000 or total > 104_857_600:
            raise SystemExit("Archive exceeds extraction limits")
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != "AquaStrap-main":
            raise SystemExit("Unsafe path in source archive")
        if not member.isdir() and not member.isfile():
            raise SystemExit("Links and special files are not permitted in source archives")
        target = destination.joinpath(*path.parts)
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as incoming, target.open("wb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
PY
        source_dir="$work/source/AquaStrap-main"
    else
        printf '\n%s · Installing from local source…\n' "$app_name"
    fi

    "$python" - "$source_dir" "$work/app" <<'PY'
from pathlib import Path
import shutil
import sys

source, target = map(Path, sys.argv[1:])
required = ["app.py", "ui.py", "game_links.py", "games.py", "health.py", "run.sh", "requirements.txt", "images/AquaStrap/Version-R-Icon.png"]
for name in required:
    if not (source / name).is_file():
        raise SystemExit("Incomplete source download: missing " + name)
target.mkdir()
files = list(source.glob("*.py"))
for name in ["run.sh", "installer.sh", "requirements.txt", "README.md", "LICENSE", "LICENSE-NEW-WORK", "LICENSE_PENDING", "THIRD_PARTY.md", "SECURITY.md", "CHANGELOG.md"]:
    if (source / name).is_file():
        files.append(source / name)
for item in files:
    if item.is_symlink():
        raise SystemExit("Symbolic links are not permitted in application source")
    shutil.copy2(item, target / item.name)
images = source / "images"
if images.is_symlink() or any(p.is_symlink() for p in images.rglob("*")):
    raise SystemExit("Symbolic links are not permitted in application images")
shutil.copytree(images, target / "images")
PY

    if [[ -e "$install_dir" ]]; then
        mv -- "$install_dir" "$work/previous"
        previous=1
    fi
    swapped=1
    mv -- "$work/app" "$install_dir"
    printf '\nCreating the private Python environment…\n'
    "$python" -m venv "$install_dir/.venv" || fail 'Could not create the Python environment. Check python3-venv, free disk space and directory permissions.'
    printf '\nInstalling Python dependencies. This may take a few minutes…\n'
    "$install_dir/.venv/bin/python" -m pip --disable-pip-version-check install \
        --no-input -r "$install_dir/requirements.txt" </dev/null || fail 'Dependency installation failed. Check the message above, network access and Python compatibility.'
    QT_QPA_PLATFORM=offscreen "$install_dir/.venv/bin/python" -c \
        'import ctypes
import os
from pathlib import Path
import PySide6
from PySide6.QtWidgets import QApplication
import PIL
if not os.environ.get("WAYLAND_DISPLAY"):
    ctypes.CDLL(str(Path(PySide6.__file__).parent / "Qt/plugins/platforms/libqxcb.so"))
app = QApplication([])' </dev/null || fail 'Qt could not start. On Debian/Ubuntu/Parrot try: sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxkbcommon-x11-0 libegl1 libgl1 libdbus-1-3'
    chmod +x -- "$install_dir/run.sh"

    "$python" - "$install_dir" "$work" "$bin_dir/aquastrap" <<'PY'
from pathlib import Path
import shlex
import sys

install, work, launcher = map(Path, sys.argv[1:])
content = "#!/usr/bin/env bash\nexec " + shlex.quote(str(install / ".venv/bin/python")) + " " + shlex.quote(str(install / "app.py")) + ' "$@"\n'
(work / "launcher").write_text(content, encoding="utf-8")
(work / "launcher").chmod(0o755)
def string(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")
def argument(value):
    raw = str(value).replace("%", "%%")
    raw = raw.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    return '"' + string(raw) + '"'
entry = "\n".join([
    "[Desktop Entry]", "Type=Application", "Name=AquaStrap version RIP",
    "Comment=Launch games and manage your Linux clients",
    "Exec=" + argument(launcher),
    "Icon=" + string(install / "images/AquaStrap/Version-R-Icon.png"),
    "Terminal=false", "Categories=Game;Utility;Settings;", "StartupNotify=true", "",
])
(work / "aquastrap.desktop").write_text(entry, encoding="utf-8")
(work / "aquastrap.desktop").chmod(0o644)
PY
    [[ ! -f "$bin_dir/aquastrap" ]] || cp -p -- "$bin_dir/aquastrap" "$work/old-launcher"
    [[ ! -f "$desktop_dir/aquastrap.desktop" ]] || cp -p -- "$desktop_dir/aquastrap.desktop" "$work/old-desktop"
    touch "$work/launcher-written"
    mv -f -- "$work/launcher" "$bin_dir/aquastrap"
    touch "$work/desktop-written"
    mv -f -- "$work/aquastrap.desktop" "$desktop_dir/aquastrap.desktop"
    finished=1
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$desktop_dir" >/dev/null 2>&1 || true
    fi
    printf '\n%s installed successfully!\n' "$app_name"
    printf 'Open it from your application menu, or run:\n  "%s/aquastrap"\n' "$bin_dir"
    case ":$PATH:" in
        *":$bin_dir:"*) ;;
        *) printf 'The short aquastrap command may require logging out and back in so ~/.local/bin is on PATH.\n' ;;
    esac
    printf 'Sober and Studio are separate: install them from Setup inside AquaStrap.\n'
    printf 'Your existing client data and AquaStrap preferences were not replaced.\n'
    exit 0
}

main "$@"
