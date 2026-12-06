"""Play the dock's open and close cues through whatever audio CLI is installed."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SOUND_DIR = Path(__file__).with_name("sounds")
OPEN_SOUND = SOUND_DIR / "DockOpen.wav"
CLOSE_SOUND = SOUND_DIR / "DockClose.wav"

_ENABLED = True

PLAYERS = (
    ("pw-play", lambda path: ["pw-play", str(path)]),
    ("paplay", lambda path: ["paplay", str(path)]),
    ("aplay", lambda path: ["aplay", "-q", str(path)]),
    ("ffplay", lambda path: ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)]),
    ("canberra-gtk-play", lambda path: ["canberra-gtk-play", "-f", str(path)]),
)


def set_enabled(value: bool) -> None:
    global _ENABLED
    _ENABLED = bool(value)


def enabled() -> bool:
    return _ENABLED


def play(path: Path) -> bool:
    """Start one cue without blocking the dock; False when nothing could play it."""
    if not _ENABLED or not path.is_file():
        return False
    for binary, build in PLAYERS:
        if shutil.which(binary) is None:
            continue
        try:
            subprocess.Popen(
                build(path),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            continue
        return True
    return False


def play_open() -> bool:
    return play(OPEN_SOUND)


def play_close() -> bool:
    return play(CLOSE_SOUND)
