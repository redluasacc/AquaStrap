"""GameBanana API access and safe archive handling for Roblox mods.

The public apiv11 endpoints used here are unofficial but stable enough for a
small browser: Mod/Index lists a game's mods, Mod/<id> returns its files, and
media URLs are served from images.gamebanana.com.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterable

API_ROOT = "https://gamebanana.com/apiv11"
GAME_ID = 2879  # GameBanana's Roblox hub
USER_AGENT = "AquaStrap/1.0 (+https://github.com/redluasacc/AquaStrap)"
SORTS = {
    "popular": "Generic_MostLiked",
    "newest": "Generic_NewAndUpdated",
}
ARCHIVE_SUFFIXES = {".zip", ".7z", ".rar"}
BLOCKED_SUFFIXES = {
    ".exe", ".dll", ".so", ".sh", ".bat", ".cmd", ".com", ".msi", ".dylib",
}
MAX_API_BYTES = 4 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_EXTRACTED_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_FILES = 20_000
DOWNLOAD_HOSTS = ("gamebanana.com", "images.gamebanana.com")


class GameBananaError(RuntimeError):
    """A GameBanana request or archive operation failed."""


@dataclass(frozen=True)
class ModFile:
    id: int
    name: str
    size: int
    url: str
    md5: str = ""


@dataclass(frozen=True)
class ModSummary:
    id: int
    name: str
    author: str
    category: str
    thumbnail_url: str
    profile_url: str
    likes: int = 0
    views: int = 0
    date_added: int = 0
    version: str = ""
    has_files: bool = True
    obsolete: bool = False


@dataclass(frozen=True)
class ModPage:
    items: list[ModSummary]
    page: int
    per_page: int
    record_count: int
    has_next: bool


@dataclass(frozen=True)
class DownloadedArchive:
    path: Path
    file: ModFile


def _text(value: object) -> str:
    return html.unescape(str(value or "")).strip()


def _int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _image_url(media: object) -> str:
    if not isinstance(media, dict):
        return ""
    images = media.get("_aImages")
    if not isinstance(images, list) or not images:
        return ""
    image = images[0]
    if not isinstance(image, dict):
        return ""
    base = _text(image.get("_sBaseUrl")).rstrip("/")
    filename = _text(image.get("_sFile220") or image.get("_sFile"))
    if not base or not filename:
        return ""
    return f"{base}/{filename}"


def _summary(record: object) -> ModSummary | None:
    if not isinstance(record, dict):
        return None
    mod_id = _int(record.get("_idRow"))
    if mod_id <= 0 or str(record.get("_sModelName") or "Mod") != "Mod":
        return None
    submitter = record.get("_aSubmitter")
    author = _text(submitter.get("_sName")) if isinstance(submitter, dict) else ""
    root = record.get("_aRootCategory")
    sub = record.get("_aSubCategory")
    category = " / ".join(
        part for part in (
            _text(root.get("_sName")) if isinstance(root, dict) else "",
            _text(sub.get("_sName")) if isinstance(sub, dict) else "",
        ) if part
    )
    return ModSummary(
        id=mod_id,
        name=_text(record.get("_sName")) or f"Mod {mod_id}",
        author=author,
        category=category,
        thumbnail_url=_image_url(record.get("_aPreviewMedia")),
        profile_url=_text(record.get("_sProfileUrl"))
        or f"https://gamebanana.com/mods/{mod_id}",
        likes=_int(record.get("_nLikeCount")),
        views=_int(record.get("_nViewCount")),
        date_added=_int(record.get("_tsDateAdded")),
        version=_text(record.get("_sVersion")),
        has_files=bool(record.get("_bHasFiles", True)),
        obsolete=bool(record.get("_bIsObsolete", False)),
    )


def _check_host(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not any(
        host == allowed or host.endswith(f".{allowed}") for allowed in DOWNLOAD_HOSTS
    ):
        raise GameBananaError(f"Refusing a download from an untrusted host: {host or url}")


def _safe_member_name(name: str) -> PurePosixPath:
    cleaned = name.replace("\\", "/").strip()
    if not cleaned or cleaned.endswith("/"):
        return PurePosixPath(cleaned)
    if cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
        raise GameBananaError(f"Archive contains an absolute path: {name}")
    parts = PurePosixPath(cleaned).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise GameBananaError(f"Archive contains an unsafe path: {name}")
    if any(part.lower().endswith(tuple(BLOCKED_SUFFIXES)) for part in parts):
        raise GameBananaError(f"Archive contains an executable: {name}")
    return PurePosixPath(*parts)


def _validate_names(names: Iterable[str], *, sizes: Iterable[int] = ()) -> None:
    seen = 0
    total = 0
    for name in names:
        if not name or name.endswith("/"):
            continue
        _safe_member_name(name)
        seen += 1
        if seen > MAX_ARCHIVE_FILES:
            raise GameBananaError(f"Archive contains more than {MAX_ARCHIVE_FILES} files")
    for size in sizes:
        total += max(0, _int(size))
        if total > MAX_EXTRACTED_BYTES:
            raise GameBananaError("Archive expands beyond the allowed size limit")


def _zip_entries(path: Path) -> list[zipfile.ZipInfo]:
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        raise GameBananaError(f"Could not read the ZIP archive: {error}") from error
    with archive:
        entries = archive.infolist()
    for entry in entries:
        if entry.flag_bits & 0x1:
            raise GameBananaError("Password-protected archives are not supported")
        if (entry.external_attr >> 16) & 0o170000 == 0o120000:
            raise GameBananaError(f"Archive contains a symbolic link: {entry.filename}")
    return entries


def _seven_zip_binary() -> str | None:
    for name in ("7z", "7zz", "7za"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _external_names(path: Path) -> list[str]:
    """List an archive with whatever extractor is available."""
    binary = _seven_zip_binary()
    if binary:
        try:
            result = subprocess.run(
                [binary, "l", "-slt", "-ba", str(path)],
                capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise GameBananaError(f"Could not list the archive: {error}") from error
        if result.returncode != 0:
            raise GameBananaError(result.stderr.strip() or "Could not list the archive")
        names: list[str] = []
        for block in result.stdout.split("\n\n"):
            fields: dict[str, str] = {}
            for line in block.splitlines():
                key, separator, value = line.partition(" = ")
                if separator:
                    fields[key.strip()] = value.strip()
            name = fields.get("Path")
            attributes = fields.get("Attributes", "").upper()
            if name and "D" not in attributes.split():
                if "L" in attributes:
                    raise GameBananaError(f"Archive contains a symbolic link: {name}")
                names.append(name)
        return names
    if path.suffix.lower() == ".rar":
        for command in (["unrar", "lb", str(path)], ["bsdtar", "-tf", str(path)]):
            if shutil.which(command[0]) is None:
                continue
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.SubprocessError) as error:
                raise GameBananaError(f"Could not list the archive: {error}") from error
            if result.returncode == 0:
                return [line for line in result.stdout.splitlines() if line.strip()]
            raise GameBananaError(result.stderr.strip() or "Could not list the archive")
    if shutil.which("bsdtar"):
        try:
            result = subprocess.run(
                ["bsdtar", "-tf", str(path)], capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise GameBananaError(f"Could not list the archive: {error}") from error
        if result.returncode == 0:
            return [line for line in result.stdout.splitlines() if line.strip()]
    raise GameBananaError(
        "This archive needs 7z, unrar, or bsdtar installed. ZIP archives work without them."
    )


def validate_archive(path: Path) -> None:
    """Reject unsafe or oversized archives before any extraction begins."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in ARCHIVE_SUFFIXES:
        raise GameBananaError("Only .zip, .7z, and .rar mod archives are supported")
    if not path.is_file():
        raise GameBananaError("The downloaded archive no longer exists")
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise GameBananaError("The mod archive is larger than 512 MB")
    if suffix == ".zip":
        entries = _zip_entries(path)
        _validate_names((entry.filename for entry in entries),
                        sizes=(entry.file_size for entry in entries))
    else:
        _validate_names(_external_names(path))


def _extract_zip(path: Path, destination: Path) -> None:
    entries = _zip_entries(path)
    root = destination.resolve()
    total = 0
    with zipfile.ZipFile(path) as archive:
        for entry in entries:
            if entry.is_dir():
                continue
            member = _safe_member_name(entry.filename)
            target = destination.joinpath(*member.parts)
            resolved = target.resolve()
            if not resolved.is_relative_to(root):
                raise GameBananaError(f"Archive path escapes the destination: {entry.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            total += max(0, entry.file_size)
            if total > MAX_EXTRACTED_BYTES:
                raise GameBananaError("Archive expands beyond the allowed size limit")
            written = 0
            try:
                with archive.open(entry) as source, target.open("wb") as output:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > MAX_EXTRACTED_BYTES:
                            raise GameBananaError("Archive expands beyond the allowed size limit")
                        output.write(chunk)
            except (OSError, zipfile.BadZipFile) as error:
                raise GameBananaError(f"Could not extract {entry.filename}: {error}") from error


def _extract_external(path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    binary = _seven_zip_binary()
    if binary:
        command = [binary, "x", "-y", f"-o{destination}", str(path)]
    elif path.suffix.lower() == ".rar" and shutil.which("unrar"):
        command = ["unrar", "x", "-o+", str(path), str(destination) + "/"]
    elif shutil.which("bsdtar"):
        command = ["bsdtar", "-xf", str(path), "-C", str(destination)]
    else:
        raise GameBananaError(
            "This archive needs 7z, unrar, or bsdtar installed. ZIP archives work without them."
        )
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=180,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise GameBananaError(f"Could not extract the archive: {error}") from error
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        raise GameBananaError(detail[-1] if detail else "Could not extract the archive")


def _validate_tree(root: Path) -> None:
    root = root.resolve()
    count = 0
    total = 0
    for folder, dirs, files in os.walk(root, followlinks=False):
        base = Path(folder)
        for name in list(dirs):
            path = base / name
            if path.is_symlink():
                raise GameBananaError(f"Archive contains a symbolic link: {path.relative_to(root)}")
        for name in files:
            path = base / name
            if path.is_symlink():
                raise GameBananaError(f"Archive contains a symbolic link: {path.relative_to(root)}")
            if not path.resolve().is_relative_to(root):
                raise GameBananaError("Archive extracted a file outside its folder")
            if name.lower().endswith(tuple(BLOCKED_SUFFIXES)):
                raise GameBananaError(f"Archive contains an executable: {name}")
            count += 1
            if count > MAX_ARCHIVE_FILES:
                raise GameBananaError(f"Archive contains more than {MAX_ARCHIVE_FILES} files")
            try:
                total += path.stat().st_size
            except OSError as error:
                raise GameBananaError(f"Could not inspect an extracted file: {error}") from error
            if total > MAX_EXTRACTED_BYTES:
                raise GameBananaError("Archive expands beyond the allowed size limit")


def extract_archive(path: Path, destination: Path) -> None:
    """Extract a previously validated archive into an empty temporary folder."""
    validate_archive(path)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".zip":
        _extract_zip(path, destination)
    else:
        _extract_external(path, destination)
    _validate_tree(destination)


def safe_filename(name: str, fallback: str = "mod.zip") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", Path(name).name).strip(" .")
    return (cleaned[:120] or fallback)


def _check_size(value: int, label: str) -> None:
    if value > MAX_ARCHIVE_BYTES:
        raise GameBananaError(f"{label} is larger than the 512 MB limit")


class GameBananaClient:
    def __init__(self, *, timeout: float = 20.0):
        self.timeout = timeout

    def _json(self, path: str, params: dict | None = None) -> dict:
        url = f"{API_ROOT}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(MAX_API_BYTES + 1)
        except urllib.error.HTTPError as error:
            raise GameBananaError(
                f"GameBanana returned HTTP {error.code} for {path}"
            ) from error
        except (OSError, urllib.error.URLError) as error:
            raise GameBananaError(f"Could not reach GameBanana: {error}") from error
        if len(raw) > MAX_API_BYTES:
            raise GameBananaError("GameBanana returned an oversized response")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GameBananaError("GameBanana returned invalid JSON") from error
        if not isinstance(data, dict):
            raise GameBananaError("GameBanana returned an unexpected response")
        return data

    def browse(
        self, query: str = "", *, sort: str = "popular", page: int = 1,
        per_page: int = 8,
    ) -> ModPage:
        page = max(1, int(page))
        per_page = max(1, min(50, int(per_page)))
        params = {
            "_nPage": page,
            "_nPerpage": per_page,
            "_sSort": SORTS.get(sort, SORTS["popular"]),
            "_aFilters[Generic_Game]": GAME_ID,
        }
        query = query.strip()
        if query:
            params["_aFilters[Generic_Name]"] = f"contains,{query}"
        data = self._json("/Mod/Index", params)
        records = data.get("_aRecords")
        if not isinstance(records, list):
            raise GameBananaError("GameBanana returned no mod records")
        items = [item for item in (_summary(record) for record in records) if item]
        metadata = data.get("_aMetadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        count = _int(metadata.get("_nRecordCount"), len(items))
        has_next = page * per_page < count
        if metadata.get("_bIsComplete") is True:
            has_next = False
        return ModPage(
            items=items, page=page, per_page=per_page,
            record_count=count, has_next=has_next,
        )

    def mod_files(self, mod_id: int) -> list[ModFile]:
        data = self._json(f"/Mod/{int(mod_id)}", {"_csvProperties": "_aFiles"})
        records = data.get("_aFiles")
        if not isinstance(records, list):
            return []
        files: list[ModFile] = []
        for record in records:
            if not isinstance(record, dict):
                continue
            name = _text(record.get("_sFile"))
            url = _text(record.get("_sDownloadUrl"))
            if not name or not url:
                continue
            files.append(ModFile(
                id=_int(record.get("_idRow")),
                name=name,
                size=_int(record.get("_nFilesize")),
                url=url,
                md5=_text(record.get("_sMd5Checksum")),
            ))
        return files

    def _download(self, url: str, target: Path, *, limit: int,
                  progress: Callable[[int, int], None] | None = None) -> int:
        _check_host(url)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        total = 0
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                final_url = response.geturl()
                _check_host(final_url)
                length = _int(response.headers.get("Content-Length"))
                if length:
                    _check_size(length, "The download")
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(target.name + ".part")
                with temporary.open("wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > limit:
                            raise GameBananaError("The download exceeded the 512 MB limit")
                        output.write(chunk)
                        if progress is not None:
                            progress(total, length)
                temporary.replace(target)
        except GameBananaError:
            target.unlink(missing_ok=True)
            raise
        except urllib.error.HTTPError as error:
            target.unlink(missing_ok=True)
            raise GameBananaError(f"Download failed with HTTP {error.code}") from error
        except (OSError, urllib.error.URLError) as error:
            target.unlink(missing_ok=True)
            raise GameBananaError(f"Download failed: {error}") from error
        _check_size(total, "The download")
        return total

    def download_archive(
        self, mod_id: int, destination: Path, *,
        progress: Callable[[int, int], None] | None = None,
    ) -> DownloadedArchive:
        files = self.mod_files(mod_id)
        candidates = [
            item for item in files if Path(item.name).suffix.lower() in ARCHIVE_SUFFIXES
        ]
        if not candidates:
            raise GameBananaError("This mod has no .zip, .7z, or .rar download")
        chosen = candidates[0]
        if chosen.size:
            _check_size(chosen.size, "The mod archive")
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        target = destination / f"{int(mod_id)}-{safe_filename(chosen.name)}"
        self._download(chosen.url, target, limit=MAX_ARCHIVE_BYTES, progress=progress)
        if chosen.md5:
            digest = hashlib.md5(target.read_bytes()).hexdigest()
            if digest.lower() != chosen.md5.lower():
                target.unlink(missing_ok=True)
                raise GameBananaError("The downloaded archive failed its checksum")
        return DownloadedArchive(path=target, file=chosen)

    def image(self, url: str) -> bytes:
        if not url:
            return b""
        _check_host(url)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = response.read(MAX_IMAGE_BYTES + 1)
        except (OSError, urllib.error.HTTPError, urllib.error.URLError) as error:
            raise GameBananaError(f"Could not load the thumbnail: {error}") from error
        if len(data) > MAX_IMAGE_BYTES:
            raise GameBananaError("The thumbnail is too large")
        return data
