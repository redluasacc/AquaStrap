"""Replace Roblox's default skybox through Sober's asset overlay.

Sober's Android build stores its sky faces as KTX textures. A DDS file renamed
to ``.tex`` is not loadable there, so image sources are encoded into a KTX
container here. Opaque DXT3 is used because Sober's KTX loader supports it and
it can be generated without an external texture tool.
"""

from __future__ import annotations

import io
import json
import struct
import zipfile
from pathlib import Path

from sober_fonts import FontOverlayError, _base_apk, sober_data_dir

FACES = ("bk", "dn", "ft", "lf", "rt", "up")
FACE_LABELS = {
    "bk": "back",
    "dn": "down",
    "ft": "front",
    "lf": "left",
    "rt": "right",
    "up": "up",
}
FACE_ALIASES = {
    "bk": {"bk", "back"},
    "dn": {"dn", "down", "bottom"},
    "ft": {"ft", "front"},
    "lf": {"lf", "left"},
    "rt": {"rt", "right"},
    "up": {"up", "top"},
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
TEXTURE_SUFFIXES = {".dds", ".ktx", ".tex"} | IMAGE_SUFFIXES
FACE_SIZE = 512
MARKER = ".aquastrap-skybox"
KTX_MAGIC = b"\xabKTX 11\xbb\r\n\x1a\n"
DDS_MAGIC = b"DDS "
ETC1_RGB8_OES = 0x8D64
DXT3_RGBA = 0x83F2
DXT5_RGBA = 0x83F3
GL_RGBA = 0x1908
SUPPORTED_KTX_FORMATS = {ETC1_RGB8_OES, DXT3_RGBA, DXT5_RGBA}


class SkyboxOverlayError(RuntimeError):
    """Raised when Sober's skybox overlay cannot be updated."""


def _sky_targets(apk: Path) -> dict[str, str]:
    """Map each cubemap face to its archive path inside Sober's Roblox APK."""
    try:
        with zipfile.ZipFile(apk) as archive:
            names = archive.namelist()
    except (OSError, zipfile.BadZipFile) as error:
        raise SkyboxOverlayError(f"Sober's Roblox package could not be read: {error}") from error
    targets: dict[str, str] = {}
    for name in names:
        lowered = name.lower()
        if "/textures/sky/" not in lowered or not lowered.endswith(".tex"):
            continue
        stem = lowered.rsplit("/", 1)[-1][: -len(".tex")]
        for face in FACES:
            if stem == f"sky512_{face}":
                targets.setdefault(face, name)
    return targets


def _face_sources(folder: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix.lower() not in TEXTURE_SUFFIXES:
            continue
        stem = path.stem.lower()
        if stem.startswith("sky512_"):
            stem = stem[len("sky512_"):]
        elif stem.startswith("sky512-"):
            stem = stem[len("sky512-"):]
        candidates = {stem}
        for separator in ("_", "-"):
            if separator in stem:
                candidates.add(stem.rsplit(separator, 1)[-1])
        for face, aliases in FACE_ALIASES.items():
            if candidates & aliases:
                found.setdefault(face, path)
    missing = [FACE_LABELS[face] for face in FACES if face not in found]
    if missing:
        raise SkyboxOverlayError(
            "The folder is missing " + ", ".join(missing) + ". Name the six faces "
            "back, down, front, left, right, and up (or sky512_bk/dn/ft/lf/rt/up)."
        )
    return found


# -- DXT3 ------------------------------------------------------------------
def _to_565(red: int, green: int, blue: int) -> int:
    return ((red >> 3) << 11) | ((green >> 2) << 5) | (blue >> 3)


def _from_565(value: int) -> tuple[int, int, int]:
    red = (value >> 11) & 0x1F
    green = (value >> 5) & 0x3F
    blue = value & 0x1F
    return (red << 3) | (red >> 2), (green << 2) | (green >> 4), (blue << 3) | (blue >> 2)


def _palette(color0: int, color1: int) -> tuple[tuple[int, int, int], ...]:
    first, second = _from_565(color0), _from_565(color1)
    return (
        first,
        second,
        tuple((2 * first[channel] + second[channel]) // 3 for channel in range(3)),
        tuple((first[channel] + 2 * second[channel]) // 3 for channel in range(3)),
    )


def _palette_error(block: bytes, palette: tuple[tuple[int, int, int], ...]):
    indices = bytearray(16)
    error = 0
    for index in range(16):
        red, green, blue = block[index * 3:index * 3 + 3]
        best_error, best_index = 0xFFFFFFFF, 0
        for color_index, (pr, pg, pb) in enumerate(palette):
            distance = (3 * (pr - red) ** 2 + 6 * (pg - green) ** 2 +
                        (pb - blue) ** 2)
            if distance < best_error:
                best_error, best_index = distance, color_index
        error += best_error
        indices[index] = best_index
    return error, indices


def _color_block(block: bytes) -> bytes:
    """Encode one opaque 4x4 RGB block as a DXT3 color block."""
    pixels = [(block[i], block[i + 1], block[i + 2]) for i in range(0, 48, 3)]
    color0 = _to_565(
        max(pixel[0] for pixel in pixels),
        max(pixel[1] for pixel in pixels),
        max(pixel[2] for pixel in pixels),
    )
    color1 = _to_565(
        min(pixel[0] for pixel in pixels),
        min(pixel[1] for pixel in pixels),
        min(pixel[2] for pixel in pixels),
    )
    if color0 < color1:
        color0, color1 = color1, color0
    elif color0 == color1 and color0 < 0xFFFF:
        color0 += 1
    palette = _palette(color0, color1)
    _, indices = _palette_error(block, palette)
    bits = 0
    for index, value in enumerate(indices):
        bits |= value << (2 * index)
    return struct.pack("<HHI", color0, color1, bits)


def _encode_dxt3_image(image) -> bytes:
    width, height = image.size
    raw = image.tobytes()
    encoded = bytearray()
    for top in range(0, height, 4):
        for left in range(0, width, 4):
            block = bytearray(48)
            cursor = 0
            for y in range(4):
                row = min(top + y, height - 1) * width
                for x in range(4):
                    source = (row + min(left + x, width - 1)) * 3
                    block[cursor:cursor + 3] = raw[source:source + 3]
                    cursor += 3
            # DXT3's eight alpha bytes are all 0xFF for an opaque sky.
            encoded.extend(b"\xff" * 8)
            encoded.extend(_color_block(block))
    return bytes(encoded)


def _ktx_dxt3(image) -> bytes:
    """Build a KTX1 texture with a full opaque DXT3 mip chain."""
    from PIL import Image

    levels: list[bytes] = []
    level = image.convert("RGB")
    while True:
        levels.append(_encode_dxt3_image(level))
        if level.width <= 1 and level.height <= 1:
            break
        level = level.resize(
            (max(1, level.width // 2), max(1, level.height // 2)), Image.LANCZOS,
        )
    header = KTX_MAGIC + struct.pack(
        "<13I",
        0x04030201, 0, 1, 0, DXT3_RGBA, GL_RGBA,
        image.width, image.height, 0, 0, 1, len(levels), 0,
    )
    chunks = [header]
    for payload in levels:
        chunks.append(struct.pack("<I", len(payload)))
        chunks.append(payload)
    return b"".join(chunks)


# -- source conversion -----------------------------------------------------
def _ktx_info(data: bytes) -> tuple[int, int, int, int] | None:
    """Return (internal format, width, height, mip levels) for a KTX1 file."""
    if len(data) < 64 or not data.startswith(KTX_MAGIC):
        return None
    try:
        values = struct.unpack_from("<13I", data, 12)
    except struct.error:
        return None
    if values[0] != 0x04030201:
        return None
    internal, width, height, mips = values[4], values[6], values[7], values[11]
    if width <= 0 or height <= 0:
        return None
    return internal, width, height, mips


def _image_ktx(path: Path, data: bytes | None = None) -> bytes:
    try:
        from PIL import Image
    except ImportError as error:
        raise SkyboxOverlayError(
            "PNG, JPEG, WebP, and DDS faces need Pillow. Install it with "
            "`pip install pillow`, or supply an existing ETC1, DXT3, or DXT5 "
            ".ktx/.tex file."
        ) from error
    try:
        source = io.BytesIO(data) if data is not None else path
        with Image.open(source) as opened:
            face = opened.convert("RGB")
            if face.size != (FACE_SIZE, FACE_SIZE):
                face = face.resize((FACE_SIZE, FACE_SIZE), Image.LANCZOS)
            return _ktx_dxt3(face)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SkyboxOverlayError(f"{path.name} could not be converted: {error}") from error


def _payload(path: Path) -> bytes:
    suffix = path.suffix.lower()
    try:
        data = path.read_bytes()
    except OSError as error:
        raise SkyboxOverlayError(f"{path.name} could not be read: {error}") from error

    if suffix in {".ktx", ".tex"}:
        info = _ktx_info(data)
        if info is not None:
            internal, width, height, mips = info
            if internal not in SUPPORTED_KTX_FORMATS:
                raise SkyboxOverlayError(
                    f"{path.name} uses an unsupported KTX texture format "
                    f"(0x{internal:X}). Use PNG, JPEG, WebP, DDS, or an "
                    "ETC1/DXT3/DXT5 KTX."
                )
            if mips <= 0:
                raise SkyboxOverlayError(f"{path.name} has no mip levels.")
            return data
        if not data.startswith(DDS_MAGIC):
            raise SkyboxOverlayError(
                f"{path.name} is neither a KTX nor a DDS texture."
            )
        return _image_ktx(path, data)

    return _image_ktx(path, data if suffix == ".dds" else None)


def _overlay_root(data_dir: Path) -> Path:
    return data_dir / "asset_overlay"


def _relative(name: str) -> str:
    return name[len("assets/"):] if name.startswith("assets/") else name


def apply_skybox(folder: Path, *, data_dir: Path | None = None) -> Path:
    """Install six cubemap faces into Sober's asset overlay.

    Each face may be a PNG/JPEG/WebP image or a DDS texture, which is resized
    to 512x512 and encoded as an opaque DXT3 KTX texture. Existing ETC1, DXT3,
    or DXT5 KTX textures are copied unchanged. Sober's APK is never modified.
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise SkyboxOverlayError("That skybox folder no longer exists.")
    data_dir = Path(data_dir) if data_dir is not None else sober_data_dir()
    try:
        apk = _base_apk(data_dir)
    except FontOverlayError as error:
        raise SkyboxOverlayError(str(error)) from error
    targets = _sky_targets(apk)
    if len(targets) != len(FACES):
        raise SkyboxOverlayError(
            "This Roblox version does not expose a standard skybox. Launch Sober "
            "once to update it, then try again."
        )

    sources = _face_sources(folder)
    payloads = {face: _payload(sources[face]) for face in FACES}
    overlay = _overlay_root(data_dir)
    written: list[str] = []
    try:
        for face in FACES:
            target = overlay / _relative(targets[face])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payloads[face])
            written.append(_relative(targets[face]))
        marker = overlay / MARKER
        marker.write_text(
            json.dumps({"name": folder.name or str(folder), "files": written}, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as error:
        raise SkyboxOverlayError(f"Could not write to Sober's overlay: {error}") from error
    return overlay


def clear_skybox(*, data_dir: Path | None = None) -> int:
    """Remove the installed skybox faces and restore Roblox's default sky."""
    data_dir = Path(data_dir) if data_dir is not None else sober_data_dir()
    overlay = _overlay_root(data_dir)
    marker = overlay / MARKER
    files: list[str] = []
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("files"), list):
            files = [str(name) for name in data["files"] if isinstance(name, str)]
    except (OSError, ValueError):
        files = []
    if not files:
        files = [f"android/textures/sky/sky512_{face}.tex" for face in FACES]
    removed = 0
    for name in files:
        target = overlay / name
        try:
            if target.is_file():
                target.unlink()
                removed += 1
        except OSError as error:
            raise SkyboxOverlayError(f"Could not remove {target.name}: {error}") from error
    try:
        if marker.is_file():
            marker.unlink()
    except OSError as error:
        raise SkyboxOverlayError(f"Could not update Sober's overlay: {error}") from error
    return removed


def current_skybox(*, data_dir: Path | None = None) -> str | None:
    data_dir = Path(data_dir) if data_dir is not None else sober_data_dir()
    marker = _overlay_root(data_dir) / MARKER
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    name = data.get("name") if isinstance(data, dict) else None
    return str(name).strip() or None if name else None
