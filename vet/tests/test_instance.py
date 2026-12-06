from __future__ import annotations

import os
import tempfile
import time
import unittest
from unittest import mock

from instance import QUIT, SHOW, InstanceServer, send_command, socket_path


class FakeRoot:
    """Stand-in for the Tk root: records the callbacks scheduled on it."""

    def __init__(self) -> None:
        self.jobs: dict[str, object] = {}
        self.count = 0

    def after(self, _delay, callback):
        self.count += 1
        key = str(self.count)
        self.jobs[key] = callback
        return key

    def after_cancel(self, job) -> None:
        self.jobs.pop(job, None)

    def run_once(self) -> None:
        jobs, self.jobs = self.jobs, {}
        for callback in jobs.values():
            callback()


class InstanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        patcher = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self._temp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = FakeRoot()
        self.commands: list[str] = []
        self.server = InstanceServer(self.root, self.commands.append)
        self.addCleanup(self.server.stop)

    def _until(self, predicate, timeout: float = 2.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.root.run_once()
            if predicate():
                return True
            time.sleep(0.02)
        return False

    def test_second_launch_raises_the_running_instance(self) -> None:
        self.assertTrue(self.server.start())
        self.assertTrue(send_command(SHOW))
        self.assertTrue(self._until(lambda: self.commands == [SHOW]))

    def test_quit_reaches_the_handler(self) -> None:
        self.assertTrue(self.server.start())
        self.assertTrue(send_command(QUIT))
        self.assertTrue(self._until(lambda: self.commands == [QUIT]))

    def test_absent_instance_is_reported(self) -> None:
        self.assertFalse(send_command(SHOW))

    def test_stale_socket_file_is_replaced(self) -> None:
        socket_path().write_text("", encoding="utf-8")
        self.assertTrue(self.server.start())
        self.assertTrue(send_command(SHOW))
        self.assertTrue(self._until(lambda: self.commands == [SHOW]))

    def test_stopping_removes_the_socket(self) -> None:
        self.assertTrue(self.server.start())
        self.assertTrue(socket_path().exists())
        self.server.stop()
        self.assertFalse(socket_path().exists())
        self.assertFalse(send_command(SHOW))


if __name__ == "__main__":
    unittest.main()
