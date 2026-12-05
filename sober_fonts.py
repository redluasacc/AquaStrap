from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

FONT_STEM = "AquaStrapFont"
MARKER = ".aquastrap-font"
SUPPORTED_SUFFIXES = {".ttf", ".otf", ".ttc"}
FAMILY_PREFIX = "assets/content/fonts/families/"


class FontOverlayError(RuntimeError):
    pass


def sober_data_dir() -> Path:
    return Path.home() / ".var/app/org.vinegarhq.Sober/data/sober"


def _base_apk(data_dir: Path) -> Path:
    candidates = [
        path
        for path in sorted((data_dir / "packages").glob("*/com.roblox.client/base.apk"))
        if path.is_file()
    ]
    if not candidates:
        raise FontOverlayError(
            "Sober's Roblox files were not found. Launch Sober once, then try again."
        )
    for preferred in ("x86_64", "aarch64"):
        for path in candidates:
            if path.parent.parent.name == preferred:
                return path
    return candidates[0]


def _family_payloads(apk: Path) -> list[tuple[str, dict]]:
    try:
        with zipfile.ZipFile(apk) as archive:
            payloads: list[tuple[str, dict]] = []
            for name in archive.namelist():
                if not (name.startswith(FAMILY_PREFIX) and name.endswith(".json")):
                    continue
                try:
                    data = json.loads(archive.read(name))
                except (ValueError, KeyError):
                    continue
                family_name = (
                    str(data.get("name", "")) if isinstance(data, dict) else ""
                )
                if "emoji" in name.lower() or "emoji" in family_name.lower():
                    continue
                faces = data.get("faces") if isinstance(data, dict) else None
                if not isinstance(faces, list):
                    continue
                if not any(
                    isinstance(face, dict) and "assetId" in face for face in faces
                ):
                    continue
                payloads.append((Path(name).name, data))
            return payloads
    except (OSError, zipfile.BadZipFile) as error:
        raise FontOverlayError(
            f"Sober's Roblox package could not be read: {error}"
        ) from error


def apply_font(source: Path) -> Path:
    source = Path(source)
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise FontOverlayError("Choose a .ttf, .otf, or .ttc font.")
    if not source.is_file():
        raise FontOverlayError("The selected font file no longer exists.")

    data_dir = sober_data_dir()
    apk = _base_apk(data_dir)
    payloads = _family_payloads(apk)
    if not payloads:
        raise FontOverlayError("No Roblox font families were found in Sober's package.")

    fonts_dir = data_dir / "asset_overlay/content/fonts"
    families_dir = fonts_dir / "families"
    try:
        fonts_dir.mkdir(parents=True, exist_ok=True)
        families_dir.mkdir(parents=True, exist_ok=True)
        target = fonts_dir / f"{FONT_STEM}{suffix}"
        asset_id = f"rbxasset://fonts/{target.name}"
        for old in fonts_dir.glob(f"{FONT_STEM}.*"):
            if old != target:
                old.unlink()
        shutil.copy2(source, target)
        for name, data in payloads:
            for face in data["faces"]:
                if isinstance(face, dict) and "assetId" in face:
                    face["assetId"] = asset_id
            (families_dir / name).write_text(
                json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        (fonts_dir / MARKER).write_text(source.name + "\n", encoding="utf-8")
    except OSError as error:
        raise FontOverlayError(
            f"Could not write to Sober's overlay: {error}"
        ) from error
    return target


def current_font() -> str | None:
    try:
        name = (
            (sober_data_dir() / "asset_overlay/content/fonts" / MARKER)
            .read_text(encoding="utf-8")
            .strip()
        )
    except OSError:
        return None
    return name or None
