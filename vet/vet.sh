        "$python" - "$work/source.tar.gz" "$work/source" <<'PY'
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile

archive, destination = Path(sys.argv[1]), Path(sys.argv[2])
if archive.stat().st_size > 67_108_864:
    raise SystemExit("Archive exceeds the download limit")

prefix = ("AquaStrap-main", "vet")
with tarfile.open(archive, "r:gz") as source:
    total = 0
    count = 0

    for member in source:
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise SystemExit("Unsafe path in source archive")
        if path.parts[:2] != prefix:
            continue
        if len(path.parts) == 2:
            if not member.isdir():
                raise SystemExit("Invalid Vet directory entry in source archive")
            continue
        if not member.isdir() and not member.isfile():
            raise SystemExit("Links and special files are not permitted in Vet source")
        count += 1
        total += member.size
        if count > 5000 or total > 104_857_600:
            raise SystemExit("Vet source exceeds extraction limits")

        relative = path.parts[2:]
        target = destination.joinpath(*relative)

        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            incoming = source.extractfile(member)
            if incoming is None:
                raise SystemExit("Could not read a file from the source archive")
            with incoming, target.open("wb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)

if not destination.is_dir():
    raise SystemExit("The repository archive does not contain the vet/ directory")
PY
        source_dir="$work/source"
    else
        printf '\n%s · Installing from local Vet source…\n' "$app_name"
    fi

    "$python" - "$source_dir" "$work/app" <<'PY'
from pathlib import Path
import shutil
import sys

source, target = map(Path, sys.argv[1:])
required = ["app.py", "requirements.txt", "images"]
for name in required:
    item = source / name
    if not item.exists() or (name == "images" and not item.is_dir()):
        raise SystemExit("Incomplete Vet source: missing " + name)

if (source / "app.py").is_symlink() or (source / "requirements.txt").is_symlink():
    raise SystemExit("Symbolic links are not permitted in Vet source")

target.mkdir()
for item in source.iterdir():
    if item.is_symlink():
        raise SystemExit("Symbolic links are not permitted in Vet source")
    if item.is_file() and (item.suffix == ".py" or item.name in {
        "README.md", "requirements.txt", "LICENSE", "LICENSE-NEW-WORK",
        "LICENSE_PENDING", "THIRD_PARTY.md", "SECURITY.md", "CHANGELOG.md"
    }):
        shutil.copy2(item, target / item.name)

images = source / "images"
if any(p.is_symlink() for p in images.rglob("*")):
    raise SystemExit("Symbolic links are not permitted in Vet images")
shutil.copytree(images, target / "images")
PY

    if [[ -e "$install_dir" ]]; then
        mv -- "$install_dir" "$work/previous"
        previous=1
    fi

    swapped=1
    mv -- "$work/app" "$install_dir"

    printf '\nCreating the private Python environment…\n'
    "$python" -m venv "$install_dir/.venv" ||
        fail 'Could not create the Python environment. Check python3-venv, free disk space and directory permissions.'

    printf '\nInstalling Vet Python dependencies. This may take a few minutes…\n'
    "$install_dir/.venv/bin/python" -m pip --disable-pip-version-check install \
        --no-input -r "$install_dir/requirements.txt" </dev/null ||
        fail 'Dependency installation failed. Check the message above, network access and Python compatibility.'

    "$install_dir/.venv/bin/python" -c 'import tkinter' </dev/null ||
        fail 'Tkinter is not available to the installed Python environment.'

    "$python" - "$install_dir" "$work" <<'PY'
from pathlib import Path
import shlex
import sys

install, work = map(Path, sys.argv[1:])
launcher = Path.home() / ".local/bin/aquastrap-vet"
python = install / ".venv/bin/python"
app = install / "app.py"

content = "#!/usr/bin/env bash\nexec " + shlex.quote(str(python)) + " " + shlex.quote(str(app)) + ' "$@"\n'
(work / "launcher").write_text(content, encoding="utf-8")
(work / "launcher").chmod(0o755)

def desktop_value(value):
    return str(value).replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r")

icon_candidates = [
    install / "images/AquaStrap/AquaStrap.png",
    install / "images/AquaStrap.png",
]
icon = next((item for item in icon_candidates if item.is_file()), None)

entry = [
    "[Desktop Entry]",
    "Type=Application",
    "Name=AquaStrap version Vet",
    "Comment=Configure Sober Roblox on Linux",
    "Exec=" + desktop_value(launcher),
]
if icon is not None:
    entry.append("Icon=" + desktop_value(icon))
entry += [
    "Terminal=false",
    "Categories=Game;Utility;Settings;",
    "StartupNotify=true",
    "",
]
(work / "aquastrap-vet.desktop").write_text("\n".join(entry), encoding="utf-8")
(work / "aquastrap-vet.desktop").chmod(0o644)
PY

    [[ ! -f "$launcher" ]] || cp -p -- "$launcher" "$work/old-launcher"
    [[ ! -f "$desktop_file" ]] || cp -p -- "$desktop_file" "$work/old-desktop"

    touch "$work/launcher-written"
    mv -f -- "$work/launcher" "$launcher"

    touch "$work/desktop-written"
    mv -f -- "$work/aquastrap-vet.desktop" "$desktop_file"

    finished=1

    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$desktop_dir" >/dev/null 2>&1 || true
    fi

    printf '\n%s installed successfully!\n' "$app_name"
    printf 'Open it from your application menu, or run:\n  "%s"\n' "$launcher"
    case ":$PATH:" in
        *":$bin_dir:"*) ;;
        *) printf 'The short aquastrap-vet command may require logging out and back in so ~/.local/bin is on PATH.\n' ;;
    esac
    printf 'Your AquaStrap Rip installation is separate and was not replaced.\n'
    exit 0
}

main "$@"
