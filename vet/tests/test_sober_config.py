from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from config_store import ConfigStore
from jsonc import header, loads


HEADER = "// !!! STOP !!!\n// Sober documentation header\n"
DOCUMENT = HEADER + """{
    "use_opengl": false,
    "fflags": {
        "Keep": 1, // inline comment
    },
}
"""


class JsoncTests(unittest.TestCase):
    def test_comments_and_trailing_commas_are_accepted(self) -> None:
        self.assertEqual(
            loads(DOCUMENT),
            {"use_opengl": False, "fflags": {"Keep": 1}},
        )

    def test_comment_markers_inside_strings_are_data(self) -> None:
        text = '{"url": "https://example.test/a//b", "note": "/* keep */"}'
        self.assertEqual(
            loads(text),
            {"url": "https://example.test/a//b", "note": "/* keep */"},
        )

    def test_header_is_the_leading_comment_block(self) -> None:
        self.assertEqual(header(DOCUMENT), HEADER)

    def test_config_store_round_trip_keeps_header_and_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "config.json"
            path.write_text(DOCUMENT, encoding="utf-8")
            store = ConfigStore(path, client="Sober")
            config = store.load()
            self.assertFalse(config.settings["use_opengl"])
            self.assertEqual(config.fflags, {"Keep": 1})

            config.fflags["Added"] = 2
            store.save(config)

            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith(HEADER))
            saved = loads(text)
            self.assertFalse(saved["use_opengl"])
            self.assertEqual(saved["fflags"], {"Keep": 1, "Added": 2})


if __name__ == "__main__":
    unittest.main()
