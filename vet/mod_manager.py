"""Local Roblox mod storage, Windows-to-Android normalization, and staging.

A mod is unpacked into ``~/.local/share/aquastrap/mods/<mod_id>``. Only the
assets are staged into Sober's ``asset_overlay`` at launch; metadata and
FastFlags stay in AquaStrap's own library.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

from gamebanana import BLOCKED_SUFFIXES, extract_archive, validate_archive
from jsonc import header as jsonc_header, loads as jsonc_loads

FFLAG_FILES = {
    "fflags.json", "fastflags.json", "fast_flags.json", "flags.json",
}
SKIP_NAMES = {
    ".ds_store", "thumbs.db", "desktop.ini", "metadata.json",
}


class ModError(RuntimeError):
    """A mod could not be installed, normalized, or staged."""


def default_data_dir() -> Path:
    base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local/share"))
    return base / "aquastrap"


def default_mods_dir() -> Path:
    return default_data_dir() / "mods"


def default_overlay_dir() -> Path:
    return Path.home() / ".var/app/org.vinegarhq.Sober/data/sober/asset_overlay"


def default_config_path() -> Path:
    """Sober's config file; accept either spelling while preferring what exists."""
    root = Path.home() / ".var/app/org.vinegarhq.Sober/config/sober"
    for name in ("Config.json", "config.json"):
        path = root / name
        if path.exists():
            return path
    # Existing AquaStrap code uses lowercase; if neither exists, that is the
    # spelling Sober creates. Callers can always pass an explicit path.
    return root / "config.json"


def _safe_id(value: object) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "", str(value or "")).strip("_-")
    if not cleaned:
        raise ModError("The mod id is empty")
    return cleaned[:80]


def _json_object(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _fflags_from(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    nested = value.get("fflags")
    if isinstance(nested, dict):
        return {str(key): flag for key, flag in nested.items()}
    return {str(key): flag for key, flag in value.items()}


def _find_fflags(root: Path) -> dict[str, Any]:
    """Read a mod's FastFlags without mistaking arbitrary JSON for flags."""
    found: dict[str, Any] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        try:
            depth = len(path.relative_to(root).parts)
        except ValueError:
            continue
        if depth > 4:
            continue
        name = path.name.lower()
        if name not in FFLAG_FILES and name != "metadata.json":
            continue
        data = _json_object(path)
        if data is None:
            if name in FFLAG_FILES:
                raise ModError(f"{path.name} is not valid JSON")
            continue
        if name == "metadata.json":
            flags = _fflags_from(data.get("fflags") or data.get("fastflags"))
        else:
            flags = _fflags_from(data)
        found.update(flags)
    return found


def _root_folder(extracted: Path) -> Path:
    """Descend through the single wrapper folder common in mod archives."""
    current = extracted
    for _ in range(4):
        try:
            entries = [
                path for path in current.iterdir()
                if path.name.lower() not in {"__macosx", ".ds_store"}
            ]
        except OSError:
            break
        directories = [path for path in entries if path.is_dir()]
        files = [path for path in entries if not path.is_dir()]
        if len(directories) == 1 and not files:
            name = directories[0].name.lower()
            if name in {"content", "platformcontent", "android", "assets"}:
                break
            current = directories[0]
        else:
            break
    return current


def normalize_relative_path(relative: str | PurePosixPath) -> Path | None:
    """Map a Windows/PC asset path onto the Android overlay layout.

    ``PlatformContent/pc/content/...`` becomes ``content/...`` because that is
    the path Sober's asset overlay actually mirrors. Other PC platform files
    are remapped under ``android/`` instead of being left in a PC-only tree.
    """
    parts = [
        part for part in PurePosixPath(str(relative).replace("\\", "/")).parts
        if part not in ("", ".")
    ]
    if not parts:
        return None
    if ".." in parts:
        raise ModError(f"Unsafe mod path: {relative}")
    lowered = [part.lower() for part in parts]
    if lowered[0] == "assets":
        parts = parts[1:]
        lowered = lowered[1:]
    if not parts:
        return None
    if lowered[0] in ("__macosx", "__meta-inf"):
        return None
    if parts[-1].lower() in SKIP_NAMES:
        return None
    if len(parts) == 1 and lowered[0] in FFLAG_FILES:
        return None
    if parts[-1].lower().endswith(tuple(BLOCKED_SUFFIXES)):
        raise ModError(f"Mod contains an executable: {relative}")

    if lowered[0] == "platformcontent":
        if len(parts) >= 2 and lowered[1] == "pc":
            rest = parts[2:]
            if not rest:
                return None
            if rest[0].lower() == "content":
                return Path(*rest)
            return Path("android", *rest)
        if len(parts) >= 2 and lowered[1] == "android":
            rest = parts[2:]
            if rest and rest[0].lower() == "content":
                return Path(*rest)
            return Path("PlatformContent", "android", *rest)
        if len(parts) >= 2 and lowered[1] in {"ios", "durango", "xbox"}:
            return None
        return Path(*parts)
    if lowered[0] == "android":
        rest = parts[1:]
        if rest and rest[0].lower() == "content":
            return Path(*rest)
        return Path("android", *rest)
    if lowered[0] == "content":
        return Path(*parts)
    return Path(*parts)


def normalize_tree(source: Path, destination: Path) -> list[Path]:
    """Copy an extracted mod into normalized layout, returning its file paths."""
    root = _root_folder(source)
    destination.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    for folder, dirs, files in os.walk(root, followlinks=False):
        base = Path(folder)
        for name in list(dirs):
            path = base / name
            if path.is_symlink():
                raise ModError(f"Mod contains a symbolic link: {path.relative_to(root)}")
        for name in files:
            path = base / name
            if path.is_symlink():
                raise ModError(f"Mod contains a symbolic link: {path.relative_to(root)}")
            relative = normalize_relative_path(path.relative_to(root))
            if relative is None:
                continue
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(path, target)
            except OSError as error:
                raise ModError(f"Could not write {relative}: {error}") from error
            copied.append(relative)
    return copied


@dataclass
class ModRecord:
    id: str
    name: str
    author: str = ""
    version: str = ""
    source: str = "gamebanana"
    profile_url: str = ""
    thumbnail_url: str = ""
    enabled: bool = True
    priority: int = 10
    fflags: dict[str, Any] = field(default_factory=dict)
    installed_at: str = ""
    file_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "author": self.author,
            "version": self.version,
            "source": self.source,
            "profile_url": self.profile_url,
            "thumbnail_url": self.thumbnail_url,
            "enabled": bool(self.enabled),
            "priority": int(self.priority),
            "fflags": dict(self.fflags),
            "installed_at": self.installed_at,
            "file_count": int(self.file_count),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ModRecord":
        return cls(
            id=_safe_id(data.get("id")),
            name=str(data.get("name") or "Unnamed mod"),
            author=str(data.get("author") or ""),
            version=str(data.get("version") or ""),
            source=str(data.get("source") or "gamebanana"),
            profile_url=str(data.get("profile_url") or ""),
            thumbnail_url=str(data.get("thumbnail_url") or ""),
            enabled=bool(data.get("enabled", True)),
            priority=int(data.get("priority", 10) or 10),
            fflags=_fflags_from(data.get("fflags")),
            installed_at=str(data.get("installed_at") or ""),
            file_count=int(data.get("file_count", 0) or 0),
        )


@dataclass(frozen=True)
class StageResult:
    mods: int
    files: int
    fflags: int
    preserved: int


class ModStore:
    def __init__(
        self,
        *,
        mods_dir: Path | None = None,
        overlay_dir: Path | None = None,
        config_path: Path | None = None,
        state_path: Path | None = None,
    ):
        self.mods_dir = Path(mods_dir) if mods_dir is not None else default_mods_dir()
        self.overlay_dir = (
            Path(overlay_dir) if overlay_dir is not None else default_overlay_dir()
        )
        self.config_path = (
            Path(config_path) if config_path is not None else default_config_path()
        )
        self.state_path = (
            Path(state_path) if state_path is not None
            else self.mods_dir.parent / "staging_state.json"
        )

    def _mod_dir(self, mod_id: str) -> Path:
        return self.mods_dir / _safe_id(mod_id)

    def get(self, mod_id: str) -> ModRecord | None:
        metadata = self._mod_dir(mod_id) / "metadata.json"
        data = _json_object(metadata)
        if data is None:
            return None
        try:
            record = ModRecord.from_dict(data)
        except (TypeError, ValueError):
            return None
        if not (self._mod_dir(mod_id) / "metadata.json").is_file():
            return None
        return record

    def list(self) -> list[ModRecord]:
        if not self.mods_dir.is_dir():
            return []
        records: list[ModRecord] = []
        for folder in sorted(self.mods_dir.iterdir(), key=lambda path: path.name.lower()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            data = _json_object(folder / "metadata.json")
            if data is None:
                continue
            try:
                record = ModRecord.from_dict(data)
            except (TypeError, ValueError):
                continue
            records.append(record)
        return sorted(records, key=lambda item: (item.priority, item.name.lower(), item.id))

    def enabled(self) -> list[ModRecord]:
        return [record for record in self.list() if record.enabled]

    def _save(self, record: ModRecord) -> None:
        folder = self._mod_dir(record.id)
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / "metadata.json.tmp"
        temporary.write_text(
            json.dumps(record.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, folder / "metadata.json")

    def _next_priority(self) -> int:
        records = self.list()
        return (max((record.priority for record in records), default=0) + 10)

    def install_archive(
        self,
        archive: Path,
        *,
        mod_id: str | int,
        name: str,
        author: str = "",
        version: str = "",
        profile_url: str = "",
        thumbnail_url: str = "",
        source: str = "gamebanana",
    ) -> ModRecord:
        mod_id = _safe_id(mod_id)
        archive = Path(archive)
        validate_archive(archive)
        self.mods_dir.mkdir(parents=True, exist_ok=True)
        staging = self.mods_dir / f".installing-{mod_id}"
        old = self.mods_dir / f".old-{mod_id}"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        try:
            with tempfile.TemporaryDirectory(prefix=f"aquastrap-{mod_id}-") as temp:
                extracted = Path(temp) / "unpacked"
                extract_archive(archive, extracted)
                flags = _find_fflags(_root_folder(extracted))
                copied = normalize_tree(extracted, staging)
            if not copied:
                raise ModError("The archive has no usable asset files")

            previous = self.get(mod_id)
            record = ModRecord(
                id=mod_id,
                name=name or f"Mod {mod_id}",
                author=author,
                version=version,
                source=source,
                profile_url=profile_url,
                thumbnail_url=thumbnail_url,
                enabled=previous.enabled if previous else True,
                priority=previous.priority if previous else self._next_priority(),
                fflags=flags,
                installed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                file_count=len(copied),
            )
            self._save_to(staging, record)
            shutil.rmtree(old, ignore_errors=True)
            target = self._mod_dir(mod_id)
            if target.exists():
                target.replace(old)
            staging.replace(target)
            shutil.rmtree(old, ignore_errors=True)
            return record
        except ModError:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        except OSError as error:
            shutil.rmtree(staging, ignore_errors=True)
            raise ModError(f"Could not install the mod: {error}") from error

    def _save_to(self, folder: Path, record: ModRecord) -> None:
        metadata = folder / "metadata.json"
        metadata.write_text(
            json.dumps(record.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def set_enabled(self, mod_id: str, enabled: bool) -> ModRecord | None:
        record = self.get(mod_id)
        if record is None:
            return None
        record.enabled = bool(enabled)
        self._save(record)
        return record

    def remove(self, mod_id: str) -> bool:
        folder = self._mod_dir(mod_id)
        if not folder.is_dir():
            return False
        try:
            shutil.rmtree(folder)
        except OSError as error:
            raise ModError(f"Could not remove the mod: {error}") from error
        return True

    def move(self, mod_id: str, delta: int) -> None:
        records = self.list()
        index = next((i for i, record in enumerate(records) if record.id == _safe_id(mod_id)), -1)
        if index < 0:
            return
        target = index + (1 if delta > 0 else -1)
        if not 0 <= target < len(records):
            return
        records[index], records[target] = records[target], records[index]
        for position, record in enumerate(records, start=1):
            record.priority = position * 10
            self._save(record)

    # -- staging ----------------------------------------------------------
    def _load_state(self) -> dict[str, Any]:
        data = _json_object(self.state_path)
        if data is None:
            return {"managed_files": [], "managed_fflags": {}}
        files = data.get("managed_files")
        flags = data.get("managed_fflags")
        return {
            "managed_files": [str(item) for item in files] if isinstance(files, list) else [],
            "managed_fflags": flags if isinstance(flags, dict) else {},
        }

    def _save_state(self, managed_files: Iterable[str], managed_fflags: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "managed_files": sorted(set(str(item) for item in managed_files)),
            "managed_fflags": dict(managed_fflags),
        }
        temporary = self.state_path.with_name(self.state_path.name + ".tmp")
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.state_path)

    def _overlay_files(self) -> list[Path]:
        if not self.overlay_dir.is_dir():
            return []
        return [path for path in self.overlay_dir.rglob("*") if path.is_file()]

    def _preserve_unmanaged(self, managed: set[str], folder: Path) -> int:
        preserved = 0
        for path in self._overlay_files():
            try:
                relative = path.relative_to(self.overlay_dir).as_posix()
            except ValueError:
                continue
            if relative in managed:
                continue
            target = folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            preserved += 1
        return preserved

    def _clear_overlay(self) -> None:
        if self.overlay_dir.is_symlink():
            self.overlay_dir.unlink()
        elif self.overlay_dir.exists():
            shutil.rmtree(self.overlay_dir)
        self.overlay_dir.mkdir(parents=True, exist_ok=True)

    def _restore_unmanaged(self, folder: Path) -> None:
        if not folder.is_dir():
            return
        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(folder)
            target = self.overlay_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)

    def _merge_config(self, flags: dict[str, Any], previous: dict[str, Any]) -> int:
        if not flags and not previous and not self.config_path.exists():
            return 0
        data: dict[str, Any] = {}
        header = ""
        if self.config_path.exists():
            try:
                text = self.config_path.read_text(encoding="utf-8")
                loaded = jsonc_loads(text)
                header = jsonc_header(text)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ModError(
                    f"Sober's {self.config_path.name} is not valid JSON: {error}"
                ) from error
            if not isinstance(loaded, dict):
                raise ModError(
                    f"Sober's {self.config_path.name} must contain a JSON object"
                )
            data = loaded
        current = data.get("fflags")
        current_flags = dict(current) if isinstance(current, dict) else {}

        # Remove flags that AquaStrap applied last time if the user has not
        # changed their value. This keeps a disabled mod from leaving flags.
        for key, old_value in previous.items():
            if key in current_flags and current_flags[key] == old_value:
                current_flags.pop(key, None)
        current_flags.update(flags)
        if current_flags or "fflags" in data:
            data["fflags"] = current_flags
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.config_path.with_name(self.config_path.name + ".tmp")
        temporary.write_text(
            header + json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.config_path)
        return len(flags)

    def stage(self) -> StageResult:
        """Rebuild Sober's overlay from enabled mods, in priority order."""
        records = self.enabled()
        previous = self._load_state()
        managed_before = set(previous["managed_files"])
        preserve = Path(tempfile.mkdtemp(prefix="aquastrap-overlay-"))
        try:
            preserved = self._preserve_unmanaged(managed_before, preserve)
            self._clear_overlay()
            self._restore_unmanaged(preserve)

            managed_files: list[str] = []
            staged_flags: dict[str, Any] = {}
            for record in records:
                folder = self._mod_dir(record.id)
                if not folder.is_dir():
                    continue
                for source in folder.rglob("*"):
                    if not source.is_file():
                        continue
                    relative = source.relative_to(folder)
                    if relative.as_posix() == "metadata.json":
                        continue
                    target = self.overlay_dir / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, target)
                    managed_files.append(relative.as_posix())
                staged_flags.update(record.fflags)

            previous_flags = previous.get("managed_fflags")
            previous_flags = previous_flags if isinstance(previous_flags, dict) else {}
            self._merge_config(staged_flags, previous_flags)
            self._save_state(managed_files, staged_flags)
            return StageResult(
                mods=len(records),
                files=len(managed_files),
                fflags=len(staged_flags),
                preserved=preserved,
            )
        except ModError:
            raise
        except OSError as error:
            raise ModError(f"Could not stage mods: {error}") from error
        finally:
            shutil.rmtree(preserve, ignore_errors=True)


def stage_enabled_mods() -> StageResult:
    """Launch-time entry point used right before starting Sober."""
    return ModStore().stage()
