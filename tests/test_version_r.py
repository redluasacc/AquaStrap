from __future__ import annotations
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app_config import AppSettings, DEFAULT_DISCORD_APP_ID
from config_store import ConfigStore
from models import SoberConfig
from theme import DEFAULT_WALLPAPER
from ui import SoberManagerApp
from visual_settings import VisualPreferences


APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")


class PreferencesTests(unittest.TestCase):
    def test_defaults_and_malformed_types(self):
        prefs = VisualPreferences.from_dict(
            {
                "theme": "bad",
                "accent": "red;}",
                "blur": 500,
                "ui_scale": False,
                "parallax": "false",
                "glass_opacity": -20,
            }
        )
        self.assertEqual(prefs.theme, "Version R")
        self.assertEqual(prefs.accent, "#FA455D")
        self.assertEqual(prefs.blur, 48)
        self.assertEqual(prefs.ui_scale, 100)
        self.assertTrue(prefs.parallax)
        self.assertEqual(prefs.glass_opacity, 50)

    def test_legacy_preferences_and_ui_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"discord_enabled": false, "discord_image_key": "custom"}')
            prefs = AppSettings.load(path)
            self.assertEqual(prefs.ui, {})
            prefs.ui = VisualPreferences().to_dict()
            prefs.save()
            loaded = AppSettings.load(path)
            self.assertFalse(loaded.discord_enabled)
            self.assertEqual(loaded.discord_image_key, "custom")
            self.assertEqual(loaded.ui["theme"], "Version R")
            self.assertEqual(loaded.discord_app_id, DEFAULT_DISCORD_APP_ID)

    def test_theme_selection_and_motion(self):
        prefs = VisualPreferences()
        prefs.set_theme("Glacier")
        self.assertEqual(prefs.accent, "#75D6ED")
        prefs.reduce_motion = True
        self.assertFalse(prefs.motion)
        with self.assertRaises(ValueError):
            prefs.set_theme("not a theme")


class BackendTests(unittest.TestCase):
    def test_original_store_backups_and_unknown_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ConfigStore(Path(tmp) / "config.json")
            original = SoberConfig(
                settings={"unknown_setting": {"keep": True}}, fflags={"Manual": None}
            )
            store.save(original)
            original.fflags["Manual"] = False
            store.save(original)
            loaded = store.load()
            self.assertEqual(loaded.settings["unknown_setting"], {"keep": True})
            self.assertIs(loaded.fflags["Manual"], False)
            backups = list(Path(tmp).glob("config.backup-*.json"))
            self.assertEqual(len(backups), 1)
            self.assertIsNone(json.loads(backups[0].read_text())["fflags"]["Manual"])

    def test_mocktail_direct_flag_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ConfigStore(Path(tmp) / "flags.json", client="Mocktail")
            store.save(SoberConfig(settings={"unused": True}, fflags={"Test": 2}))
            self.assertEqual(json.loads(store.path.read_text()), {"Test": 2})


class UiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.store = ConfigStore(self.base / "sober.json")
        self.window = SoberManagerApp(
            self.store,
            AppSettings(discord_enabled=False, path=self.base / "prefs.json"),
            demo=True,
        )
        self.window.show()
        QTest.qWait(30)

    def tearDown(self):
        self.window.config_dirty = False
        self.window.visual_dirty = False
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def test_all_pages_large_and_small(self):
        for size in ((1240, 860), (780, 650)):
            self.window.resize(*size)
            for page in self.window.pages:
                self.window.show_page(page, False)
                APP.processEvents()
                self.assertIs(
                    self.window.stack.currentWidget(), self.window.pages[page]
                )
            self.assertEqual(self.window.width(), size[0])
            self.assertLessEqual(
                self.window.bottom.geometry().bottom(), self.window.height()
            )

    def test_switch_keyboard_and_client_save(self):
        self.window.show_page("settings", False)
        control = self.window.setting_switches["use_opengl"]
        control.setFocus()
        QTest.keyClick(control, Qt.Key.Key_Space)
        self.assertTrue(self.window.config_model.settings["use_opengl"])
        self.assertTrue(self.window.config_dirty)
        self.assertTrue(self.window.save_config(quiet=True))
        self.assertFalse(self.window.config_dirty)
        self.assertTrue(self.store.load().settings["use_opengl"])

    def test_import_json_search_and_null(self):
        self.window.import_flags_text('{"fflags":{"Manual":null,"Other":false}}')
        self.assertIsNone(self.window.config_model.fflags["Manual"])
        self.window.search.setText("other")
        self.assertEqual(self.window.table.rowCount(), 1)
        self.window.table.selectRow(0)
        self.assertEqual(self.window.selected_flag(), "Other")
        for raw in ("[]", '{"fflags": false}', '{"": 2}', "not json"):
            with self.assertRaises(ValueError):
                self.window.import_flags_text(raw)

    def test_client_switch_cancel_and_rollback(self):
        self.window.mark_config_dirty()
        with patch.object(self.window, "ask", return_value=False):
            self.window.switch_client("Mocktail")
        self.assertEqual(self.store.client, "Sober")
        self.window.config_dirty = False
        with patch.object(
            ConfigStore,
            "path_for",
            side_effect=lambda client: self.base / (client + ".json"),
        ):
            self.window.switch_client("Mocktail")
            self.assertEqual(self.store.client, "Mocktail")
            self.assertIn("Mocktail", self.window.about_path.text())
            previous = self.store.path
            with patch.object(
                self.store, "load", side_effect=ValueError("broken JSON")
            ):
                self.window.switch_client("Sober")
            self.assertEqual(self.store.path, previous)
            self.assertEqual(self.window.client_combo.currentText(), "Mocktail")

    def test_theme_live_change_and_persistence(self):
        self.window.choose_theme("Glacier")
        self.assertEqual(self.window.theme.accent, "#75D6ED")
        self.window.set_visual("blur", 38)
        self.window._apply_visual()
        self.assertTrue(self.window.visual_dirty)
        self.assertTrue(self.window.save_look(quiet=True))
        loaded = AppSettings.load(self.base / "prefs.json")
        self.assertEqual(loaded.ui["theme"], "Glacier")
        self.assertEqual(loaded.ui["blur"], 38)
        self.assertFalse(loaded.discord_enabled)

    def test_wallpaper_and_drag_positions(self):
        self.assertTrue(self.window.set_wallpaper(DEFAULT_WALLPAPER))
        self.window._wallpaper_drag(23, 78)
        self.assertEqual(self.window.prefs.wallpaper_x, 23)
        self.assertEqual(self.window.prefs.wallpaper_y, 78)
        self.assertFalse(self.window.set_wallpaper(self.base / "missing.png"))
        fake = self.base / "fake.png"
        fake.write_text("not an image")
        self.assertFalse(self.window.set_wallpaper(fake))
        self.assertFalse(self.window.theme.background_image.isNull())
        self.assertFalse(self.window.theme.blur_image.isNull())

    def test_reduced_motion(self):
        self.window.prefs.reduce_motion = True
        self.window._apply_visual()
        self.window.show_page("integrations")
        control = self.window.setting_switches["discord_rpc_enabled"]
        control.setChecked(True)
        self.assertEqual(control.position, 1)
        self.assertFalse(control.timer.isActive())
        self.assertFalse(self.window.hero.timer.isActive())

    def test_demo_launch_is_never_executed(self):
        with patch("ui.launch_target") as target:
            self.window.launch("roblox")
            self.window.launch("studio")
            self.window.save_and_launch()
            target.assert_not_called()

    def test_actual_pointer_wallpaper_drag(self):
        hero = self.window.hero
        start = QPoint(hero.width() // 2, hero.height() // 2)
        QTest.mousePress(hero, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(hero, start + QPoint(100, 50), delay=20)
        QTest.mouseRelease(hero, Qt.MouseButton.LeftButton, pos=start + QPoint(100, 50))
        self.assertNotEqual(
            (self.window.prefs.wallpaper_x, self.window.prefs.wallpaper_y), (50, 50)
        )
        self.assertTrue(self.window.visual_dirty)

    def test_interrupted_page_animations_settle(self):
        for key in ("settings", "flags", "home", "appearance", "integrations"):
            self.window.show_page(key)
            QTest.qWait(25)
        QTest.qWait(250)
        self.assertEqual(self.window._current_page, "integrations")
        self.assertEqual(self.window._fade_effect.opacity(), 1.0)

    def test_save_failure_keeps_dirty(self):
        self.window.mark_config_dirty()
        with patch.object(self.store, "save", side_effect=OSError("read-only")):
            self.assertFalse(self.window.save_config(quiet=True))
        self.assertTrue(self.window.config_dirty)

    def test_import_export_appearance(self):
        target = self.base / "theme.json"
        with patch(
            "ui.QFileDialog.getSaveFileName", return_value=(str(target), "JSON")
        ):
            self.window.export_theme()
        self.window.choose_theme("Glacier")
        with patch(
            "ui.QFileDialog.getOpenFileName", return_value=(str(target), "JSON")
        ):
            self.window.import_theme()
        self.assertEqual(self.window.prefs.theme, "Version R")
        self.assertTrue(self.window.visual_dirty)


if __name__ == "__main__":
    unittest.main()
