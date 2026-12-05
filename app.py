from __future__ import annotations

import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="AquaStrap version RIP — Linux Sober control room"
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use temporary configs and simulated client loading screens",
    )
    parser.add_argument(
        "--page",
        choices=(
            "home",
            "games",
            "setup",
            "settings",
            "flags",
            "presets",
            "integrations",
            "appearance",
            "discord",
            "about",
        ),
        default="home",
    )
    args = parser.parse_args(argv)
    try:
        from PySide6.QtWidgets import QApplication
        from startup import StartupCoordinator
    except ModuleNotFoundError as error:
        print(
            f"Missing dependency: {error.name}\nRun bash run.sh to set up the local environment.",
            file=sys.stderr,
        )
        return 1
    app = QApplication(sys.argv[:1])
    app.setApplicationName("AquaStrap version RIP")
    app.setOrganizationName("AquaStrap")
    app.setStyle("Fusion")
    coordinator = StartupCoordinator(app, args)
    coordinator.start()
    result = app.exec()
    coordinator.cleanup()
    return coordinator.exit_code or result


if __name__ == "__main__":
    raise SystemExit(main())
