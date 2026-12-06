from __future__ import annotations

import unittest
from unittest import mock

import ui
from ui import SoberManagerApp

POLL_MS = 2000


class FakeOverlay:
    """Stand-in for the F8 Dock window."""

    def __init__(self) -> None:
        self.alive = True

    def winfo_exists(self) -> bool:
        return self.alive


class FakeApp:
    """Stand-in for SoberManagerApp holding only what the watcher touches."""

    _game_is_running = SoberManagerApp._game_is_running
    _overlay_open = SoberManagerApp._overlay_open
    _watch_background = SoberManagerApp._watch_background

    def __init__(self, *, running: bool, mapped: bool = False,
                 overlay: FakeOverlay | None = None) -> None:
        self.running = running
        self.mapped = mapped
        self.overlay = overlay
        self._game_seen = False
        self._background_job = None
        self.destroyed = False
        self.jobs: list[tuple[int, object]] = []

    def winfo_ismapped(self) -> bool:
        return self.mapped

    def withdraw(self) -> None:
        self.mapped = False

    def set_presence_activity(self, *_args, **_kwargs) -> None:
        pass

    def after(self, delay, callback):
        self.jobs.append((delay, callback))
        return f"job-{len(self.jobs)}"

    def destroy(self) -> None:
        self.destroyed = True


class BackgroundWatcherTests(unittest.TestCase):
    def _poll(self, app: FakeApp) -> None:
        with mock.patch.object(ui, "game_running", lambda: app.running):
            SoberManagerApp._watch_background(app)

    def test_hidden_instance_exits_when_the_session_ends(self) -> None:
        app = FakeApp(running=True)
        self._poll(app)
        self.assertTrue(app._game_seen)
        self.assertFalse(app.destroyed)
        self.assertIsNotNone(app._background_job)

        app.running = False
        self._poll(app)
        self.assertTrue(app.destroyed)
        self.assertIsNone(app._background_job)

    def test_hidden_instance_without_a_session_keeps_running(self) -> None:
        app = FakeApp(running=False)
        for _ in range(3):
            self._poll(app)
        self.assertFalse(app.destroyed)
        self.assertIsNotNone(app._background_job)

    def test_open_dock_says_goodbye_before_the_instance_quits(self) -> None:
        overlay = FakeOverlay()
        app = FakeApp(running=False, overlay=overlay)
        app._game_seen = True

        self._poll(app)
        self.assertFalse(app.destroyed)
        self.assertIsNotNone(app._background_job)

        overlay.alive = False
        self._poll(app)
        self.assertTrue(app.destroyed)

    def test_visible_window_never_quits(self) -> None:
        app = FakeApp(running=False, mapped=True)
        app._game_seen = True
        self._poll(app)
        self.assertFalse(app.destroyed)
        self.assertIsNone(app._background_job)

    def test_hiding_starts_the_watcher_once(self) -> None:
        app = FakeApp(running=True)
        with mock.patch.object(ui, "game_running", lambda: app.running), \
                mock.patch.object(ui.shutil, "which", return_value=None):
            SoberManagerApp.hide_to_background(app)
            self.assertTrue(app._game_seen)
            self.assertEqual([delay for delay, _job in app.jobs], [POLL_MS])
            SoberManagerApp.hide_to_background(app)
        self.assertEqual([delay for delay, _job in app.jobs], [POLL_MS])


if __name__ == "__main__":
    unittest.main()
