from __future__ import annotations

import ast
import io
import os
from pathlib import Path
import sys
import tempfile
import time
import tokenize
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app_config import AppSettings
from config_store import ConfigStore
from launch import launch_target
from health import ClientStatus, HealthStatus
from startup import StartupCoordinator
from theme import APP_ICON, BRAND_LOGO, DEFAULT_WALLPAPER
from ui import SoberManagerApp

APP = QApplication.instance() or QApplication([])
APP.setStyle("Fusion")


class LaunchServiceTests(unittest.TestCase):
    def test_missing_client(self):
        with (
            patch("launch.shutil.which", return_value=None),
            patch("launch.subprocess.Popen") as popen,
        ):
            okay, message = launch_target("roblox", startup_timeout=0)
        self.assertFalse(okay)
        self.assertIn("not installed", message)
        popen.assert_not_called()

    def test_alive_client_handoff(self):
        process = Mock()
        process.poll.return_value = None
        stages = []
        with (
            patch("launch.shutil.which", return_value="/usr/bin/sober"),
            patch("launch.subprocess.Popen", return_value=process) as popen,
        ):
            okay, message = launch_target(
                "roblox",
                on_progress=lambda value, status: stages.append(value),
                startup_timeout=0,
            )
        self.assertTrue(okay)
        self.assertIn("handled by the client", message)
        self.assertEqual(stages[-1], 100)
        self.assertEqual(popen.call_args.args[0], ("sober",))
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_early_exit_is_not_success(self):
        process = Mock()
        process.poll.return_value = 1
        with (
            patch("launch.shutil.which", return_value="/usr/bin/sober"),
            patch("launch.subprocess.Popen", return_value=process),
        ):
            okay, message = launch_target("roblox", startup_timeout=0)
        self.assertFalse(okay)
        self.assertIn("code 1", message)

    def test_flatpak_handoff_is_not_game_ready(self):
        process = Mock()
        process.poll.return_value = 0
        with (
            patch(
                "launch.shutil.which",
                side_effect=lambda name: (
                    "/usr/bin/flatpak" if name == "flatpak" else None
                ),
            ),
            patch(
                "launch.client_status",
                return_value=ClientStatus("roblox", True, "flatpak"),
            ),
            patch("launch.subprocess.Popen", return_value=process) as popen,
        ):
            okay, message = launch_target("roblox", startup_timeout=0)
        self.assertTrue(okay)
        self.assertIn("cannot confirm", message)
        self.assertEqual(
            popen.call_args.args[0], ("flatpak", "run", "org.vinegarhq.Sober")
        )

    def test_cancel_before_process_start(self):
        with patch("launch.subprocess.Popen") as popen:
            okay, message = launch_target("roblox", should_stop=lambda: True)
        self.assertFalse(okay)
        popen.assert_not_called()


class LoadingUiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.window = SoberManagerApp(
            ConfigStore(self.base / "config.json"),
            AppSettings(discord_enabled=False, path=self.base / "settings.json"),
            demo=False,
        )
        self.health_patch = patch(
            "health.inspect_system",
            return_value=HealthStatus(
                True,
                ClientStatus("roblox", True, "native"),
                ClientStatus("studio", True, "native"),
                "x86_64",
            ),
        )
        self.health_patch.start()
        self.window.show()
        for _ in range(100):
            QTest.qWait(10)
            if self.window.health_status is not None:
                break
        self.assertIsNotNone(self.window.health_status)

    def tearDown(self):
        self.window.config_dirty = False
        self.window.visual_dirty = False
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        self.health_patch.stop()
        self.temp.cleanup()

    def _wait_worker(self):
        for _ in range(100):
            QTest.qWait(10)
            if (
                self.window.launch_worker is None
                and not self.window._launch_start_timer.isActive()
            ):
                return
        self.fail("Launch worker did not finish")

    def test_success_dialog_and_background_worker(self):
        with patch(
            "ui.launch_target", return_value=(True, "Client process started.")
        ) as runner:
            self.window.launch("roblox", check_dirty=False)
            self.assertTrue(self.window.launch_dialog.isVisible())
            self._wait_worker()
        runner.assert_called_once()
        self.assertTrue(self.window.launch_dialog._terminal)
        self.assertEqual(self.window.launch_dialog.bar.value(), 100)
        self.assertIn("handoff complete", self.window.launch_dialog.status.text())

    def test_launch_failure_remains_visible(self):
        with patch("ui.launch_target", return_value=(False, "Client is missing.")):
            self.window.launch("roblox", check_dirty=False)
            self._wait_worker()
        self.assertTrue(self.window.launch_dialog.isVisible())
        self.assertEqual(
            self.window.launch_dialog.heading.text(), "Client startup failed"
        )
        self.assertFalse(self.window.launch_dialog.auto_close.isActive())

    def test_save_failure_prevents_launch(self):
        with (
            patch.object(self.window, "save_config", return_value=False),
            patch("ui.launch_target") as runner,
        ):
            self.window.save_and_launch()
            self._wait_worker()
        runner.assert_not_called()
        self.assertEqual(
            self.window.launch_dialog.heading.text(), "Client was not started"
        )

    def test_closing_stops_monitor_not_client(self):
        def monitor(kind, on_progress, should_stop):
            while not should_stop():
                time.sleep(0.01)
            return True, "Monitoring stopped."

        with patch("ui.launch_target", side_effect=monitor):
            self.window.launch("roblox", check_dirty=False)
            QTest.qWait(30)
            self.assertIsNotNone(self.window.launch_worker)
            self.window.close()
            APP.processEvents()
        self.assertFalse(self.window.isVisible())

    def test_original_images_are_used(self):
        self.assertEqual(APP_ICON.name, "Version-R-Icon.png")
        self.assertEqual(BRAND_LOGO.name, "Version-R-Logo.png")
        self.assertEqual(DEFAULT_WALLPAPER.name, "version-r-wallpaper.jpg")
        self.assertFalse(self.window.brand_mark.pixmap().isNull())
        self.assertTrue((ROOT / "images/version-r-wallpaper.jpg").exists())

    def test_home_logo_is_independent_of_wallpaper(self):
        from PySide6.QtGui import QImage

        expected = QImage(str(BRAND_LOGO)).convertToFormat(
            QImage.Format.Format_ARGB32_Premultiplied
        )
        self.assertEqual(self.window.hero._image.toImage(), expected)
        self.window.set_wallpaper(DEFAULT_WALLPAPER)
        self.assertEqual(self.window.hero._image.toImage(), expected)
        self.window.set_visual("wallpaper_enabled", False)
        self.window._apply_visual()
        self.assertEqual(self.window.hero._image.toImage(), expected)
        self.assertFalse(self.window.hero._image.isNull())


class StartupTests(unittest.TestCase):
    def test_real_startup_stages_and_demo_isolation(self):
        coordinator = StartupCoordinator(
            APP, SimpleNamespace(demo=True, page="appearance")
        )
        stages = []
        original = coordinator.screen.set_stage

        def record(value, message, detail=None):
            stages.append((value, message))
            return original(value, message, detail)

        coordinator.screen.set_stage = record
        coordinator.start()
        for _ in range(200):
            QTest.qWait(10)
            if coordinator.ready:
                break
        self.assertTrue(coordinator.ready)
        self.assertTrue(coordinator.window.isVisible())
        self.assertEqual(coordinator.window._current_page, "appearance")
        self.assertEqual(stages[-1][0], 100)
        self.assertTrue(any("configuration" in message for _, message in stages))
        self.assertTrue(any("integrations" in message for _, message in stages))
        coordinator.window.switch_client("Mocktail")
        self.assertEqual(
            coordinator.window.store.path.parent, Path(coordinator.temporary.name)
        )
        coordinator.window.config_dirty = False
        coordinator.window.visual_dirty = False
        coordinator.window.close()
        coordinator.window.deleteLater()
        coordinator.screen.deleteLater()
        coordinator.cleanup()
        coordinator.deleteLater()
        APP.processEvents()


class SourceTests(unittest.TestCase):
    def test_python_sources_have_no_comments_or_docstrings(self):
        files = list(ROOT.glob("*.py")) + list((ROOT / "tests").glob("*.py"))
        for path in files:
            raw = path.read_text(encoding="utf-8")
            comments = [
                token
                for token in tokenize.generate_tokens(io.StringIO(raw).readline)
                if token.type == tokenize.COMMENT
            ]
            self.assertEqual(comments, [], path.name)
            tree = ast.parse(raw)
            for node in ast.walk(tree):
                if isinstance(
                    node,
                    (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
                ):
                    self.assertIsNone(
                        ast.get_docstring(node),
                        f"{path.name}: {getattr(node, 'name', 'module')}",
                    )


if __name__ == "__main__":
    unittest.main()
