from __future__ import annotations

import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional dependency
    Image = None

from sober_skybox import (
    DXT3_RGBA,
    FACES,
    KTX_MAGIC,
    MARKER,
    SkyboxOverlayError,
    _face_sources,
    _ktx_dxt3,
    _ktx_info,
    apply_skybox,
    clear_skybox,
    current_skybox,
)

FACE_NAMES = ("back", "down", "front", "left", "right", "up")


def _fake_apk(data_dir: Path) -> None:
    apk = data_dir / "packages/x86_64/com.roblox.client/base.apk"
    apk.parent.mkdir(parents=True)
    with zipfile.ZipFile(apk, "w") as archive:
        for face in FACES:
            archive.writestr(f"assets/android/textures/sky/sky512_{face}.tex", b"")


def _dds_dxt3(width: int, height: int, payload: bytes) -> bytes:
    header = bytearray(128)
    header[0:4] = b"DDS "
    struct.pack_into("<I", header, 4, 124)
    struct.pack_into("<I", header, 8, 0x00081007)
    struct.pack_into("<I", header, 12, height)
    struct.pack_into("<I", header, 16, width)
    struct.pack_into("<I", header, 20, len(payload))
    struct.pack_into("<I", header, 76, 32)
    struct.pack_into("<I", header, 80, 4)
    header[84:88] = b"DXT3"
    struct.pack_into("<I", header, 108, 0x1000)
    return bytes(header) + payload


def _first_level(data: bytes) -> bytes:
    size = struct.unpack_from("<I", data, 64)[0]
    return data[68:68 + size]


@unittest.skipUnless(Image is not None, "Pillow is needed to create test faces")
class SkyboxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data_dir = self.root / "sober"
        self.faces = self.root / "My Sky"
        self.faces.mkdir()
        _fake_apk(self.data_dir)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_png_faces(self) -> None:
        for index, name in enumerate(FACE_NAMES):
            Image.new("RGB", (8, 8), (20 + index * 20, 50, 120)).save(
                self.faces / f"{name}.png"
            )

    def _write_ktx_tex_faces(self) -> dict[str, bytes]:
        expected: dict[str, bytes] = {}
        for index, face in enumerate(FACES):
            data = _ktx_dxt3(Image.new("RGB", (8, 8), (30, 40 + index * 10, 100)))
            name = f"sky512_{face}.tex"
            (self.faces / name).write_bytes(data)
            expected[face] = data
        return expected

    def _assert_level_sizes(self, data: bytes, width: int, height: int, mips: int) -> None:
        offset = 64
        for _ in range(mips):
            size = struct.unpack_from("<I", data, offset)[0]
            expected = ((width + 3) // 4) * ((height + 3) // 4) * 16
            self.assertEqual(size, expected)
            offset += 4 + size
            width = max(1, width // 2)
            height = max(1, height // 2)
        self.assertEqual(offset, len(data))

    def test_png_faces_become_dxt3_ktx_and_can_be_cleared(self) -> None:
        self._write_png_faces()
        with patch("sober_skybox.FACE_SIZE", 16):
            apply_skybox(self.faces, data_dir=self.data_dir)
        overlay = self.data_dir / "asset_overlay"
        self.assertTrue((overlay / MARKER).is_file())
        self.assertEqual(current_skybox(data_dir=self.data_dir), "My Sky")
        for face in FACES:
            target = overlay / f"android/textures/sky/sky512_{face}.tex"
            data = target.read_bytes()
            self.assertTrue(data.startswith(KTX_MAGIC))
            self.assertEqual(_ktx_info(data), (DXT3_RGBA, 16, 16, 5))
            self._assert_level_sizes(data, 16, 16, 5)

        removed = clear_skybox(data_dir=self.data_dir)
        self.assertEqual(removed, 6)
        self.assertFalse((overlay / MARKER).exists())
        self.assertIsNone(current_skybox(data_dir=self.data_dir))
        self.assertFalse(list((overlay / "android/textures/sky").glob("*.tex")))

    def test_existing_ktx_tex_faces_are_copied_unchanged(self) -> None:
        expected = self._write_ktx_tex_faces()
        apply_skybox(self.faces, data_dir=self.data_dir)
        overlay = self.data_dir / "asset_overlay/android/textures/sky"
        for face in FACES:
            target = overlay / f"sky512_{face}.tex"
            self.assertEqual(target.read_bytes(), expected[face])

    def test_dds_tex_faces_are_converted(self) -> None:
        for face in FACES:
            data = _ktx_dxt3(Image.new("RGB", (8, 8), (80, 120, 160)))
            width, height = struct.unpack_from("<II", data, 36)
            payload = _first_level(data)
            (self.faces / f"sky512_{face}.tex").write_bytes(
                _dds_dxt3(width, height, payload)
            )
        with patch("sober_skybox.FACE_SIZE", 16):
            apply_skybox(self.faces, data_dir=self.data_dir)
        target = self.data_dir / "asset_overlay/android/textures/sky/sky512_bk.tex"
        self.assertTrue(target.read_bytes().startswith(KTX_MAGIC))
        self.assertEqual(_ktx_info(target.read_bytes())[0], DXT3_RGBA)

    def test_missing_face_is_rejected_before_writing(self) -> None:
        for index, name in enumerate(FACE_NAMES[:-1]):
            Image.new("RGB", (8, 8), (20 + index * 20, 50, 120)).save(
                self.faces / f"{name}.png"
            )
        with patch("sober_skybox.FACE_SIZE", 16):
            with self.assertRaises(SkyboxOverlayError):
                apply_skybox(self.faces, data_dir=self.data_dir)
        self.assertFalse((self.data_dir / "asset_overlay" / MARKER).exists())

    def test_face_names_accept_common_prefixes_and_tex(self) -> None:
        for name in FACE_NAMES:
            (self.faces / f"skybox_{name}.tex").write_bytes(b"")
        found = _face_sources(self.faces)
        self.assertEqual(set(found), set(FACES))


if __name__ == "__main__":
    unittest.main()
