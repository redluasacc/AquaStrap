from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from jsonc import loads as jsonc_loads
from mod_manager import ModError, ModStore, normalize_relative_path


def make_mod_zip(path: Path, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)


class NormalizationTests(unittest.TestCase):
    def test_windows_platform_content_is_remapped(self) -> None:
        self.assertEqual(
            normalize_relative_path("PlatformContent/pc/content/textures/Goo.png"),
            Path("content/textures/Goo.png"),
        )
        self.assertEqual(
            normalize_relative_path("PlatformContent/pc/bin/render.bin"),
            Path("android/bin/render.bin"),
        )

    def test_standard_content_paths_are_preserved(self) -> None:
        for relative in (
            "content/textures/Goo.png",
            "content/sounds/step.ogg",
            "content/fonts/Font.ttf",
            "assets/content/sounds/step.ogg",
        ):
            normalized = normalize_relative_path(relative)
            self.assertIsNotNone(normalized)
            self.assertFalse(normalized.is_absolute())
            self.assertEqual(normalized.parts[0], "content")

    def test_other_platforms_are_not_staged(self) -> None:
        self.assertIsNone(normalize_relative_path("PlatformContent/ios/content/textures/a.png"))
        self.assertIsNone(normalize_relative_path("__MACOSX/._junk"))

    def test_executable_paths_are_rejected(self) -> None:
        with self.assertRaises(ModError):
            normalize_relative_path("content/tools/helper.exe")


class InstallAndStageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = ModStore(
            mods_dir=self.root / "mods",
            overlay_dir=self.root / "overlay",
            config_path=self.root / "Config.json",
            state_path=self.root / "staging.json",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _install(self, mod_id: str, files: dict[str, bytes], *, name: str | None = None):
        archive = self.root / f"{mod_id}.zip"
        make_mod_zip(archive, files)
        return self.store.install_archive(
            archive, mod_id=mod_id, name=name or f"Mod {mod_id}", author="Tester",
        )

    def test_install_normalizes_and_records_metadata(self) -> None:
        record = self._install("101", {
            "Wrapper/PlatformContent/pc/content/textures/Test.png": b"png",
            "Wrapper/content/sounds/step.ogg": b"ogg",
            "Wrapper/content/fonts/Font.ttf": b"ttf",
            "Wrapper/fastflags.json": json.dumps({"DFIntTextureQualityOverride": 2}).encode(),
        })
        root = self.root / "mods" / "101"
        self.assertTrue((root / "content/textures/Test.png").is_file())
        self.assertTrue((root / "content/sounds/step.ogg").is_file())
        self.assertTrue((root / "content/fonts/Font.ttf").is_file())
        self.assertFalse((root / "PlatformContent").exists())
        self.assertEqual(record.fflags, {"DFIntTextureQualityOverride": 2})
        metadata = json.loads((root / "metadata.json").read_text())
        self.assertEqual(metadata["name"], "Mod 101")
        self.assertEqual(metadata["enabled"], True)
        self.assertEqual(metadata["priority"], 10)

    def test_executable_archive_is_rejected_before_install(self) -> None:
        archive = self.root / "bad.zip"
        make_mod_zip(archive, {
            "content/textures/ok.png": b"ok",
            "content/tools/run.sh": b"#!/bin/sh\n",
        })
        with self.assertRaises(Exception):
            self.store.install_archive(archive, mod_id="bad", name="Bad")
        self.assertFalse((self.root / "mods" / "bad").exists())

    def test_fastflags_merge_preserves_user_config(self) -> None:
        self.store.config_path.write_text(json.dumps({
            "use_opengl": True,
            "fflags": {"UserFlag": "keep", "Shared": "user"},
        }))
        first = self._install("201", {
            "content/textures/a.png": b"a",
            "fastflags.json": json.dumps({"ModFlag": 1, "Shared": "first"}).encode(),
        })
        second = self._install("202", {
            "content/textures/b.png": b"b",
            "fastflags.json": json.dumps({"Shared": "second"}).encode(),
        })
        second.priority = 20
        self.store._save(second)
        self.store.stage()
        data = json.loads(self.store.config_path.read_text())
        self.assertTrue(data["use_opengl"])
        self.assertEqual(data["fflags"]["UserFlag"], "keep")
        self.assertEqual(data["fflags"]["ModFlag"], 1)
        self.assertEqual(data["fflags"]["Shared"], "second")

    def test_commented_sober_config_is_staged_without_losing_settings(self) -> None:
        header = "// Sober header\n// keep this\n"
        self.store.config_path.write_text(
            header + json.dumps({
                "use_opengl": True,
                "fflags": {"UserFlag": "keep"},
            }, indent=4) + "\n"
        )
        self._install("251", {
            "content/textures/a.png": b"a",
            "fastflags.json": json.dumps({"ModFlag": 1}).encode(),
        })
        self.store.stage()
        text = self.store.config_path.read_text()
        self.assertTrue(text.startswith(header))
        data = jsonc_loads(text)
        self.assertTrue(data["use_opengl"])
        self.assertEqual(data["fflags"]["UserFlag"], "keep")
        self.assertEqual(data["fflags"]["ModFlag"], 1)

    def test_disabled_mod_files_and_flags_are_removed_on_next_stage(self) -> None:
        record = self._install("301", {
            "content/textures/a.png": b"a",
            "fastflags.json": json.dumps({"ModFlag": True}).encode(),
        })
        self.store.config_path.write_text(json.dumps({"fflags": {"UserFlag": 1}}))
        self.store.stage()
        self.assertTrue((self.root / "overlay/content/textures/a.png").is_file())
        self.store.set_enabled("301", False)
        self.store.stage()
        self.assertFalse((self.root / "overlay/content/textures/a.png").exists())
        flags = json.loads(self.store.config_path.read_text())["fflags"]
        self.assertNotIn("ModFlag", flags)
        self.assertEqual(flags["UserFlag"], 1)
        self.assertFalse(self.store.get("301").enabled)

    def test_unmanaged_overlay_files_survive_staging(self) -> None:
        self._install("401", {"content/textures/a.png": b"a"})
        managed = self.root / "overlay/content/fonts/Custom.ttf"
        managed.parent.mkdir(parents=True)
        managed.write_bytes(b"font")
        self.store.stage()
        self.assertTrue(managed.is_file())
        self.store.stage()
        self.assertTrue(managed.is_file())


if __name__ == "__main__":
    unittest.main()
