from __future__ import annotations

from pathlib import Path
import os
import sys
import tempfile
import traceback

from PySide6.QtCore import QElapsedTimer, QEventLoop, QObject, QTimer
from loading import LoadingScreen


class StartupCoordinator(QObject):
    def __init__(self, app, args):
        super().__init__(app)
        self.app = app
        self.args = args
        self.window = None
        self.temporary = None
        self.ready = False
        self.exit_code = 0
        self.screen = LoadingScreen(motion=False)
        self.screen.finished.connect(self._screen_closed)
        self.started = QElapsedTimer()
        self.app.aboutToQuit.connect(self.cleanup)

    def start(self):
        self.started.start()
        self.screen.show()
        self.screen.set_stage(3, "Starting the desktop interface…")
        QTimer.singleShot(0, self._load_preferences)

    def _paint(self, value, message):
        self.screen.set_stage(value, message)
        self.app.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def _load_preferences(self):
        try:
            self._paint(10, "Reading your saved preferences…")
            from app_config import AppSettings

            self.AppSettings = AppSettings
            self.settings = (
                AppSettings.load()
                if not self.args.demo
                else AppSettings(discord_enabled=False)
            )
            motion = self.settings.ui.get(
                "animations", True
            ) and not self.settings.ui.get("reduce_motion", False)
            if os.environ.get("AQUASTRAP_REDUCED_MOTION", "").lower() in {
                "1",
                "true",
                "yes",
            }:
                motion = False
            self.screen.set_motion(bool(motion))
            QTimer.singleShot(0, self._load_services)
        except Exception as error:
            self._failed(error)

    def _load_services(self):
        try:
            self._paint(22, "Initializing client configuration services…")
            from config_store import ConfigStore
            from presets import preset_values

            if self.args.demo:
                self.temporary = tempfile.TemporaryDirectory(prefix="aquastrap-r-demo-")
                base = Path(self.temporary.name)

                class DemoStore(ConfigStore):
                    def switch_client(self, client):
                        if client not in {"Sober", "Mocktail"}:
                            raise ValueError("Unsupported client")
                        self.client = client
                        self.path = base / (client.lower() + ".json")

                self.store = DemoStore(base / "sober.json")
                model = self.store.load()
                model.fflags = preset_values("Balanced")
                model.settings.update(
                    {
                        "enable_gamemode": True,
                        "discord_rpc_enabled": True,
                        "server_location_indicator_enabled": True,
                    }
                )
                self.store.save(model)
                self.settings = self.AppSettings(
                    discord_enabled=False, path=base / "appearance.json"
                )
            else:
                self.store = ConfigStore()
            self._paint(32, "Loading artwork and interface modules…")
            from ui import SoberManagerApp

            self.Window = SoberManagerApp
            QTimer.singleShot(0, self._build_window)
        except Exception as error:
            self._failed(error)

    def _build_window(self):
        try:
            self.window = self.Window(
                self.store,
                self.settings,
                demo=self.args.demo,
                startup_callback=self._paint,
            )
            if os.environ.get("AQUASTRAP_REDUCED_MOTION", "").lower() in {
                "1",
                "true",
                "yes",
            }:
                self.window.prefs.reduce_motion = True
                self.window._apply_visual()
            self._paint(98, "Opening your workspace…")
            self.window.show_page(self.args.page, False)
            self.screen.set_stage(
                100, "Ready.", "Your workspace has finished initializing."
            )
            QTimer.singleShot(max(0, 450 - self.started.elapsed()), self._show_window)
        except Exception as error:
            self._failed(error)

    def _show_window(self):
        if self.window is None:
            return
        self.ready = True
        self.window.show()
        self.screen.accept()
        if self.app.platformName() != "offscreen":
            self.window.raise_()
            self.window.activateWindow()

    def _failed(self, error):
        self.exit_code = 1
        traceback.print_exc(file=sys.stderr)
        self.screen.show_failure("AquaStrap could not start", str(error))

    def _screen_closed(self, result):
        if not self.ready:
            self.app.quit()

    def cleanup(self):
        if self.temporary is not None:
            self.temporary.cleanup()
            self.temporary = None
