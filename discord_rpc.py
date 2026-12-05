from __future__ import annotations

import json
import os
import socket
import stat
import tempfile
import struct
import threading
import time
import uuid
from pathlib import Path

OP_HANDSHAKE = 0
OP_FRAME = 1
OP_CLOSE = 2
OP_PING = 3
OP_PONG = 4

MIN_UPDATE_INTERVAL = 4.0
RETRY_DELAY = 5.0


def _frame(opcode: int, payload: dict) -> bytes:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return struct.pack("<II", opcode, len(body)) + body


def _read_exact(sock: socket.socket, size: int) -> bytes:
    buffer = b""
    while len(buffer) < size:
        chunk = sock.recv(size - len(buffer))
        if not chunk:
            raise ConnectionError("Discord closed the connection")
        buffer += chunk
    return buffer


def _read_frame(sock: socket.socket) -> tuple[int, dict]:
    opcode, length = struct.unpack("<II", _read_exact(sock, 8))
    if length > 1_048_576:
        raise ValueError("Discord frame exceeds the limit")
    body = _read_exact(sock, length) if length else b"{}"
    payload = json.loads(body.decode("utf-8") or "{}")
    if not isinstance(payload, dict):
        raise ValueError("Invalid Discord frame")
    return opcode, payload


def socket_candidates():

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    temp = os.environ.get("TMPDIR")
    bases: list[Path] = []
    if runtime:
        bases.append(Path(runtime))
        for sub in (
            "app/com.discordapp.Discord",
            "app/com.discordapp.DiscordCanary",
            "snap.discord",
            "snap.discord-canary",
        ):
            bases.append(Path(runtime) / sub)
    if temp:
        bases.append(Path(temp))
    bases.append(Path(tempfile.gettempdir()))
    for base in bases:
        for index in range(10):
            yield base / f"discord-ipc-{index}"


class DiscordPresence:
    def __init__(self, client_id: str, image_key: str = "logo"):
        self.client_id = str(client_id).strip()
        self.image_key = (image_key or "").strip()
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._activity: dict[str, str] | None = None
        self._wake = threading.Event()
        self._running = False
        self._thread: threading.Thread | None = None
        self._socket: socket.socket | None = None
        self._started_at = int(time.time() * 1000)
        self.connected = False
        self.last_error = ""

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running or not self.client_id:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="aquastrap-discord"
        )
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        self._wake.set()
        with self._lock:
            sock = self._socket
            self._socket = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.5)
        self.connected = False

    def update(self, details: str, state: str) -> None:
        with self._lock:
            self._activity = {
                "details": (details or "Aquastrap")[:128],
                "state": (state or "")[:128],
            }
        self._wake.set()

    def _wait(self, seconds: float) -> None:
        self._wake.wait(seconds)
        self._wake.clear()

    def _run(self) -> None:
        while self._running:
            sock = self._connect()
            if sock is None:
                self._wait(RETRY_DELAY)
                continue
            try:
                self._session(sock)
            except (
                OSError,
                ConnectionError,
                ValueError,
                json.JSONDecodeError,
            ) as error:
                self.last_error = str(error)
            finally:
                self.connected = False
                with self._lock:
                    if self._socket is sock:
                        self._socket = None
                try:
                    sock.close()
                except OSError:
                    pass
            self._wait(4.0)

    def _connect(self) -> socket.socket | None:
        for path in socket_candidates():
            if not self._running:
                return None
            if not path.exists():
                continue
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(2.0)
            try:
                info = path.stat()
                if info.st_uid != os.getuid() or not stat.S_ISSOCK(info.st_mode):
                    raise OSError("Untrusted Discord socket")
                sock.connect(str(path))
                if hasattr(socket, "SO_PEERCRED"):
                    peer = sock.getsockopt(
                        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
                    )
                    _, uid, _ = struct.unpack("3i", peer)
                    if uid != os.getuid():
                        raise OSError("Discord peer belongs to a different user")
                sock.sendall(
                    _frame(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
                )
                opcode, payload = _read_frame(sock)
            except (OSError, ConnectionError, ValueError, json.JSONDecodeError):
                try:
                    sock.close()
                except OSError:
                    pass
                continue
            if payload.get("evt") == "READY":
                sock.settimeout(None)
                with self._lock:
                    self._socket = sock
                self.connected = True
                self.last_error = ""
                return sock
            if payload.get("evt") == "ERROR":
                data = payload.get("data") or {}
                if not isinstance(data, dict):
                    data = {}
                self.last_error = str(
                    data.get("message") or "Discord rejected the connection"
                )
            try:
                sock.close()
            except OSError:
                pass
        return None

    def _session(self, sock: socket.socket) -> None:
        stop = threading.Event()
        reader = threading.Thread(
            target=self._read_loop,
            args=(sock, stop),
            daemon=True,
            name="aquastrap-discord-reader",
        )
        reader.start()
        last_payload: dict | None = None
        last_sent = 0.0
        while self._running and not stop.is_set():
            with self._lock:
                activity = dict(self._activity) if self._activity else None
            if activity is not None:
                payload = self._payload(activity)
                now = time.monotonic()
                if payload != last_payload and (
                    last_sent == 0.0 or now - last_sent >= MIN_UPDATE_INTERVAL
                ):
                    self._send(
                        sock,
                        {
                            "cmd": "SET_ACTIVITY",
                            "args": {"pid": os.getpid(), "activity": payload},
                            "nonce": str(uuid.uuid4()),
                        },
                    )
                    last_payload = payload
                    last_sent = now
            self._wake.wait(0.4)
            self._wake.clear()
        stop.set()

    def _read_loop(self, sock: socket.socket, stop: threading.Event) -> None:
        try:
            while self._running and not stop.is_set():
                opcode, payload = _read_frame(sock)
                if opcode == OP_PING:
                    self._send(sock, payload, opcode=OP_PONG)
                elif opcode == OP_CLOSE:
                    break
        except (OSError, ConnectionError, ValueError, json.JSONDecodeError):
            pass
        finally:
            stop.set()
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _send(self, sock: socket.socket, payload: dict, opcode: int = OP_FRAME) -> None:
        data = _frame(opcode, payload)
        with self._send_lock:
            sock.sendall(data)

    def _payload(self, activity: dict) -> dict:
        payload: dict = {
            "details": activity.get("details") or "Aquastrap",
            "timestamps": {"start": self._started_at},
            "instance": False,
        }
        state = (activity.get("state") or "").strip()
        if state:
            payload["state"] = state
        if self.image_key:
            payload["assets"] = {
                "large_image": self.image_key,
                "large_text": "Aquastrap",
            }
        return payload
