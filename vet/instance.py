"""Single-instance handoff: closing the window leaves AquaStrap running hidden.

The F8 Dock is a Tk window owned by AquaStrap's own process, so it can only be
summoned while that process is alive. Closing the settings window therefore
hides it instead of exiting, and a later launch talks to the hidden instance
over a Unix socket: it raises the window again, or exits with ``--quit``.
"""

from __future__ import annotations

import os
import queue
import socket
import threading
from pathlib import Path

SHOW = "show"
QUIT = "quit"
_ANSWER = b"ok\n"


def socket_path() -> Path:
    """Where the running instance listens; short enough for an AF_UNIX name."""
    base = os.environ.get("XDG_RUNTIME_DIR") or os.environ.get("TMPDIR") or "/tmp"
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return Path(base) / f"aquastrap-{uid}.sock"


def send_command(command: str, timeout: float = 0.6) -> bool:
    """Deliver one command to a running AquaStrap; False when none is listening."""
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(timeout)
    try:
        client.connect(str(socket_path()))
        client.sendall(command.encode("utf-8") + b"\n")
        return client.recv(len(_ANSWER)) == _ANSWER
    except (OSError, ValueError):
        return False
    finally:
        try:
            client.close()
        except OSError:
            pass


class InstanceServer:
    """Accept show/quit requests from later launches and run them on the Tk thread.

    The socket thread never touches Tk; commands are queued and drained by a
    short ``after`` poll on the root window.
    """

    POLL_MS = 200

    def __init__(self, root, handler):
        self._root = root
        self._handler = handler
        self._commands: queue.SimpleQueue[str] = queue.SimpleQueue()
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._closed = False
        self._job = None

    def start(self) -> bool:
        path = socket_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(str(path))
            server.listen(4)
            server.settimeout(0.5)
        except OSError:
            return False
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        self._socket = server
        self._thread = threading.Thread(target=self._serve, name="aquastrap-commands",
                                        daemon=True)
        self._thread.start()
        self._poll()
        return True

    def _serve(self) -> None:
        server = self._socket
        if server is None:
            return
        while not self._closed:
            try:
                connection, _ = server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                connection.settimeout(1.0)
                command = connection.recv(64).decode("utf-8", "replace").strip()
                if command in (SHOW, QUIT):
                    self._commands.put(command)
                    connection.sendall(_ANSWER)
            except OSError:
                pass
            finally:
                try:
                    connection.close()
                except OSError:
                    pass

    def _poll(self) -> None:
        self._job = None
        if self._closed:
            return
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            try:
                self._handler(command)
            except Exception:
                pass
        try:
            self._job = self._root.after(self.POLL_MS, self._poll)
        except Exception:
            self._job = None

    def stop(self) -> None:
        """Stop listening and remove the socket; safe to call more than once."""
        self._closed = True
        job, self._job = self._job, None
        if job is not None:
            try:
                self._root.after_cancel(job)
            except Exception:
                pass
        server, self._socket = self._socket, None
        if server is not None:
            try:
                server.close()
            except OSError:
                pass
        thread, self._thread = self._thread, None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        try:
            socket_path().unlink()
        except OSError:
            pass
