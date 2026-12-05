from __future__ import annotations

import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app_config import AppSettings
from config_store import ConfigStore
from discord_rpc import _read_frame
from game_links import allowed_url, game_uri, place_id
from games import Game, GamesPage, RobloxCatalog
from health import (
    ClientStatus,
    HealthStatus,
    InstallWorker,
    client_status,
    installation_commands,
)
from launch import launch_target
from theme import Theme
from visual_settings import VisualPreferences
from ui import SoberManagerApp

APP = QApplication.instance() or QApplication([])


class LinkTests(unittest.TestCase):
    def test_public_links_and_ids(self):
        for value in [189707, "189707", "https://www.roblox.com/games/189707/Survival"]:
            self.assertEqual(place_id(value), 189707)
        self.assertEqual(game_uri(189707), "roblox://experiences/start?placeId=189707")

    def test_untrusted_links_rejected(self):
        for value in [
            True,
            0,
            -1,
            "９９",
            "1; echo bad",
            "https://evil.test/games/1",
            "http://roblox.com/games/1",
            "https://roblox.com@evil.test/games/1",
            "https://www.roblox.com/games/1?privateServerLinkCode=secret",
            "https://roblox.com/games/1?authenticationTicket=secret",
            "https://roblox.com/share?code=example",
            "https://roblox.com:bad/games/1",
            "9" * 100,
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                place_id(value)

    def test_network_allowlist(self):
        self.assertTrue(
            allowed_url("https://apis.roblox.com/universes/v1/places/1/universe")
        )
        self.assertTrue(allowed_url("https://tr.rbxcdn.com/test.png", True))
        for url in [
            "http://apis.roblox.com/",
            "https://apis.roblox.com.evil.test/",
            "https://user:pass@apis.roblox.com/",
            "https://apis.roblox.com:443/",
            "file:///etc/passwd",
            "https://127.0.0.1/",
            "https://apis.roblox.com:bad/",
        ]:
            self.assertFalse(allowed_url(url))
        self.assertFalse(allowed_url("https://evilrbxcdn.com/test.png", True))


class DetectionTests(unittest.TestCase):
    def test_flatpak_binary_alone_is_not_client(self):
        with (
            patch(
                "health.shutil.which",
                side_effect=lambda name: (
                    "/usr/bin/flatpak" if name == "flatpak" else None
                ),
            ),
            patch("health.subprocess.run", return_value=SimpleNamespace(returncode=1)),
        ):
            self.assertFalse(client_status("roblox").installed)

    def test_flatpak_info_checks_correct_id(self):
        with (
            patch(
                "health.shutil.which",
                side_effect=lambda name: (
                    "/usr/bin/flatpak" if name == "flatpak" else None
                ),
            ),
            patch(
                "health.subprocess.run", return_value=SimpleNamespace(returncode=0)
            ) as runner,
        ):
            self.assertEqual(client_status("studio").route, "flatpak")
            self.assertIn("org.vinegarhq.Vinegar", runner.call_args.args[0])

    def test_native_client_does_not_require_flatpak(self):
        with (
            patch("health.shutil.which", return_value="/usr/bin/sober"),
            patch("health.subprocess.run") as runner,
        ):
            self.assertEqual(client_status("roblox").route, "native")
            runner.assert_not_called()

    def test_timeout_is_not_installed(self):
        with (
            patch(
                "health.shutil.which",
                side_effect=lambda name: (
                    "/usr/bin/flatpak" if name == "flatpak" else None
                ),
            ),
            patch(
                "health.subprocess.run",
                side_effect=subprocess.TimeoutExpired("flatpak", 5),
            ),
        ):
            self.assertFalse(client_status("roblox").installed)

    def test_unknown_client_rejected(self):
        with self.assertRaises(ValueError):
            client_status("bad")
        with self.assertRaises(ValueError):
            installation_commands("bad", "/usr/bin/flatpak")

    def test_installer_user_scope_and_fixed_ids(self):
        commands = installation_commands("roblox", "/usr/bin/flatpak")
        self.assertEqual(len(commands), 2)
        self.assertTrue(all("--user" in command for command in commands))
        self.assertEqual(commands[1][-1], "org.vinegarhq.Sober")
        self.assertNotIn("sudo", str(commands))
        self.assertNotIn("uninstall", str(commands))

    def test_installer_rejects_untrusted_remote(self):
        worker = InstallWorker("roblox")
        results = []
        worker.resultReady.connect(
            lambda okay, message: results.append((okay, message))
        )
        with (
            patch("health.shutil.which", return_value="/usr/bin/flatpak"),
            patch("health.platform.system", return_value="Linux"),
            patch("health.platform.machine", return_value="x86_64"),
            patch(
                "health.subprocess.run",
                return_value=SimpleNamespace(
                    returncode=0, stdout="flathub\thttps://evil.test/repo\n"
                ),
            ),
            patch("health.subprocess.Popen") as popen,
        ):
            worker.run()
        self.assertFalse(results[0][0])
        self.assertIn("unexpected URL", results[0][1])
        popen.assert_not_called()

    def test_installer_verifies_installation_after_success(self):
        worker = InstallWorker("studio")
        results = []
        worker.resultReady.connect(
            lambda okay, message: results.append((okay, message))
        )
        process = Mock(returncode=0)
        process.communicate.return_value = ("done", None)
        with (
            patch("health.shutil.which", return_value="/usr/bin/flatpak"),
            patch("health.platform.system", return_value="Linux"),
            patch("health.platform.machine", return_value="x86_64"),
            patch(
                "health.subprocess.run",
                return_value=SimpleNamespace(
                    returncode=0, stdout="flathub\thttps://dl.flathub.org/repo/\n"
                ),
            ),
            patch("health.subprocess.Popen", return_value=process) as popen,
            patch(
                "health.client_status",
                return_value=ClientStatus("studio", True, "flatpak"),
            ),
        ):
            worker.run()
        self.assertTrue(results[0][0])
        self.assertEqual(popen.call_count, 2)
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_installer_requires_supported_platform(self):
        worker = InstallWorker("roblox")
        results = []
        worker.resultReady.connect(
            lambda okay, message: results.append((okay, message))
        )
        with (
            patch("health.shutil.which", return_value="/usr/bin/flatpak"),
            patch("health.platform.system", return_value="Linux"),
            patch("health.platform.machine", return_value="aarch64"),
            patch("health.subprocess.Popen") as popen,
        ):
            worker.run()
        self.assertFalse(results[0][0])
        popen.assert_not_called()

    def test_game_launch_uses_argv_not_shell(self):
        process = Mock()
        process.poll.return_value = None
        with (
            patch(
                "launch.client_status",
                return_value=ClientStatus("roblox", True, "flatpak"),
            ),
            patch(
                "launch.shutil.which",
                side_effect=lambda name: (
                    "/usr/bin/flatpak" if name == "flatpak" else None
                ),
            ),
            patch("launch.subprocess.Popen", return_value=process) as popen,
        ):
            okay, message = launch_target("roblox", place_id=189707, startup_timeout=0)
        self.assertTrue(okay)
        argv = popen.call_args.args[0]
        self.assertEqual(
            argv,
            (
                "flatpak",
                "run",
                "--file-forwarding",
                "org.vinegarhq.Sober",
                "--",
                "@@u",
                "roblox://experiences/start?placeId=189707",
                "@@",
            ),
        )
        self.assertNotIn("shell", popen.call_args.kwargs)


class ProtocolTests(unittest.TestCase):
    def test_oversized_discord_frame_rejected(self):
        sock = Mock()
        sock.recv.return_value = struct.pack("<II", 1, 1_048_577)
        with self.assertRaises(ValueError):
            _read_frame(sock)
        sock.recv.assert_called_once_with(8)

    def test_non_object_discord_payload_rejected(self):
        sock = Mock()
        sock.recv.side_effect = [struct.pack("<II", 1, 2), b"[]"]
        with self.assertRaises(ValueError):
            _read_frame(sock)

    def test_install_cancel_stops_process(self):
        worker = InstallWorker("roblox")
        received = []
        worker.resultReady.connect(
            lambda okay, message: received.append((okay, message))
        )
        process = Mock(returncode=0)
        process.communicate.side_effect = [
            subprocess.TimeoutExpired("flatpak", 0.2),
            ("", None),
        ]
        with (
            patch("health.shutil.which", return_value="/usr/bin/flatpak"),
            patch("health.platform.system", return_value="Linux"),
            patch("health.platform.machine", return_value="x86_64"),
            patch(
                "health.subprocess.run",
                return_value=SimpleNamespace(returncode=0, stdout=""),
            ),
            patch("health.subprocess.Popen", return_value=process),
            patch.object(worker, "isInterruptionRequested", side_effect=[False, True]),
        ):
            worker.run()
        process.terminate.assert_called_once()
        self.assertFalse(received[0][0])
        self.assertIn("no client data was deleted", received[0][1])


class GamesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = AppSettings(
            discord_enabled=False, path=Path(self.temp.name) / "settings.json"
        )
        self.page = GamesPage(
            Theme(VisualPreferences()), self.settings, Mock(), Mock(), demo=True
        )

    def tearDown(self):
        self.page.catalog.close()
        self.page.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def test_saved_games_round_trip(self):
        game = Game(189707, "Survival")
        self.page.toggle_saved(game)
        loaded = AppSettings.load(self.settings.path)
        self.assertEqual(loaded.games, [{"place_id": 189707, "name": "Survival"}])
        self.page.toggle_saved(game)
        self.assertEqual(AppSettings.load(self.settings.path).games, [])

    def test_save_failure_rolls_back(self):
        with patch.object(self.settings, "save", side_effect=OSError("no access")):
            self.page.toggle_saved(Game(189707, "Survival"))
        self.assertEqual(self.page.saved, {})
        self.assertEqual(self.settings.games, [])

    def test_library_limit(self):
        self.page.saved = {index: "Game" for index in range(1, 101)}
        self.page.toggle_saved(Game(101, "Too many"))
        self.assertEqual(len(self.page.saved), 100)
        self.page.notify.assert_called_once()

    def test_demo_search_is_offline(self):
        self.page.query.setText("doors")
        with patch.object(self.page.catalog, "search") as search:
            self.page.search()
        self.assertEqual([g.name for g in self.page.current], ["DOORS"])
        search.assert_not_called()

    def test_changing_filter_ignores_pending_search(self):
        self.page.search_active = True
        self.page._filter("Saved")
        self.page._searched([Game(1, "Stale")])
        self.assertEqual(self.page.current, [])

    def test_malformed_settings_library(self):
        self.settings.path.write_text(
            '{"games":[null, {}, {"place_id": "invalid"}, {"place_id": 189707, "name":"OK"}]}'
        )
        loaded = AppSettings.load(self.settings.path)
        page = GamesPage(Theme(VisualPreferences()), loaded, Mock(), Mock(), demo=True)
        self.assertEqual(page.saved, {189707: "OK"})
        page.deleteLater()

    def test_search_parser_and_generation(self):
        catalog = RobloxCatalog()
        received = []
        catalog.searched.connect(received.append)
        callbacks = []
        with (
            patch.object(
                catalog,
                "_request",
                side_effect=lambda url, cb, **kwargs: callbacks.append(cb),
            ),
            patch.object(catalog, "_icon"),
        ):
            catalog.search("first")
            catalog.search("second")
            data = {
                "searchResults": [
                    {
                        "contentGroupType": "Game",
                        "contents": [
                            {
                                "rootPlaceId": 189707,
                                "universeId": 9,
                                "name": "Survival",
                            },
                            {"rootPlaceId": True, "universeId": 10},
                        ],
                    }
                ]
            }
            callbacks[0](data)
            self.assertEqual(received, [])
            callbacks[1](data)
        self.assertEqual([g.place_id for g in received[0]], [189707])
        catalog.deleteLater()

    def test_missing_client_opens_confirmed_install(self):
        window = SoberManagerApp(
            ConfigStore(Path(self.temp.name) / "sober.json"), self.settings, demo=True
        )
        window.demo = False
        window.health_status = HealthStatus(
            True, ClientStatus("roblox", False), ClientStatus("studio", False), "x86_64"
        )
        with (
            patch.object(window, "install_client") as install,
            patch("ui.launch_target") as launch,
        ):
            window.launch("roblox", place_id=189707)
            install.assert_called_once_with(
                "roblox", after_launch=True, place_id=189707
            )
            launch.assert_not_called()
        window.config_dirty = False
        window.visual_dirty = False
        window.close()
        window.deleteLater()
        QTest.qWait(10)


if __name__ == "__main__":
    unittest.main()
