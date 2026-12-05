from __future__ import annotations

import shutil
import subprocess
import time
from health import client_status
from game_links import game_uri

TARGETS = {
    "roblox": (
        ("sober", ("sober",)),
        ("flatpak", ("flatpak", "run", "org.vinegarhq.Sober")),
    ),
    "studio": (
        ("vinegar", ("vinegar", "studio")),
        ("flatpak", ("flatpak", "run", "org.vinegarhq.Vinegar", "studio")),
    ),
}


def launch_target(
    kind, on_progress=None, should_stop=None, startup_timeout=1.2, place_id=None
):
    if kind not in TARGETS:
        return False, "Unknown launch target."
    report = on_progress or (lambda value, message: None)
    stopped = should_stop or (lambda: False)
    name = "Sober" if kind == "roblox" else "Roblox Studio"
    report(12, f"Looking for {name}…")
    status = client_status(kind)
    if not status.installed:
        return False, f"{name} is not installed. Open Setup to install it from Flathub."
    uri = game_uri(place_id) if place_id is not None and kind == "roblox" else None
    for binary, argv in TARGETS[kind]:
        if stopped():
            return False, "Launch cancelled before starting a client."
        if shutil.which(binary) is None:
            continue
        if binary == "flatpak" and status.route != "flatpak":
            continue
        if uri:
            argv = (
                (
                    "flatpak",
                    "run",
                    "--file-forwarding",
                    "org.vinegarhq.Sober",
                    "--",
                    "@@u",
                    uri,
                    "@@",
                )
                if binary == "flatpak"
                else ("sober", "--", uri)
            )
        report(35, f"Starting {name} through {binary}…")
        try:
            process = subprocess.Popen(
                argv,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            return False, f"Could not launch {name}: {error}"
        report(70, "Checking the initial process handoff…")
        deadline = time.monotonic() + max(0, startup_timeout)
        while True:
            code = process.poll()
            if code is not None:
                if code != 0:
                    return (
                        False,
                        f"{name} exited during startup (code {code}). Check that the client or its Flatpak package is installed correctly.",
                    )
                report(100, "Launch command completed.")
                return (
                    True,
                    f"The {name} launch command completed. AquaStrap cannot confirm when the game window has finished loading.",
                )
            if stopped():
                return (
                    True,
                    f"{name} was started. AquaStrap stopped monitoring the handoff; the client may still be running.",
                )
            if time.monotonic() >= deadline:
                report(100, "Client process started.")
                return (
                    True,
                    f"{name} is running. Further initialization and game loading are handled by the client.",
                )
            time.sleep(0.04)
    return (
        False,
        f"{name} launcher not found. Install the client or its Flatpak package, then try again.",
    )
