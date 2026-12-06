"""Small local music player for the in-game Dock.

The Dock is Tk-only, so playback is delegated to a command-line player. ffplay
and mpv support pause/resume through SIGSTOP/SIGCONT; PipeWire, PulseAudio and
ALSA tools are fallbacks. No Python audio dependency is added.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
from pathlib import Path

AUDIO_EXTENSIONS = {
    ".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav", ".webm", ".wma",
}
TRACK_LIMIT = 300


def music_dir() -> Path:
    """The user's Music folder, respecting XDG_MUSIC_DIR when it is set."""
    configured = os.environ.get("XDG_MUSIC_DIR")
    return Path(configured).expanduser() if configured else Path.home() / "Music"


def discover_tracks(folder: Path | None = None, limit: int = TRACK_LIMIT) -> list[Path]:
    """Audio files below the Music folder, in a stable, friendly order."""
    root = Path(folder) if folder is not None else music_dir()
    if not root.is_dir():
        return []
    tracks: list[Path] = []
    for current, directories, files in os.walk(root):
        directories[:] = sorted(
            name for name in directories if not name.startswith(".")
        )
        for name in sorted(files):
            if name.startswith("."):
                continue
            path = Path(current) / name
            if path.suffix.lower() in AUDIO_EXTENSIONS:
                tracks.append(path)
                if len(tracks) >= limit:
                    return tracks
    return tracks


def _title(path: Path) -> str:
    label = path.stem.replace("_", " ").replace("-", " ").strip()
    return " ".join(label.split()) or path.name


def _player_command(path: Path) -> list[str] | None:
    """A CLI player command for one file, preferring one with pause support."""
    candidates = (
        ("ffplay", ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)]),
        ("mpv", ["mpv", "--no-video", "--really-quiet", "--no-terminal", str(path)]),
        ("pw-play", ["pw-play", str(path)]),
        ("paplay", ["paplay", str(path)]),
        ("aplay", ["aplay", "-q", str(path)]),
    )
    for executable, command in candidates:
        if shutil.which(executable):
            return command
    return None


class MusicPlayer:
    """A small playlist and one subprocess at a time."""

    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder is not None else music_dir()
        self.tracks = discover_tracks(self.folder)
        self.index = -1
        self.paused = False
        self.error: str | None = None
        self._process: subprocess.Popen | None = None
        self._stopping = False

    # -- state ------------------------------------------------------------
    @property
    def current_title(self) -> str | None:
        if 0 <= self.index < len(self.tracks):
            return _title(self.tracks[self.index])
        return None

    @property
    def playing(self) -> bool:
        return (
            self._process is not None
            and self._process.poll() is None
            and not self.paused
        )

    @property
    def track_count(self) -> int:
        return len(self.tracks)

    def status_text(self) -> str:
        if self.error:
            return self.error
        if self._process is not None and self._process.poll() is None:
            return "Paused" if self.paused else "Playing"
        if self.tracks:
            return "Ready"
        return "No music found in ~/Music"

    # -- playlist ---------------------------------------------------------
    def refresh(self) -> None:
        current = self.tracks[self.index] if 0 <= self.index < len(self.tracks) else None
        self.tracks = discover_tracks(self.folder)
        self.index = self.tracks.index(current) if current in self.tracks else -1
        if not self.tracks:
            self.stop()

    def add_file(self, source: str | Path) -> bool:
        path = Path(source).expanduser()
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            self.error = "That file is not a supported audio track."
            return False
        if path not in self.tracks:
            self.tracks.append(path)
        self.index = self.tracks.index(path)
        return self._start()

    def _copy_into_library(self, source: Path) -> Path:
        """Copy an external track into the Music folder without overwriting."""
        self.folder.mkdir(parents=True, exist_ok=True)
        target = self.folder / source.name
        if target.exists():
            counter = 2
            while True:
                candidate = self.folder / f"{source.stem} ({counter}){source.suffix}"
                if not candidate.exists():
                    target = candidate
                    break
                counter += 1
                if counter > 999:
                    raise OSError("too many files with the same name")
        shutil.copy2(source, target)
        return target

    def import_file(self, source: str | Path) -> bool:
        """Save an external track into the Music folder, then play it."""
        path = Path(source).expanduser()
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            self.error = "That file is not a supported audio track."
            return False
        try:
            if path.resolve().is_relative_to(self.folder.resolve()):
                target = path
            else:
                target = self._copy_into_library(path)
        except OSError as error:
            self.error = f"Could not save the track to {self.folder}: {error}"
            return False
        return self.add_file(target)

    # -- controls ---------------------------------------------------------
    def play_index(self, index: int) -> bool:
        if not self.tracks:
            self.error = "No music found in ~/Music"
            return False
        try:
            self.index = max(0, min(len(self.tracks) - 1, int(index)))
        except (TypeError, ValueError):
            self.index = 0
        return self._start()

    def toggle(self) -> bool:
        if self._process is not None and self._process.poll() is None:
            if self.paused:
                return self._resume()
            return self._pause()
        if self._process is not None:
            if self.poll() and self._process is not None:
                return True
        if not self.tracks:
            self.error = "No music found in ~/Music"
            return False
        if self.index < 0:
            self.index = 0
        return self._start()

    def next(self) -> bool:
        if not self.tracks:
            self.error = "No music found in ~/Music"
            return False
        self.index = (self.index + 1) % len(self.tracks) if self.index >= 0 else 0
        return self._start()

    def previous(self) -> bool:
        if not self.tracks:
            self.error = "No music found in ~/Music"
            return False
        self.index = (self.index - 1) % len(self.tracks) if self.index >= 0 else 0
        return self._start()

    def stop(self) -> None:
        process, self._process = self._process, None
        was_paused = self.paused
        self._stopping = True
        self.paused = False
        if process is not None and process.poll() is None:
            if was_paused:
                try:
                    os.kill(process.pid, signal.SIGCONT)
                except OSError:
                    pass
            try:
                process.terminate()
            except OSError:
                pass

    def poll(self) -> bool:
        """Advance when a track finishes. Return True when the state changed."""
        process = self._process
        if process is None:
            return False
        code = process.poll()
        if code is None:
            return False
        self._process = None
        was_stopping = self._stopping
        self._stopping = False
        self.paused = False
        if was_stopping:
            return True
        if code == 0 and self.tracks:
            self.index = (self.index + 1) % len(self.tracks)
            self._start()
        elif code not in (0, None):
            self.error = f"The audio player exited with code {code}."
        return True

    # -- process ----------------------------------------------------------
    def _start(self) -> bool:
        self.stop()
        if not self.tracks or not (0 <= self.index < len(self.tracks)):
            self.error = "No music found in ~/Music"
            return False
        command = _player_command(self.tracks[self.index])
        if command is None:
            self.error = "Install ffplay, mpv, pw-play, paplay or aplay to play music."
            return False
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            self.error = f"Could not start the audio player: {error}"
            self._process = None
            return False
        self.paused = False
        self._stopping = False
        self.error = None
        return True

    def _pause(self) -> bool:
        return self._signal(signal.SIGSTOP, True)

    def _resume(self) -> bool:
        return self._signal(signal.SIGCONT, False)

    def _signal(self, number: int, paused: bool) -> bool:
        process = self._process
        if process is None or process.poll() is not None:
            return False
        try:
            os.kill(process.pid, number)
        except OSError:
            self.error = "The audio player could not be controlled."
            return False
        self.paused = paused
        return True
