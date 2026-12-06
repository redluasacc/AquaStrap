#!/usr/bin/env python3
from pathlib import Path
import faulthandler
import os
import sys
import time
import traceback

try:
    import tkinter as tk
except ModuleNotFoundError as error:
    print("AquaStrap requires Tkinter. Install python3-tk or python3-tkinter, then launch AquaStrap again.", file=sys.stderr)
    raise SystemExit(1) from error

from config_store import ConfigStore
from instance import QUIT, SHOW, send_command
from theme import APP_VERSION
from ui import SoberManagerApp


def _crash_log():
    """Open the append-only log that records anything that kills the app.

    Launched from the desktop entry there is no terminal, so a silent exit is
    otherwise invisible; a "started" line without a "clean exit" line means the
    process died and faulthandler has the reason.
    """
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    try:
        target = base / "aquastrap" / "crash.log"
        target.parent.mkdir(parents=True, exist_ok=True)
        return target.open("a", encoding="utf-8")
    except OSError:
        return None


def main() -> int:
    arguments = sys.argv[1:]
    if "--quit" in arguments:
        if send_command(QUIT):
            return 0
        print("AquaStrap is not running.", file=sys.stderr)
        return 1
    # Closing the window leaves a hidden instance owning the F8 Dock; a second
    # launch raises that instance instead of starting a duplicate.
    if send_command(SHOW):
        return 0

    log = _crash_log()
    report = None
    if log is not None:
        try:
            log.write(f"--- AquaStrap {APP_VERSION} started {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            log.flush()
        except OSError:
            pass
        faulthandler.enable(file=log, all_threads=True)

        def report(exc_type, exc, tb) -> None:
            try:
                traceback.print_exception(exc_type, exc, tb, file=log)
                log.flush()
            except Exception:
                pass
            traceback.print_exception(exc_type, exc, tb)

        sys.excepthook = report

    app = SoberManagerApp(ConfigStore())
    if report is not None:
        app.report_callback_exception = report
    icon_path = Path(__file__).with_name("images") / "AquaStrap" / "AquaStrap.png"
    if not icon_path.exists():
        icon_path = Path(__file__).with_name("icon.png")
    if icon_path.exists():
        try:
            app.iconphoto(True, tk.PhotoImage(file=str(icon_path)))
        except tk.TclError:
            pass
    app.mainloop()
    if log is not None:
        try:
            log.write(f"--- AquaStrap {APP_VERSION} exited cleanly {time.strftime('%H:%M:%S')} ---\n")
            log.flush()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
