from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from music import MusicPlayer


class MusicImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.library = self.root / "Music"
        self.external = self.root / "Downloads"
        self.external.mkdir()
        self.player = MusicPlayer(folder=self.library)

    def tearDown(self) -> None:
        self.player.stop()
        self.temp.cleanup()

    def _play(self):
        return patch("music._player_command", return_value=["true"])

    def test_import_copies_external_track_into_music(self) -> None:
        source = self.external / "Song.mp3"
        source.write_bytes(b"audio")
        with self._play(), patch("music.subprocess.Popen"):
            self.assertTrue(self.player.import_file(source))
        target = self.library / "Song.mp3"
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), b"audio")
        self.assertEqual(self.player.tracks[self.player.index], target)

    def test_import_does_not_overwrite_an_existing_name(self) -> None:
        self.library.mkdir()
        existing = self.library / "Song.mp3"
        existing.write_bytes(b"old")
        source = self.external / "Song.mp3"
        source.write_bytes(b"new")
        with self._play(), patch("music.subprocess.Popen"):
            self.assertTrue(self.player.import_file(source))
        self.assertEqual(existing.read_bytes(), b"old")
        self.assertTrue((self.library / "Song (2).mp3").is_file())

    def test_track_already_in_music_is_not_copied(self) -> None:
        nested = self.library / "Nested"
        nested.mkdir(parents=True)
        source = nested / "Song.mp3"
        source.write_bytes(b"audio")
        with self._play(), patch("music.subprocess.Popen"):
            self.assertTrue(self.player.import_file(source))
        self.assertFalse((self.library / "Song.mp3").exists())
        self.assertEqual(self.player.tracks[self.player.index], source)


if __name__ == "__main__":
    unittest.main()
