"""AquaStrap start screen: the launcher card shown over the moonlit ocean."""

from __future__ import annotations

import os
import shutil
import subprocess
import tkinter as tk
import webbrowser

from mod_manager import ModError, stage_enabled_mods
from theme import (
    ACCENT,
    ACCENT_DEEP,
    ACCENT_SOFT,
    APP_NAME,
    APP_VERSION,
    CARD,
    CARD_HI,
    DANGER,
    DISCORD_URL,
    FAINT,
    GITHUB_URL,
    IMAGE_ROOT,
    INK,
    MUTED,
    OceanScene,
    STROKE,
    SURFACE,
    TEXT,
    gradient_round_rect,
    load_icon,
    load_logo,
    mix,
    round_rect,
    tween,
)

ROWS = (
    ("launch", "play", "Launch Roblox", 100),
    ("configure", "settings", "Configure settings", 172),
    ("studio", "studio", "Launch Roblox Studio", 244),
)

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


def icon_drift(image: tk.PhotoImage) -> tuple[float, float]:
    """Offset from the frame centre to the centre of the icon's painted pixels.

    Asset icons are square frames with the artwork not always centred inside
    them (the play triangle, for one), so drawing at the frame centre makes
    them look off-centre in their tiles.
    """
    width, height = image.width(), image.height()
    columns = [x for x in range(width) if any(not image.transparency_get(x, y) for y in range(height))]
    rows = [y for y in range(height) if any(not image.transparency_get(x, y) for x in range(width))]
    if not columns or not rows:
        return 0.0, 0.0
    return (
        (width - 1) / 2 - (columns[0] + columns[-1]) / 2,
        (height - 1) / 2 - (rows[0] + rows[-1]) / 2,
    )


FLATPAK_IDS = {"roblox": "org.vinegarhq.Sober", "studio": "org.vinegarhq.Vinegar",
              "mocktail": "org.vinegarhq.Mocktail"}
BINARIES = {"roblox": "sober", "studio": "vinegar", "mocktail": "mocktail"}


def running_instance(kind: str) -> bool:
    """True when Sober/Studio is already up.

    Starting a second copy is what makes Sober throw up the "frozen instance"
    notification, so AquaStrap refuses instead of spawning a duplicate.
    """
    app_id = FLATPAK_IDS[kind]
    binary = BINARIES[kind]
    # Sober runs inside bwrap/flatpak, so match wrapper command lines too, and
    # ignore zombies: a defunct service can't hold the session lock.
    if shutil.which("ps"):
        try:
            listing = subprocess.run(["ps", "-eo", "pid=,stat=,comm=,args="],
                                     capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            listing = None
        if listing is not None and listing.returncode == 0:
            for line in listing.stdout.splitlines():
                pid, _, rest = line.strip().partition(" ")
                stat, _, rest = rest.strip().partition(" ")
                comm, _, args = rest.strip().partition(" ")
                if not pid.isdigit() or int(pid) == os.getpid() or "Z" in stat:
                    continue
                if comm in (binary, f"{binary}_services"):
                    return True
                # Only wrappers count here: any shell whose command line merely
                # mentions the app id (e.g. a flatpak kill) must not match.
                if comm in ("bwrap", "flatpak") and (app_id in args or binary in args.split()):
                    return True
            return False
    if shutil.which("flatpak"):
        try:
            listing = subprocess.run(["flatpak", "ps", "--columns=application"],
                                     capture_output=True, text=True, timeout=3)
            if listing.returncode == 0 and app_id in listing.stdout.split():
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


def game_running() -> bool:
    """True while a Sober or Mocktail session is alive, for the overlay's auto-close."""
    return running_instance("roblox") or running_instance("mocktail")


def _stage_mods_before_launch() -> str | None:
    """Apply enabled mods before either the native or Flatpak Sober command."""
    try:
        stage_enabled_mods()
    except (ModError, OSError) as error:
        return str(error)
    return None


def launch_target(kind: str) -> tuple[bool, str]:
    """Best-effort launch of Sober or Roblox Studio using whatever is installed."""
    if running_instance(kind):
        name = "Sober" if kind == "roblox" else "Roblox Studio"
        hint = FLATPAK_IDS[kind]
        return False, (f"{name} is already running — close it first "
                       f"(flatpak kill {hint})")
    if kind == "roblox":
        staging_error = _stage_mods_before_launch()
        if staging_error:
            return False, f"Mod staging failed: {staging_error}"
    for binary, argv in TARGETS[kind]:
        if shutil.which(binary) is None:
            continue
        try:
            subprocess.Popen(
                argv,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            return False, f"Could not launch: {error}"
        name = "Roblox" if kind == "roblox" else "Roblox Studio"
        return True, f"Launching {name}…"
    missing = "Sober" if kind == "roblox" else "Roblox Studio"
    return False, f"{missing} launcher not found on PATH"


def _roblox_handler() -> str | None:
    """Desktop entry registered for roblox:// links, if any."""
    if shutil.which("xdg-mime") is None:
        return None
    try:
        result = subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/roblox"],
                                capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    for line in (result.stdout or "").splitlines():
        name = line.strip()
        if name and name != "nothing":
            return name
    return None


def launch_place(place_id: int) -> tuple[bool, str]:
    """Join a specific experience through Sober's roblox:// handler.

    Sober only runs one client, but it stays registered for the scheme: handing
    the link to that handler lets the running client take the join instead of
    spawning a second instance, which is what triggers the frozen-instance
    warning.
    """
    uri = f"roblox://experiences/start?placeId={int(place_id)}"
    running = running_instance("roblox")
    if not running:
        staging_error = _stage_mods_before_launch()
        if staging_error:
            return False, f"Mod staging failed: {staging_error}"
    if running and _roblox_handler() and shutil.which("xdg-open"):
        try:
            subprocess.Popen(
                ["xdg-open", uri],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            return False, f"Could not hand the link to Sober: {error}"
        return True, "Joining through the running client…"
    for binary, argv in TARGETS["roblox"]:
        if shutil.which(binary) is None:
            continue
        try:
            subprocess.Popen(
                [*argv, uri],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            return False, f"Could not join: {error}"
        return True, "Joining through Sober…" if running else "Joining experience…"
    if shutil.which("xdg-open"):
        try:
            subprocess.Popen(
                ["xdg-open", uri],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as error:
            return False, f"Could not join: {error}"
        return True, "Joining experience…"
    return False, "Sober launcher not found on PATH"


class LoadingScreen(tk.Frame):
    """Dedicated startup screen, deliberately not a restyled launcher.

    Full-bleed navy wash, an editorial block on the left, a checklist of startup
    stages, and a thin progress line along the floor. The launcher's card, ocean
    artwork and pill button are not reused here.
    """

    TICK = 30
    DURATION = 1900
    STAGES = (
        (0.08, "Preparing the client"),
        (0.40, "Checking the installation"),
        (0.72, "Starting Roblox"),
    )

    def __init__(self, master, *, title: str, on_finish, on_close):
        super().__init__(master, bg=INK)
        self._title = title
        self.on_finish = on_finish
        self.on_close = on_close
        self._state = "running"
        self._elapsed = 0
        self._job = None
        self._closed = False
        self._rows: list[tuple[int, int]] = []
        self._status_item = None
        self._cancel_label = None
        self._percent = None
        self._track = None
        self._logo = None
        self.canvas = tk.Canvas(self, bg=INK, highlightthickness=0, bd=0,
                                width=LauncherView.WIDTH, height=LauncherView.HEIGHT)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self._on_configure)
        self.bind("<Escape>", lambda _event: self.cancel())
        self._job = self.after(self.TICK, self._advance)

    # -- painting ---------------------------------------------------------
    def _on_configure(self, event) -> None:
        if event.width >= 400 and event.height >= 300:
            self._render()

    def _render(self) -> None:
        canvas = self.canvas
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 400 or height < 300:
            return
        canvas.delete("all")

        steps = 24
        for index in range(steps):
            top = height * index / steps
            bottom = height * (index + 1) / steps + 1
            canvas.create_rectangle(
                0, top, width, bottom, outline="", tags="ui",
                fill=mix(mix(SURFACE, INK, 0.30), INK, index / (steps - 1)),
            )

        glow_x, glow_y = width * 0.12, height * 0.95
        for ring in range(10, 0, -1):
            spread = width * 0.035 * ring
            canvas.create_oval(
                glow_x - spread, glow_y - spread * 0.55,
                glow_x + spread, glow_y + spread * 0.55,
                outline="", tags="ui",
                fill=mix(INK, ACCENT_DEEP, 0.035 * (11 - ring)),
            )

        logo = load_logo(26)
        brand_x = 44
        if logo is not None:
            self._logo = logo
            canvas.create_image(brand_x, 38, image=logo, anchor="w", tags="ui")
            brand_x += logo.width() + 12
        canvas.create_text(brand_x, 30, text=APP_NAME, anchor="w", fill=TEXT,
                           font=("TkDefaultFont", 11, "bold"), tags="ui")
        canvas.create_text(brand_x, 46, text=f"Version {APP_VERSION}", anchor="w", fill=ACCENT,
                           font=("TkDefaultFont", 7, "bold"), tags="ui")

        self._cancel_label = canvas.create_text(
            width - 46, 38, text="✕   Cancel", anchor="e", fill=MUTED,
            font=("TkDefaultFont", 9), tags=("ui", "cancel"),
        )
        canvas.tag_bind("cancel", "<Button-1>", lambda _event: self.cancel())
        canvas.tag_bind("cancel", "<Enter>", lambda _event: self._paint_cancel(True))
        canvas.tag_bind("cancel", "<Leave>", lambda _event: self._paint_cancel(False))

        left = 64
        top = height * 0.29
        canvas.create_text(left, top, text="STARTUP", anchor="w", fill=FAINT,
                           font=("TkDefaultFont", 7, "bold"), tags="ui")
        canvas.create_text(left, top + 32, text=self._title, anchor="w", fill=TEXT,
                           font=("TkDefaultFont", 24, "bold"), tags="ui")
        canvas.create_text(left, top + 60, text="Roblox opens as soon as the client is ready.",
                           anchor="w", fill=MUTED, font=("TkDefaultFont", 9), tags="ui")

        self._rows = []
        row_y = top + 102
        for _threshold, label in self.STAGES:
            dot = canvas.create_oval(left - 1, row_y - 3, left + 5, row_y + 3,
                                     fill=FAINT, outline="", tags="ui")
            text = canvas.create_text(left + 20, row_y, text=label, anchor="w", fill=FAINT,
                                      font=("TkDefaultFont", 9), tags="ui")
            self._rows.append((dot, text))
            row_y += 26

        self._status_item = canvas.create_text(
            left, row_y + 4, text="", anchor="w", fill=MUTED, width=int(width * 0.6),
            justify="left", font=("TkDefaultFont", 8), tags="ui",
        )

        line_y = height - 58
        self._track = (left, line_y, width - left, line_y + 3)
        round_rect(canvas, left, line_y, width - left, line_y + 3, 1.5,
                   fill=mix(SURFACE, "#ffffff", 0.06), outline="", tags="ui")
        canvas.create_text(left, line_y - 14, text="ESC to cancel", anchor="w", fill=FAINT,
                           font=("TkDefaultFont", 8), tags="ui")
        self._percent = canvas.create_text(width - left, line_y - 14, text="0%", anchor="e",
                                           fill=FAINT, font=("TkDefaultFont", 8), tags="ui")
        self._paint(0.02)

    def _paint_cancel(self, hovered: bool) -> None:
        try:
            self.canvas.itemconfigure(self._cancel_label, fill=TEXT if hovered else MUTED)
            self.canvas.configure(cursor="hand2" if hovered else "")
        except tk.TclError:
            pass

    def _paint(self, progress: float) -> None:
        if self._track is None:
            return
        canvas = self.canvas
        x1, y1, x2, y2 = self._track
        canvas.delete("fill")
        done = min(1.0, progress)
        if done > 0:
            end = x1 + (x2 - x1) * done
            if end - x1 >= 8:
                round_rect(canvas, x1, y1, end, y2, (y2 - y1) / 2, fill=ACCENT,
                           outline="", tags=("ui", "fill"))
        if self._percent is not None:
            canvas.itemconfigure(self._percent, text=f"{round(done * 100)}%")
        active = 0
        for index, (threshold, _label) in enumerate(self.STAGES):
            if done >= threshold:
                active = index
        for index, (dot, text) in enumerate(self._rows):
            if index < active:
                dot_fill, tone = mix(ACCENT_SOFT, INK, 0.35), MUTED
            elif index == active:
                dot_fill, tone = ACCENT, TEXT
            else:
                dot_fill, tone = FAINT, FAINT
            canvas.itemconfigure(dot, fill=dot_fill)
            canvas.itemconfigure(text, fill=tone)

    # -- progress ---------------------------------------------------------
    def _advance(self) -> None:
        self._job = None
        if not self.winfo_exists():
            return
        self._elapsed += self.TICK
        ratio = min(1.0, self._elapsed / self.DURATION)
        progress = 1.0 if ratio >= 1.0 else 0.94 * (1 - (1 - ratio) ** 2)
        self._paint(progress)
        if ratio >= 1.0:
            self._start_launch()
            return
        self._job = self.after(self.TICK, self._advance)

    def _start_launch(self) -> None:
        self._state = "launching"
        try:
            ok, message = self.on_finish()
        except Exception as error:
            ok, message = False, str(error)
        self._paint(1.0)
        if ok:
            self._state = "done"
            self._set_stage("Ready — the client is opening.")
            self._job = self.after(650, lambda: self._close(cancelled=False))
        else:
            self._state = "failed"
            self._set_stage(message, error=True)
            self._rename_button("Close")

    def _set_stage(self, text: str, error: bool = False) -> None:
        if self._status_item is None:
            return
        try:
            self.canvas.itemconfigure(self._status_item, text=text,
                                      fill="#f0a3b0" if error else mix(MUTED, "#ffffff", 0.15))
        except tk.TclError:
            pass

    def _rename_button(self, label: str) -> None:
        if self._cancel_label is not None:
            try:
                self.canvas.itemconfigure(self._cancel_label, text=f"✕   {label}")
            except tk.TclError:
                pass

    # -- dismissal --------------------------------------------------------
    def cancel(self) -> None:
        self._close(cancelled=self._state == "running")

    def _close(self, cancelled: bool) -> None:
        if self._closed:
            return
        self._closed = True
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        callback = self.on_close
        try:
            self.destroy()
        except tk.TclError:
            pass
        if callback is not None:
            callback(cancelled)


class LauncherView(tk.Frame):
    WIDTH = 900
    HEIGHT = 500

    def __init__(self, master, *, on_launch, on_configure, on_about, on_quit):
        super().__init__(master, bg=INK)
        self.on_launch = on_launch
        self.on_configure = on_configure
        self.on_about = on_about
        self.on_quit = on_quit
        self.canvas = tk.Canvas(self, bg=INK, highlightthickness=0, bd=0, width=self.WIDTH, height=self.HEIGHT)
        self.canvas.pack(fill="both", expand=True)
        self.scene = OceanScene(self.canvas, animate=True, moon=(0.30, 0.14))
        self.logo = load_logo(120)
        self._row_icons = {
            "launch": load_icon("play", 18, "dark"),
            "configure": load_icon("settings", 18, "active"),
            "studio": load_icon("studio", 18),
        }
        self._row_drift = {
            key: icon_drift(image) for key, image in self._row_icons.items() if image is not None
        }
        self._row_levels = {key: 0.0 for key, _, _, _ in ROWS}
        self._row_parts: dict[str, dict] = {}
        self._status = "Ready"
        self._status_ok = True
        self._loading: LoadingScreen | None = None
        self._status_item: int | None = None
        self._status_dot: int | None = None
        self._ui_shift = 16.0
        self._stage = (self.WIDTH, self.HEIGHT)
        self._rendered = False
        self._intro_started = False
        self.bind("<Destroy>", lambda _event: self.scene.stop())
        self.canvas.bind("<Configure>", self._on_configure)

    # -- layout -----------------------------------------------------------
    def _on_configure(self, event) -> None:
        if event.width < 260 or event.height < 260:
            return
        if (event.width, event.height) == self._stage and self._rendered:
            return
        self._stage = (event.width, event.height)
        self._render(event.width, event.height)

    def _render(self, width: int, height: int) -> None:
        canvas = self.canvas
        canvas.delete("all")
        self.scene.paint(width, height)
        self.scene.start()

        offset = int(self._ui_shift)
        card_x1, card_y1 = width - 528, 20 + offset
        card_x2, card_y2 = width - 22, height - 20 + offset
        row_x1, row_x2 = card_x1 + 24, card_x2 - 24
        art_center = card_x1 / 2

        round_rect(
            canvas, card_x1, card_y1, card_x2, card_y2, 22,
            fill=mix(CARD, INK, 0.25), outline=STROKE, width=1, tags="ui",
        )

        if self.logo is not None:
            canvas.create_image(art_center, 92 + offset, image=self.logo, anchor="n", tags="ui")
        canvas.create_text(
            art_center, 244 + offset, text=APP_NAME, anchor="center",
            fill=TEXT, font=("TkDefaultFont", 28, "bold"), tags="ui",
        )
        canvas.create_text(
            art_center, 274 + offset, text=f"Version {APP_VERSION}", anchor="center",
            fill=ACCENT, font=("TkDefaultFont", 8, "bold"), tags="ui",
        )

        close_tag = "close"
        close_bg = round_rect(
            canvas, card_x2 - 46, card_y1 + 18, card_x2 - 18, card_y1 + 46, 10,
            fill=mix(CARD, INK, 0.25), outline="", tags=("ui", close_tag),
        )
        close_glyph = canvas.create_text(
            card_x2 - 32, card_y1 + 31, text="×", anchor="center",
            fill=MUTED, font=("TkDefaultFont", 14), tags=("ui", close_tag),
        )
        self._close_items = (close_bg, close_glyph)
        canvas.tag_bind(close_tag, "<Button-1>", lambda _event: self.on_quit())
        canvas.tag_bind(close_tag, "<Enter>", lambda _event: self._paint_close(True))
        canvas.tag_bind(close_tag, "<Leave>", lambda _event: self._paint_close(False))

        canvas.create_text(
            row_x1, card_y1 + 62, text="QUICK START", anchor="w",
            fill=FAINT, font=("TkDefaultFont", 8, "bold"), tags="ui",
        )

        self._row_parts = {}
        for key, icon, label, y in ROWS:
            self._draw_row(key, icon, label, row_x1, row_x2, y)
            tag = f"row-{key}"
            canvas.tag_bind(tag, "<Button-1>", lambda _event, name=key: self._activate(name))
            canvas.tag_bind(tag, "<Enter>", lambda _event, name=key: self._hover(name, True))
            canvas.tag_bind(tag, "<Leave>", lambda _event, name=key: self._hover(name, False))

        community_y = card_y1 + 318
        canvas.create_text(row_x1, community_y, text="COMMUNITY", anchor="w", fill=FAINT,
                           font=("TkDefaultFont", 8, "bold"), tags="ui")
        self._link_items = {}
        self._draw_link("discord", "◈", "Discord", "discord.gg/ECsQ7xa3Xd",
                        row_x1, row_x2, community_y + 26, DISCORD_URL)
        self._draw_link("github", "◈", "GitHub",
                        GITHUB_URL.replace("https://", "") if GITHUB_URL else "link coming soon",
                        row_x1, row_x2, community_y + 50, GITHUB_URL)

        about = canvas.create_text(
            row_x1, community_y + 82, text=f"ⓘ   About {APP_NAME}", anchor="w",
            fill=MUTED, font=("TkDefaultFont", 9), tags=("ui", "link-about"),
        )
        canvas.tag_bind("link-about", "<Enter>", lambda _event, i=about: self._paint_small_link(i, True))
        canvas.tag_bind("link-about", "<Leave>", lambda _event, i=about: self._paint_small_link(i, False))
        canvas.tag_bind("link-about", "<Button-1>", lambda _event: self.on_about())
        docs = canvas.create_text(
            row_x1 + 142, community_y + 82, text="↗   Sober documentation", anchor="w",
            fill=MUTED, font=("TkDefaultFont", 9), tags=("ui", "link-docs"),
        )
        canvas.tag_bind("link-docs", "<Enter>", lambda _event, i=docs: self._paint_small_link(i, True))
        canvas.tag_bind("link-docs", "<Leave>", lambda _event, i=docs: self._paint_small_link(i, False))
        canvas.tag_bind("link-docs", "<Button-1>", lambda _event: self._open_docs())

        footer_y = card_y2 - 30
        self._status_dot = canvas.create_oval(
            row_x1 - 1, footer_y - 3, row_x1 + 5, footer_y + 3,
            fill=ACCENT, outline="", tags="ui",
        )
        self._status_item = canvas.create_text(
            row_x1 + 14, footer_y, text=self._status, anchor="w",
            fill=MUTED, font=("TkDefaultFont", 9), tags="ui",
        )
        canvas.create_text(
            row_x2 - 92, footer_y, text="F8 dock", anchor="e",
            fill=FAINT, font=("TkDefaultFont", 8), tags="ui",
        )
        canvas.create_text(
            row_x2, footer_y, text=f"Version {APP_VERSION}", anchor="e",
            fill=FAINT, font=("TkDefaultFont", 8), tags="ui",
        )
        self._rendered = True
        if not self._intro_started:
            self._intro_started = True
            self.after(60, self.play_intro)

    def _row_colors(self, level: float, primary: bool = False) -> tuple[str, str]:
        top = mix(CARD_HI, "#ffffff", 0.05)
        bottom = mix(CARD_HI, INK, 0.45)
        if primary:
            top = mix(top, ACCENT, 0.10)
            bottom = mix(bottom, ACCENT, 0.05)
        return mix(top, "#2b6484", 0.85 * level), mix(bottom, "#0e3651", 0.75 * level)

    def _draw_row(self, key, icon, label, x1, x2, y) -> None:
        level = self._row_levels[key]
        canvas = self.canvas
        tags = ("ui", f"row-{key}")
        y = y + int(self._ui_shift)
        primary = key == "launch"
        top, bottom = self._row_colors(level, primary)
        bands = gradient_round_rect(canvas, x1, y, x2, y + 58, 14, top, bottom, tags=tags)
        ring = round_rect(canvas, x1 + 1, y + 1, x2 - 1, y + 57, 13, fill="",
                          outline=mix(STROKE, ACCENT, 0.10 + 0.55 * level), width=1, tags=tags)
        tile_x1, tile_y1 = x1 + 16, y + 13
        tile_x2, tile_y2 = tile_x1 + 32, tile_y1 + 32
        tile = None
        if primary:
            gradient_round_rect(canvas, tile_x1, tile_y1, tile_x2, tile_y2, 10,
                                ACCENT_SOFT, ACCENT, tags=tags)
        else:
            tile = round_rect(canvas, tile_x1, tile_y1, tile_x2, tile_y2, 10,
                              fill=mix(CARD, ACCENT, 0.12 + 0.20 * level),
                              outline=mix(STROKE, ACCENT, 0.22 + 0.35 * level), width=1, tags=tags)
        icon_x = tile_x1 + 16
        icon_image = self._row_icons.get(key)
        if icon_image is not None:
            drift_x, drift_y = self._row_drift.get(key, (0.0, 0.0))
            # A play triangle reads as centred when its art sits a touch right.
            optical_x = 1.0 if primary else 0.0
            icon_item = canvas.create_image(icon_x + drift_x + optical_x, tile_y1 + 16 + drift_y,
                                            image=icon_image, anchor="center", tags=tags)
        else:
            glyph = {"play": "▶", "settings": "⚙", "studio": "▣"}.get(icon, "•")
            icon_item = canvas.create_text(icon_x, tile_y1 + 16, text=glyph, anchor="center",
                                           fill="#04131f" if primary else mix(MUTED, TEXT, 0.35 + 0.65 * level),
                                           font=("TkDefaultFont", 12), tags=tags)
        canvas.create_text(x1 + 62, y + 29, text=label, anchor="w", fill=TEXT,
                           font=("TkDefaultFont", 10, "bold"), tags=tags)
        chevron_x, chevron_y = x2 - 24, y + 29
        chevron = canvas.create_text(chevron_x + 4 * level, chevron_y, text="›", anchor="center",
                                     fill=mix(FAINT, ACCENT, level),
                                     font=("TkDefaultFont", 15, "bold"), tags=tags)
        self._row_parts[key] = {
            "bands": bands, "ring": ring, "tile": tile, "icon": icon_item,
            "icon_dark": primary, "icon_is_image": icon_image is not None, "primary": primary,
            "chevron": chevron, "chevron_xy": (chevron_x, chevron_y),
        }

    # -- interaction ------------------------------------------------------
    def _paint_row(self, key, level: float) -> None:
        self._row_levels[key] = level
        parts = self._row_parts.get(key)
        if not parts:
            return
        try:
            top, bottom = self._row_colors(level, parts["primary"])
            for item, t in parts["bands"]:
                self.canvas.itemconfigure(item, fill=mix(top, bottom, t))
            self.canvas.itemconfigure(parts["ring"],
                                      outline=mix(STROKE, ACCENT, 0.10 + 0.55 * level))
            if parts["tile"] is not None:
                self.canvas.itemconfigure(
                    parts["tile"],
                    fill=mix(CARD, ACCENT, 0.12 + 0.20 * level),
                    outline=mix(STROKE, ACCENT, 0.22 + 0.35 * level),
                )
            if not parts["icon_dark"] and not parts["icon_is_image"]:
                self.canvas.itemconfigure(parts["icon"],
                                          fill=mix(MUTED, TEXT, 0.35 + 0.65 * level))
            self.canvas.itemconfigure(parts["chevron"], fill=mix(FAINT, ACCENT, level))
            chevron_x, chevron_y = parts["chevron_xy"]
            self.canvas.coords(parts["chevron"], chevron_x + 4 * level, chevron_y)
        except tk.TclError:
            return

    def _hover(self, key: str, entered: bool) -> None:
        start = self._row_levels[key]
        target = 1.0 if entered else 0.0
        self.canvas.configure(cursor="hand2" if entered else "")
        tween(self, f"row-{key}", 6, 14, lambda t: self._paint_row(key, start + (target - start) * t))

    def _activate(self, key: str) -> None:
        if key == "configure":
            self.on_configure()
            return
        kind = "roblox" if key == "launch" else "studio"
        self._begin_launch(kind)

    def _begin_launch(self, kind: str) -> None:
        """Cover the launcher with the progress screen, then hand off to the app."""
        if self.loading is not None:
            return
        title = "Launching Roblox…" if kind == "roblox" else "Launching Roblox Studio…"
        self._loading = LoadingScreen(
            self,
            title=title,
            on_finish=lambda: self.on_launch(kind),
            on_close=self._loading_closed,
        )
        self._loading.place(x=0, y=0, relwidth=1, relheight=1)
        self._loading.lift()

    @property
    def loading(self) -> LoadingScreen | None:
        if self._loading is not None and self._loading.winfo_exists():
            return self._loading
        return None

    def _loading_closed(self, cancelled: bool) -> None:
        self._loading = None
        if cancelled:
            self._set_status("Launch cancelled", True)

    def set_status(self, message: str, ok: bool = True) -> None:
        """Let the app report launches (and failures) started from the overlay."""
        self._set_status(message, ok)

    def _set_status(self, message: str, ok: bool = True) -> None:
        self._status = message
        self._status_ok = ok
        if self._status_item is not None:
            self.canvas.itemconfigure(self._status_item, text=message, fill=MUTED if ok else "#f0a3b0")
        if self._status_dot is not None:
            self.canvas.itemconfigure(self._status_dot, fill=ACCENT if ok else DANGER)

    def _draw_link(self, key: str, glyph: str, label: str, meta: str,
                   x1: float, x2: float, y: float, url: str) -> None:
        """Community row: label on the left, destination on the right."""
        canvas = self.canvas
        tag = f"link-{key}"
        title = canvas.create_text(x1, y, text=f"{glyph}   {label}", anchor="w", fill=TEXT,
                                   font=("TkDefaultFont", 9, "bold"), tags=("ui", tag))
        meta_item = None
        if meta:
            meta_item = canvas.create_text(x2, y, text=meta, anchor="e", fill=FAINT,
                                           font=("TkDefaultFont", 8), tags=("ui", tag))
        self._link_items[key] = (title, meta_item)
        canvas.tag_bind(tag, "<Enter>", lambda _event, name=key: self._paint_link(name, True))
        canvas.tag_bind(tag, "<Leave>", lambda _event, name=key: self._paint_link(name, False))
        canvas.tag_bind(tag, "<Button-1>",
                        lambda _event, target=url, name=label: self._open_url(target, name))

    def _paint_link(self, key: str, hovered: bool) -> None:
        title, meta_item = self._link_items.get(key, (None, None))
        if title is None:
            return
        self.canvas.itemconfigure(title, fill=ACCENT if hovered else TEXT)
        if meta_item is not None:
            self.canvas.itemconfigure(meta_item, fill=ACCENT_SOFT if hovered else FAINT)
        self.canvas.configure(cursor="hand2" if hovered else "")

    def _paint_small_link(self, item: int, hovered: bool) -> None:
        self.canvas.itemconfigure(item, fill=ACCENT if hovered else MUTED)
        self.canvas.configure(cursor="hand2" if hovered else "")

    def _open_url(self, url: str, label: str) -> None:
        if not url:
            self._set_status(f"{label} link coming soon", True)
            return
        try:
            webbrowser.open(url)
        except Exception:
            self._set_status("Could not open the browser", False)

    def _paint_close(self, hovered: bool) -> None:
        if not hasattr(self, "_close_items"):
            return
        background, glyph = self._close_items
        self.canvas.itemconfigure(background, fill=CARD_HI if hovered else mix(CARD, INK, 0.25))
        self.canvas.itemconfigure(glyph, fill=TEXT if hovered else MUTED)
        self.canvas.configure(cursor="hand2" if hovered else "")

    def _open_docs(self) -> None:
        try:
            webbrowser.open("https://vinegarhq.org/Sober/")
        except Exception:
            self._set_status("Could not open the browser", False)

    def play_intro(self) -> None:
        """Fade the window and slide the card up into place."""
        tween(self, "intro", 10, 18, lambda t: self._shift(t))

    def _shift(self, t: float) -> None:
        target = 16.0 * (1.0 - t)
        self.canvas.move("ui", 0, target - self._ui_shift)
        self._ui_shift = target
