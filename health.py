from __future__ import annotations

from dataclasses import dataclass
import platform
import shutil
import subprocess

from PySide6.QtCore import QThread, Signal

APP_IDS = {"roblox": "org.vinegarhq.Sober", "studio": "org.vinegarhq.Vinegar"}
APP_NAMES = {"roblox": "Sober", "studio": "Studio (Vinegar)"}
OFFICIAL_REMOTE = "https://dl.flathub.org/repo/flathub.flatpakrepo"
ALLOWED_REMOTES = {"https://dl.flathub.org/repo", "https://flathub.org/repo"}


@dataclass(frozen=True)
class ClientStatus:
    kind: str
    installed: bool
    route: str = ""


@dataclass(frozen=True)
class HealthStatus:
    flatpak: bool
    sober: ClientStatus
    studio: ClientStatus
    architecture: str


def client_status(kind, timeout=5):
    if kind not in APP_IDS:
        raise ValueError("Unknown client")
    native = shutil.which("sober" if kind == "roblox" else "vinegar")
    if native:
        return ClientStatus(kind, True, "native")
    flatpak = shutil.which("flatpak")
    if flatpak:
        try:
            result = subprocess.run(
                [flatpak, "info", "--show-ref", APP_IDS[kind]],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if result.returncode == 0:
                return ClientStatus(kind, True, "flatpak")
        except (OSError, subprocess.TimeoutExpired):
            pass
    return ClientStatus(kind, False)


def inspect_system():
    return HealthStatus(
        bool(shutil.which("flatpak")),
        client_status("roblox"),
        client_status("studio"),
        platform.machine().lower(),
    )


def installation_commands(kind, flatpak=None):
    if kind not in APP_IDS:
        raise ValueError("Unknown client")
    binary = flatpak or shutil.which("flatpak")
    if not binary:
        raise ValueError(
            "Flatpak is missing. Install Flatpak with your system package manager first."
        )
    return [
        [binary, "remote-add", "--user", "--if-not-exists", "flathub", OFFICIAL_REMOTE],
        [
            binary,
            "install",
            "--user",
            "--noninteractive",
            "--assumeyes",
            "--or-update",
            "flathub",
            APP_IDS[kind],
        ],
    ]


class HealthWorker(QThread):
    resultReady = Signal(object)

    def run(self):
        self.resultReady.emit(inspect_system())


class InstallWorker(QThread):
    output = Signal(str)
    resultReady = Signal(bool, str)

    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self.kind = kind

    def run(self):
        try:
            self._install()
        except Exception as error:
            self.resultReady.emit(False, str(error))

    def _install(self):
        binary = shutil.which("flatpak")
        if not binary:
            raise ValueError(
                "Flatpak is not installed. Install it with your system package manager, then try again."
            )
        if platform.system() != "Linux" or platform.machine().lower() not in {
            "x86_64",
            "amd64",
        }:
            raise ValueError("The supported Sober setup requires x86-64 Linux.")
        result = subprocess.run(
            [binary, "remotes", "--user", "--columns=name,url"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if result.returncode != 0:
            raise ValueError("Cannot read Flatpak remotes. Check your Flatpak setup.")
        for line in result.stdout.splitlines():
            parts = line.split()
            if (
                len(parts) >= 2
                and parts[0] == "flathub"
                and parts[1].rstrip("/") not in ALLOWED_REMOTES
            ):
                raise ValueError(
                    "The user Flathub remote has an unexpected URL. Fix that remote manually before installing."
                )
        for command in installation_commands(self.kind, binary):
            if self.isInterruptionRequested():
                self.resultReady.emit(
                    False, "Installation stopped before the next step."
                )
                return
            self.output.emit(
                "Adding Flathub…"
                if "remote-add" in command
                else "Installing or updating " + APP_NAMES[self.kind] + "…"
            )
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                start_new_session=True,
            )
            while True:
                try:
                    raw, _ = process.communicate(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    if self.isInterruptionRequested():
                        process.terminate()
                        try:
                            process.communicate(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.communicate()
                        self.resultReady.emit(
                            False,
                            "Installation stopped. You can retry safely; no client data was deleted.",
                        )
                        return
            if process.returncode != 0:
                message = (raw or "Flatpak failed.")[-2000:]
                self.resultReady.emit(False, message)
                return
        installed = client_status(self.kind)
        self.resultReady.emit(
            installed.installed,
            "Installed. On first launch, finish the client’s own setup and sign in there."
            if installed.installed
            else "Installation finished but the client was not detected. Refresh Setup and check Flatpak.",
        )
