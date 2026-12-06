"""AquaStrap settings window: launcher shell, navigation, and configuration pages."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox
from pathlib import Path

from app_config import AppSettings
from catalog import FLAG_BY_NAME, FLAG_DEFINITIONS, SETTING_DEFINITIONS
from config_store import ConfigStore
from discord_rpc import DiscordPresence
from instance import QUIT, InstanceServer
from mod_browser import ModBrowserWindow
from launch import LauncherView, game_running, launch_place, launch_target
from mod_manager import ModError, ModStore
from models import SoberConfig
from music import MusicPlayer
from overlay import AquaOverlay, WatermarkOverlay, X11Hotkey, prewarm
from presets import PRESETS, preset_values
from session_info import read_session, remember, resolve, save_profile
from sober_fonts import FontOverlayError, apply_font, current_font
from sober_skybox import SkyboxOverlayError, apply_skybox, clear_skybox, current_skybox
from ui_widgets import Card, RoundedButton, Toggle
from theme import (
    ACCENT,
    ACCENT_DEEP,
    ACCENT_SOFT,
    APP_NAME,
    APP_TITLE,
    APP_VERSION,
    CARD,
    CARD_HI,
    DANGER,
    DISCORD_URL,
    FAINT,
    GITHUB_URL,
    INK,
    MUTED,
    SIDEBAR,
    STROKE,
    SURFACE,
    TEXT,
    OceanScene,
    load_icon,
    load_logo,
    mix,
    round_rect,
    tween,
)

BG = SURFACE
PANEL = CARD
PANEL_ALT = CARD_HI
BORDER = STROKE
ACCENT_HOVER = ACCENT_SOFT
OVERLAY = "#0a1829"

PAGE_INFO = {
    "home": ("Home", "Launch, tune, and manage your Sober setup."),
    "settings": ("Settings", "Core Sober application and performance options."),
    "flags": ("FastFlag Editor", "Search, add, edit, and remove allowlisted FastFlags."),
    "appearance": ("Appearance", "Rendering behaviour and Sober's window options."),
    "mods": ("Mods", "Client-side font and skybox replacements through Sober's asset overlay."),
    "presets": ("Presets", "Apply a curated hardware profile in one click."),
    "integrations": ("Integrations", "Discord, gamepad access, and session behaviour."),
    "discord": ("Discord Presence", "Show what you are doing in AquaStrap on Discord."),
    "about": ("About", "Version information and configuration paths."),
}

NAV = (
    ("section", "CORE"),
    ("home", "home", "Home"),
    ("settings", "settings", "Settings"),
    ("section", "CONFIGURATION"),
    ("flags", "flags", "FastFlags"),
    ("appearance", "appearance", "Appearance"),
    ("mods", "presets", "Mods"),
    ("presets", "presets", "Presets"),
    ("section", "FEATURES"),
    ("integrations", "integrations", "Integrations"),
    ("discord", "discord", "Discord"),
    ("section", "TOOLS"),
    ("about", "about", "About"),
)

GENERAL_SETTINGS = ("close_on_leave", "use_libsecret")
GRAPHICS_SETTINGS = ("use_opengl", "enable_gamemode")
APPEARANCE_SETTINGS = ("enable_hidpi", "enable_mobile_home_screen", "use_console_experience")
INTEGRATION_SETTINGS = (
    "discord_rpc_enabled",
    "discord_rpc_show_join_button",
    "server_location_indicator_enabled",
    "allow_gamepad_permission",
)


class NavItem(tk.Canvas):
    def __init__(self, master, icon: str, label: str, command):
        parent_bg = master.cget("bg")
        super().__init__(master, height=38, bg=parent_bg, highlightthickness=0, bd=0, cursor="hand2")
        self.icon = icon
        self._icon_idle = load_icon(icon, 18)
        self._icon_active = load_icon(icon, 18, "active")
        self.label = label
        self.command = command
        self.active = False
        self._hovered = False
        self._level = 0.0
        self.bind("<Configure>", lambda _event: self._draw())
        self.bind("<Button-1>", lambda _event: self.command())
        self.bind("<Enter>", lambda _event: self._set_hover(True))
        self.bind("<Leave>", lambda _event: self._set_hover(False))
        self.after(0, self._draw)

    def set_active(self, active: bool) -> None:
        self.active = active
        self._animate()

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        self.configure(cursor="hand2" if hovered else "")
        self._animate()

    def _target(self) -> float:
        if self._hovered:
            return 1.0
        return 0.6 if self.active else 0.0

    def _animate(self) -> None:
        start = self._level
        target = self._target()

        def step(t: float) -> None:
            self._level = start + (target - start) * t
            self._draw()

        tween(self, "state", 6, 16, step)

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width()
        if width <= 1:
            return
        level = self._level
        fill = mix(SIDEBAR, CARD_HI, level)
        if self.active:
            fill = mix(fill, ACCENT, 0.13)
        round_rect(self, 0, 2, width - 2, 36, 10, fill=fill, outline="")
        if self.active:
            round_rect(self, 0, 11, 4, 27, 2, fill=ACCENT, outline="")
        tone = mix(MUTED, TEXT, max(level, 0.55 if self.active else 0.0))
        icon = self._icon_active if (self.active or self._hovered) else self._icon_idle
        if icon is not None:
            self.create_image(19, 19, image=icon, anchor="center")
        else:
            self.create_text(18, 19, text="•", anchor="w", fill=tone, font=("TkDefaultFont", 11))
        self.create_text(40, 19, text=self.label, anchor="w", fill=tone,
                         font=("TkDefaultFont", 10, "bold" if self.active else "normal"))


class Toast(tk.Frame):
    """Small in-app notification that slides in above the settings pages."""

    def __init__(self, master, message: str, tone: str = ACCENT, duration: int = 3000):
        super().__init__(master, bg=CARD_HI, highlightbackground=mix(tone, STROKE, 0.35),
                         highlightthickness=1, bd=0)
        tk.Frame(self, bg=tone, width=4).pack(side="left", fill="y")
        body = tk.Frame(self, bg=CARD_HI, padx=13, pady=10)
        body.pack(side="left")
        tk.Label(body, text=message, bg=CARD_HI, fg=TEXT, font=("TkDefaultFont", 9),
                 wraplength=380, justify="left").pack(anchor="w")
        self.place(relx=1.0, rely=1.0, x=-18, y=28, anchor="se")
        self.lift()
        self.after(10, lambda: self._slide(28, -14, 170))
        self.after(duration, lambda: self._slide(-14, 28, 180, destroy=True))

    def _slide(self, start: int, end: int, duration: int, destroy: bool = False) -> None:
        steps = 9
        delay = max(12, duration // steps)

        def run(index: int = 1) -> None:
            try:
                if not self.winfo_exists():
                    return
                self.place_configure(y=round(start + (end - start) * (index / steps)))
                if index < steps:
                    self.after(delay, lambda: run(index + 1))
                elif destroy:
                    self.destroy()
            except tk.TclError:
                return

        run()


class SettingsView(tk.Frame):
    def __init__(self, master, store: ConfigStore, app):
        super().__init__(master, bg=INK)
        self.store = store
        self.app = app
        self.app_settings = app.app_settings
        self.config_model = SoberConfig()
        self.setting_vars: dict[str, tk.BooleanVar] = {}
        self.status_var = tk.StringVar(value="Ready")
        self.client_var = tk.StringVar(value=store.client)
        self.search_var = tk.StringVar()
        self.pages: dict[str, tk.Frame] = {}
        self.nav_items: dict[str, NavItem] = {}
        self.active_page = ""
        self.logo_small = load_logo(28)
        self.hero_logo = load_logo(150)
        self._panel_shapes: list[int] = []
        self._scene_job = None
        self._side_width = 236

        self.canvas = tk.Canvas(self, bg=INK, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.scene = OceanScene(self.canvas, dim=0.5, moon=(0.8, 0.2))
        self.sidebar = tk.Frame(self.canvas, bg=SIDEBAR)
        self.content = tk.Frame(self.canvas, bg=SURFACE)
        self._side_window = self.canvas.create_window(0, 0, window=self.sidebar, anchor="nw")
        self._content_window = self.canvas.create_window(0, 0, window=self.content, anchor="nw")

        self._build_sidebar()
        self._build_content()
        self._create_pages()
        self.canvas.bind("<Configure>", self._on_resize)
        self.bind("<Destroy>", self._on_destroy)
        self._load(True)
        self._show_page("home", animate=False)

    # -- shell ------------------------------------------------------------
    def _build_sidebar(self) -> None:
        brand = tk.Frame(self.sidebar, bg=SIDEBAR)
        brand.pack(fill="x", padx=16, pady=(18, 10))
        if self.logo_small is not None:
            tk.Label(brand, image=self.logo_small, bg=SIDEBAR).pack(side="left")
        else:
            tk.Label(brand, text="A", bg=ACCENT, fg=INK, width=2,
                     font=("TkDefaultFont", 14, "bold")).pack(side="left")
        names = tk.Frame(brand, bg=SIDEBAR)
        names.pack(side="left", padx=(10, 0))
        tk.Label(names, text=APP_NAME, bg=SIDEBAR, fg=TEXT,
                 font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        tk.Label(names, text=f"Version {APP_VERSION}", bg=SIDEBAR, fg=ACCENT,
                 font=("TkDefaultFont", 8, "bold")).pack(anchor="w")

        for entry in NAV:
            if entry[0] == "section":
                tk.Label(self.sidebar, text=entry[1], bg=SIDEBAR, fg=FAINT,
                         font=("TkDefaultFont", 8, "bold")).pack(anchor="w", padx=20, pady=(15, 5))
                continue
            key, icon, label = entry
            item = NavItem(self.sidebar, icon, label, lambda name=key: self._show_page(name))
            item.pack(fill="x", padx=12, pady=1)
            self.nav_items[key] = item

        tk.Frame(self.sidebar, bg=SIDEBAR).pack(fill="both", expand=True)
        footer = tk.Frame(self.sidebar, bg=SIDEBAR, padx=18, pady=14)
        footer.pack(fill="x")
        tk.Frame(footer, bg=STROKE, height=1).pack(fill="x", pady=(0, 12))
        tk.Label(footer, text="SOBER FOR LINUX", bg=SIDEBAR, fg=FAINT,
                 font=("TkDefaultFont", 8, "bold")).pack(anchor="w")
        tk.Label(footer, text="Local configuration manager", bg=SIDEBAR, fg=MUTED,
                 font=("TkDefaultFont", 8)).pack(anchor="w", pady=(2, 0))
        links = tk.Frame(footer, bg=SIDEBAR)
        links.pack(anchor="w", fill="x", pady=(10, 0))
        self._side_link(links, "Discord", DISCORD_URL)
        self._side_link(links, "GitHub", GITHUB_URL)

    def _build_content(self) -> None:
        header = tk.Frame(self.content, bg=SURFACE)
        header.pack(fill="x", padx=24, pady=(18, 14))
        left = tk.Frame(header, bg=SURFACE)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=f"{APP_NAME} / Version {APP_VERSION}", bg=SURFACE, fg=FAINT,
                 font=("TkDefaultFont", 7, "bold"), anchor="w").pack(anchor="w", pady=(0, 3))
        self.page_title = tk.Label(left, text="Home", bg=SURFACE, fg=TEXT,
                                   font=("TkDefaultFont", 20, "bold"), anchor="w")
        self.page_title.pack(anchor="w")
        self.page_subtitle = tk.Label(left, text="", bg=SURFACE, fg=MUTED,
                                      font=("TkDefaultFont", 9), anchor="w")
        self.page_subtitle.pack(anchor="w", pady=(3, 0))

        right = tk.Frame(header, bg=SURFACE)
        right.pack(side="right")
        self.client_menu = tk.OptionMenu(right, self.client_var, "Sober", "Mocktail",
                                         command=self._switch_client)
        self.client_menu.configure(
            bg=CARD_HI, fg=TEXT, activebackground=ACCENT_DEEP, activeforeground=TEXT,
            relief="flat", highlightthickness=0, bd=0, padx=10, pady=2,
            font=("TkDefaultFont", 9), anchor="w",
        )
        self.client_menu["menu"].configure(bg=CARD, fg=TEXT, activebackground=ACCENT_DEEP,
                                           activeforeground=TEXT, bd=0)
        self.client_menu.pack(side="right", pady=(3, 0))
        tk.Label(right, text="Client", bg=SURFACE, fg=MUTED,
                 font=("TkDefaultFont", 9)).pack(side="right", padx=(0, 8), pady=(3, 0))
        tk.Label(right, textvariable=self.status_var, bg=SURFACE, fg=FAINT,
                 font=("TkDefaultFont", 8)).pack(side="right", padx=(0, 20), pady=(3, 0))

        self.page_host = tk.Frame(self.content, bg=SURFACE)
        self.page_host.pack(fill="both", expand=True, padx=24, pady=(0, 18))

    def _on_resize(self, event) -> None:
        width, height = event.width, event.height
        if width < 360 or height < 360:
            return
        bezel, gap, inset = 16, 12, 10
        side_x1, side_y1 = bezel, bezel
        side_x2 = side_x1 + self._side_width
        side_y2 = height - bezel
        content_x1 = side_x2 + gap
        content_x2 = width - bezel

        for shape in self._panel_shapes:
            self.canvas.delete(shape)
        self._panel_shapes = [
            round_rect(self.canvas, side_x1, side_y1, side_x2, side_y2, 20,
                       fill=SIDEBAR, outline=STROKE, width=1),
            round_rect(self.canvas, content_x1, side_y1, content_x2, side_y2, 20,
                       fill=SURFACE, outline=STROKE, width=1),
        ]
        self.canvas.coords(self._side_window, side_x1 + inset, side_y1 + inset)
        self.canvas.itemconfigure(self._side_window,
                                  width=max(1, side_x2 - side_x1 - inset * 2),
                                  height=max(1, side_y2 - side_y1 - inset * 2))
        self.canvas.coords(self._content_window, content_x1 + inset, side_y1 + inset)
        self.canvas.itemconfigure(self._content_window,
                                  width=max(1, content_x2 - content_x1 - inset * 2),
                                  height=max(1, side_y2 - side_y1 - inset * 2))
        self.canvas.tag_raise(self._side_window)
        self.canvas.tag_raise(self._content_window)

        if self._scene_job is not None:
            try:
                self.after_cancel(self._scene_job)
            except tk.TclError:
                pass
        if not self.scene.width:
            self._paint_scene(width, height)
        else:
            self._scene_job = self.after(90, lambda: self._paint_scene(width, height))

    def _paint_scene(self, width: int, height: int) -> None:
        self._scene_job = None
        self.scene.paint(width, height)
        self.scene.start()
        self.canvas.tag_lower("scene")

    def _on_destroy(self, _event=None) -> None:
        self.scene.stop()
        if self._scene_job is not None:
            try:
                self.after_cancel(self._scene_job)
            except tk.TclError:
                pass
            self._scene_job = None

    # -- pages ------------------------------------------------------------
    def _create_pages(self) -> None:
        self.pages = {
            "home": self._home_page(),
            "settings": self._settings_page(),
            "flags": self._flags_page(),
            "appearance": self._appearance_page(),
            "mods": self._mods_page(),
            "presets": self._presets_page(),
            "integrations": self._integrations_page(),
            "discord": self._discord_page(),
            "about": self._about_page(),
        }

    def _page_frame(self) -> tk.Frame:
        return tk.Frame(self.page_host, bg=SURFACE)

    def show_page(self, key: str) -> None:
        self._show_page(key, animate=False)

    def _show_page(self, key: str, animate: bool = True) -> None:
        if key not in self.pages:
            return
        for page in self.pages.values():
            page.pack_forget()
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        self.active_page = key
        title, subtitle = PAGE_INFO.get(key, (key.title(), ""))
        self.page_title.configure(text=title)
        self.page_subtitle.configure(text=subtitle)
        self.app.set_presence_activity(f"Viewing {title}")
        for name, item in self.nav_items.items():
            item.set_active(name == key)
        if animate:
            def step(t: float) -> None:
                if page.winfo_manager():
                    page.pack_configure(padx=int(14 * (1 - t)))
            tween(self, "page", 6, 16, step)

    def _card(self, parent, title: str, subtitle: str = "") -> tk.Frame:
        card = Card(parent, radius=16)
        card.pack(fill="x", pady=(0, 12))
        head = tk.Frame(card.body, bg=CARD, padx=20, pady=16)
        head.pack(fill="x")
        tk.Label(head, text=title, bg=CARD, fg=TEXT,
                 font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        if subtitle:
            tk.Label(head, text=subtitle, bg=CARD, fg=MUTED,
                     font=("TkDefaultFont", 8)).pack(anchor="w", pady=(3, 0))
        tk.Frame(card.body, bg=STROKE, height=1).pack(fill="x", padx=20)
        return card.body

    def _row(self, parent, title: str, subtitle: str, key: str) -> None:
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x")
        inner = tk.Frame(row, bg=CARD, padx=20, pady=12)
        inner.pack(fill="x")
        text = tk.Frame(inner, bg=CARD)
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=title, bg=CARD, fg=TEXT,
                 font=("TkDefaultFont", 10)).pack(anchor="w")
        tk.Label(text, text=subtitle, bg=CARD, fg=MUTED, font=("TkDefaultFont", 8),
                 wraplength=560, justify="left").pack(anchor="w", pady=(2, 0))
        Toggle(inner, self.setting_vars[key]).pack(side="right", padx=(12, 0))
        tk.Frame(row, bg=STROKE, height=1).pack(fill="x", padx=20)

    def _setting_row(self, parent, key: str) -> None:
        title, subtitle = SETTING_DEFINITIONS[key]
        self.setting_vars.setdefault(key, tk.BooleanVar(value=False))
        self._row(parent, title, subtitle, key)

    def _action_bar(self, parent) -> None:
        bar = tk.Frame(parent, bg=SURFACE)
        bar.pack(fill="x", pady=(6, 0))
        self._button(bar, "Save & launch", self._save_and_launch, accent=True).pack(side="right")
        self._button(bar, "Save changes", self._save).pack(side="right", padx=(0, 8))
        self._button(bar, "Reload", lambda: self._load(False)).pack(side="right", padx=(0, 8))

    def _button(self, parent, text: str, command, accent: bool = False,
                danger: bool = False, soft: bool = False) -> RoundedButton:
        variant = "danger" if danger else "accent" if accent else "soft" if soft else "ghost"
        return RoundedButton(parent, text, command, variant)

    def _toast(self, message: str, tone: str = "info") -> None:
        previous = getattr(self, "_toast_widget", None)
        if previous is not None:
            try:
                previous.destroy()
            except tk.TclError:
                pass
        color = DANGER if tone == "error" else ACCENT
        toast = Toast(self.content, message, color, duration=4200 if tone == "error" else 3000)
        self._toast_widget = toast

    def _open_url(self, url: str, label: str) -> None:
        if not url:
            self._toast(f"{label} link is coming soon")
            return
        try:
            webbrowser.open(url)
        except Exception:
            self._toast("Could not open the browser", "error")

    def _text_link(self, parent, text: str, url: str, bg: str) -> tk.Label:
        label = tk.Label(parent, text=text, bg=bg, fg=ACCENT if url else FAINT,
                         cursor="hand2", font=("TkDefaultFont", 9, "bold"))
        label.bind("<Enter>", lambda _event: label.configure(fg=ACCENT_SOFT))
        label.bind("<Leave>", lambda _event: label.configure(fg=ACCENT if url else FAINT))
        label.bind("<Button-1>", lambda _event: self._open_url(url, text))
        return label

    def _side_link(self, parent, text: str, url: str) -> tk.Label:
        label = tk.Label(parent, text=text, bg=SIDEBAR, fg=MUTED, cursor="hand2",
                         font=("TkDefaultFont", 8, "bold"))
        label.pack(side="left", padx=(0, 14))
        label.bind("<Enter>", lambda _event: label.configure(fg=ACCENT))
        label.bind("<Leave>", lambda _event: label.configure(fg=MUTED))
        label.bind("<Button-1>", lambda _event: self._open_url(url, text))
        return label

    # -- home -------------------------------------------------------------
    def _home_page(self) -> tk.Frame:
        page = self._page_frame()
        hero = Card(page, radius=18)
        hero.pack(fill="x", pady=(0, 16))
        body = hero.body
        copy = tk.Frame(body, bg=CARD)
        copy.pack(side="left", fill="both", expand=True, padx=26, pady=24)
        tk.Label(copy, text="AQUASTRAP · CONTROL CENTRE", bg=CARD, fg=FAINT,
                 font=("TkDefaultFont", 7, "bold")).pack(anchor="w")
        tk.Label(copy, text="Less friction.\nMore play.", bg=CARD, fg=TEXT,
                 font=("TkDefaultFont", 24, "bold"), justify="left").pack(anchor="w", pady=(4, 0))
        tk.Label(
            copy,
            text="A local-first control center for Roblox on Linux. Tune Sober, manage "
                 "FastFlags, and apply hardware presets without editing JSON by hand.",
            bg=CARD, fg=MUTED, wraplength=460, justify="left",
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(8, 14))
        buttons = tk.Frame(copy, bg=CARD)
        buttons.pack(anchor="w")
        self._button(buttons, "Configure settings", lambda: self._show_page("settings"),
                     accent=True).pack(side="left")
        self._button(buttons, "Presets", lambda: self._show_page("presets"),
                     soft=True).pack(side="left", padx=(8, 0))
        self._button(buttons, "About", lambda: self._show_page("about")).pack(side="left", padx=(8, 0))

        community = tk.Frame(copy, bg=CARD)
        community.pack(anchor="w", pady=(14, 0))
        tk.Label(community, text="COMMUNITY", bg=CARD, fg=FAINT,
                 font=("TkDefaultFont", 7, "bold")).pack(side="left", padx=(0, 10))
        self._text_link(community, "Discord", DISCORD_URL, CARD).pack(side="left")
        tk.Label(community, text="·", bg=CARD, fg=FAINT).pack(side="left", padx=6)
        self._text_link(community, "GitHub", GITHUB_URL, CARD).pack(side="left")
        if self.hero_logo is not None:
            tk.Label(body, image=self.hero_logo, bg=CARD).pack(side="right", padx=(0, 32), pady=22)

        tk.Label(page, text="SHORTCUTS", bg=SURFACE, fg=FAINT,
                 font=("TkDefaultFont", 8, "bold")).pack(anchor="w", pady=(4, 8))
        grid = tk.Frame(page, bg=SURFACE)
        grid.pack(fill="both", expand=True)
        for column in range(3):
            grid.columnconfigure(column, weight=1, uniform="cards")
        grid.rowconfigure(0, weight=1)
        self._home_card(grid, 0, "FastFlag Editor", "Search, add, edit, and remove allowlisted flags.",
                        "Manage flags", lambda: self._show_page("flags"))
        self._home_card(grid, 1, "Presets", "Apply a low-end, balanced, or maximum graphics profile.",
                        "Browse presets", lambda: self._show_page("presets"))
        self._home_card(grid, 2, "Integrations", "Discord Rich Presence, gamepad access, and session behaviour.",
                        "Open", lambda: self._show_page("integrations"))
        return page

    def _home_card(self, parent, column: int, title: str, description: str, action: str, command) -> None:
        card = Card(parent, radius=16)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 0 if column == 2 else 10))
        inner = tk.Frame(card.body, bg=CARD)
        inner.pack(fill="both", expand=True, padx=18, pady=16)
        tk.Label(inner, text=title, bg=CARD, fg=TEXT,
                 font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        tk.Label(inner, text=description, bg=CARD, fg=MUTED, wraplength=200, justify="left",
                 font=("TkDefaultFont", 8)).pack(anchor="w", pady=(6, 12))
        tk.Frame(inner, bg=CARD).pack(fill="both", expand=True)
        self._button(inner, action, command, soft=True).pack(anchor="w")

    # -- settings ---------------------------------------------------------
    def _settings_page(self) -> tk.Frame:
        page = self._page_frame()
        card = self._card(page, "General", "How Sober opens, stores its session, and closes")
        for key in GENERAL_SETTINGS:
            self._setting_row(card, key)
        graphics = self._card(page, "Graphics", "Rendering backend and Linux system optimisations")
        for key in GRAPHICS_SETTINGS:
            self._setting_row(graphics, key)
        self._action_bar(page)
        return page

    def _appearance_page(self) -> tk.Frame:
        page = self._page_frame()
        display = self._card(page, "Display", "Options that affect the Sober window and experience")
        for key in APPEARANCE_SETTINGS:
            self._setting_row(display, key)
        self._action_bar(page)
        return page

    def _mods_page(self) -> tk.Frame:
        page = self._page_frame()
        browser_card = self._card(
            page,
            "GameBanana Mod Browser",
            "Search, download, and stage Roblox asset mods for Sober",
        )
        browser_body = tk.Frame(browser_card, bg=CARD)
        browser_body.pack(fill="x", padx=20, pady=(0, 16))
        tk.Label(
            browser_body,
            text="Browse GameBanana's Roblox hub. Installed mods are normalized for "
                 "Sober, kept in a local library, and applied to the asset overlay before "
                 "the next launch. Enable or reorder them in the browser.",
            bg=CARD, fg=MUTED, wraplength=640, justify="left",
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(0, 10))
        actions = tk.Frame(browser_body, bg=CARD)
        actions.pack(anchor="w")
        self._button(actions, "Browse GameBanana", self._open_mod_browser,
                     accent=True).pack(side="left")
        self._button(actions, "Manage / uninstall mods", self._open_mod_browser,
                     soft=True).pack(side="left", padx=(8, 0))

        font_card = self._card(
            page,
            "Sober font changer",
            "Replace Roblox's in-game font through Sober's asset overlay",
        )
        body = tk.Frame(font_card, bg=CARD)
        body.pack(fill="x", padx=20, pady=(0, 16))
        tk.Label(
            body,
            text="Pick a .ttf, .otf, or .ttc file. AquaStrap installs it into Sober's "
                 "asset overlay; restart Sober to see it. The Roblox APK and system "
                 "fonts are never modified.",
            bg=CARD, fg=MUTED, wraplength=640, justify="left",
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(0, 8))
        applied = current_font()
        self._font_status_var = tk.StringVar(
            value=f"Current: {applied}" if applied else "No custom font applied yet."
        )
        tk.Label(body, textvariable=self._font_status_var, bg=CARD, fg=FAINT,
                 font=("TkDefaultFont", 8)).pack(anchor="w", pady=(0, 10))
        self._button(body, "Add font", self._add_font, accent=True).pack(anchor="w")

        sky_card = self._card(
            page,
            "Skybox changer",
            "Replace Roblox's default sky through Sober's asset overlay",
        )
        body = tk.Frame(sky_card, bg=CARD)
        body.pack(fill="x", padx=20, pady=(0, 16))
        tk.Label(
            body,
            text="Pick a folder with six square faces named back, down, front, left, "
                 "right, and up. PNG, JPEG, WebP, and DDS faces are resized to "
                 "512x512 and converted to the KTX format Sober uses; existing "
                 "ETC1, DXT3, or DXT5 KTX/.tex faces are copied as they are. "
                 "Restart Sober to see the new sky. The Roblox APK is never modified.",
            bg=CARD, fg=MUTED, wraplength=640, justify="left",
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(0, 8))
        applied_sky = current_skybox()
        self._skybox_status_var = tk.StringVar(
            value=f"Current: {applied_sky}" if applied_sky else "Default Roblox sky."
        )
        tk.Label(body, textvariable=self._skybox_status_var, bg=CARD, fg=FAINT,
                 font=("TkDefaultFont", 8)).pack(anchor="w", pady=(0, 10))
        actions = tk.Frame(body, bg=CARD)
        actions.pack(anchor="w")
        self._button(actions, "Choose skybox folder", self._add_skybox, accent=True).pack(side="left")
        self._button(actions, "Restore default sky", self._clear_skybox).pack(side="left", padx=(8, 0))
        return page

    def _integrations_page(self) -> tk.Frame:
        page = self._page_frame()
        card = self._card(page, "Integrations", "Discord Rich Presence and controller access")
        for key in INTEGRATION_SETTINGS:
            self._setting_row(card, key)
        self._action_bar(page)
        return page

    # -- discord presence -------------------------------------------------
    def _discord_page(self) -> tk.Frame:
        page = self._page_frame()
        card = Card(page, radius=16)
        card.pack(fill="x", pady=(0, 12))
        head = tk.Frame(card.body, bg=CARD, padx=20, pady=16)
        head.pack(fill="x")
        tk.Label(head, text="AquaStrap Rich Presence", bg=CARD, fg=TEXT,
                 font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        tk.Label(head, text="Shows what you are doing in AquaStrap on your Discord profile. "
                            "This is separate from Sober's in-game presence.",
                 bg=CARD, fg=MUTED, font=("TkDefaultFont", 8),
                 wraplength=680, justify="left").pack(anchor="w", pady=(3, 0))
        tk.Frame(card.body, bg=STROKE, height=1).pack(fill="x", padx=20)

        body = tk.Frame(card.body, bg=CARD)
        body.pack(fill="x", padx=20, pady=16)
        status = tk.Frame(body, bg=CARD)
        status.pack(fill="x")
        self._presence_dot = tk.Label(status, text="●", bg=CARD, fg=FAINT,
                                      font=("TkDefaultFont", 10))
        self._presence_dot.pack(side="left")
        self._presence_status = tk.Label(status, text="", bg=CARD, fg=MUTED,
                                         font=("TkDefaultFont", 9))
        self._presence_status.pack(side="left", padx=(6, 0))


        toggle_row = tk.Frame(body, bg=CARD)
        toggle_row.pack(fill="x", pady=(14, 0))
        label_box = tk.Frame(toggle_row, bg=CARD)
        label_box.pack(side="left", fill="x", expand=True)
        tk.Label(label_box, text="Show AquaStrap in Discord", bg=CARD, fg=TEXT,
                 font=("TkDefaultFont", 10)).pack(anchor="w")
        tk.Label(label_box, text="Requires the Discord desktop app to be running.",
                 bg=CARD, fg=MUTED, font=("TkDefaultFont", 8)).pack(anchor="w", pady=(2, 0))
        self.presence_enabled_var = tk.BooleanVar(value=self.app_settings.discord_enabled)
        Toggle(toggle_row, self.presence_enabled_var, command=self._toggle_presence).pack(side="right")
        self._refresh_presence_status()
        self.after(1500, self._poll_presence)
        return page

    def _refresh_presence_status(self) -> None:
        if not hasattr(self, "_presence_status"):
            return
        settings = self.app.app_settings
        presence = self.app.presence
        if not settings.discord_enabled:
            text, tone = "Presence is off.", FAINT
        elif not settings.discord_app_id:
            text, tone = "Presence is not configured.", MUTED
        elif presence is None:
            text, tone = "Starting presence…", MUTED
        elif presence.connected:
            text, tone = "Connected · showing AquaStrap in Discord.", ACCENT
        elif presence.last_error:
            text, tone = f"Discord: {presence.last_error}", DANGER
        else:
            text, tone = "Waiting for the Discord desktop app…", MUTED
        self._presence_status.configure(text=text, fg=tone)
        self._presence_dot.configure(fg=tone)

    def _poll_presence(self) -> None:
        try:
            if not self.winfo_exists():
                return
            self._refresh_presence_status()
            self.after(1500, self._poll_presence)
        except tk.TclError:
            return

    def _toggle_presence(self) -> None:
        self.app_settings.discord_enabled = bool(self.presence_enabled_var.get())
        try:
            self.app_settings.save()
        except OSError as error:
            self._toast(f"Could not save Discord settings: {error}", "error")
        self.app.sync_presence()
        self._refresh_presence_status()

    def _presets_page(self) -> tk.Frame:
        page = self._page_frame()
        tk.Label(
            page, text="Presets replace the FastFlag section with a curated set of values.",
            bg=SURFACE, fg=MUTED, font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(0, 12))
        for name, values in PRESETS.items():
            card = Card(page, radius=16)
            card.pack(fill="x", pady=(0, 10))
            inner = tk.Frame(card.body, bg=CARD)
            inner.pack(fill="x", padx=20, pady=16)
            text = tk.Frame(inner, bg=CARD)
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=name, bg=CARD, fg=TEXT,
                     font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
            tk.Label(text, text=f"{len(values)} recommended FastFlags", bg=CARD, fg=MUTED,
                     font=("TkDefaultFont", 8)).pack(anchor="w", pady=(2, 0))
            self._button(inner, "Apply", lambda preset=name: self._apply_preset(preset),
                         accent=True).pack(side="right")
        return page

    # -- flags ------------------------------------------------------------
    def _flags_page(self) -> tk.Frame:
        page = self._page_frame()
        intro = tk.Frame(page, bg=SURFACE)
        intro.pack(fill="x", pady=(0, 10))
        tk.Label(intro, text="Changes are applied to the active client configuration.",
                 bg=SURFACE, fg=MUTED, font=("TkDefaultFont", 9)).pack(side="left")
        self._button(intro, "Paste JSON", self._paste_json, accent=True).pack(side="right", padx=(8, 0))
        self._button(intro, "Add manual", self._manual_flag).pack(side="right")
        self._button(intro, "Add flag", self._add_flag).pack(side="right", padx=(0, 8))

        toolbar_card = Card(page, radius=14, pad=13)
        toolbar_card.pack(fill="x", pady=(0, 10))
        toolbar = toolbar_card.body
        tk.Label(toolbar, text="Search", bg=CARD, fg=MUTED,
                 font=("TkDefaultFont", 9)).pack(side="left", padx=(2, 8))
        tk.Entry(toolbar, textvariable=self.search_var, bg=CARD_HI, fg=TEXT,
                 insertbackground=TEXT, relief="flat", width=28,
                 font=("TkDefaultFont", 9)).pack(side="left", ipady=5)
        self._button(toolbar, "Delete all", self._delete_all, danger=True).pack(side="right")
        self._button(toolbar, "Delete selected", self._delete_flag, danger=True).pack(side="right", padx=8)
        self._button(toolbar, "Edit selected", self._edit_selected).pack(side="right")

        table_card = Card(page, radius=14, pad=1)
        table_card.pack(fill="both", expand=True)
        table = table_card.body
        header = tk.Frame(table, bg=CARD_HI, padx=16, pady=9)
        header.pack(fill="x")
        for text, width in (("Name", 38), ("Category", 14), ("Value", 12), ("Description", 44)):
            tk.Label(header, text=text, width=width, anchor="w", bg=CARD_HI, fg=MUTED,
                     font=("TkDefaultFont", 8, "bold")).pack(side="left")
        self.flag_list = tk.Listbox(
            table, bg=CARD, fg=TEXT, selectbackground=ACCENT_DEEP, selectforeground=TEXT,
            relief="flat", highlightthickness=0, activestyle="none",
            font=("TkFixedFont", 9), height=14,
        )
        self.flag_list.pack(fill="both", expand=True, padx=10, pady=10)
        self.empty_flags_label = tk.Label(
            table, text="No FastFlags configured yet. Paste JSON or add one to get started.",
            bg=CARD, fg=MUTED, font=("TkDefaultFont", 10),
        )
        self.empty_flags_label.place(relx=0.5, rely=0.5, anchor="center")

        self.inline_panel = tk.Frame(page, bg=OVERLAY, highlightbackground=ACCENT,
                                     highlightthickness=1, padx=24, pady=20)
        self.inline_panel.place_forget()
        self.flag_list.bind("<Double-1>", lambda _event: self._edit_selected())
        self.search_var.trace_add("write", lambda *_: self._refresh_flags())
        return page

    def _show_inline_panel(self, mode: str) -> None:
        for child in self.inline_panel.winfo_children():
            child.destroy()
        self.inline_panel.place(relx=0.06, rely=0.06, relwidth=0.88, relheight=0.86)
        heading = {"paste": "Paste FastFlags JSON", "manual": "Add manual FastFlag",
                   "add": "Add FastFlag"}[mode]
        tk.Label(self.inline_panel, text=heading, bg=OVERLAY, fg=TEXT,
                 font=("TkDefaultFont", 14, "bold")).pack(anchor="w")
        tk.Label(self.inline_panel, text="Changes stay in AquaStrap until you press Save changes.",
                 bg=OVERLAY, fg=MUTED, font=("TkDefaultFont", 9)).pack(anchor="w", pady=(4, 14))
        if mode == "paste":
            editor = tk.Text(self.inline_panel, bg=CARD_HI, fg=TEXT, insertbackground=TEXT,
                             relief="flat", wrap="none", height=14, font=("TkFixedFont", 9))
            editor.pack(fill="both", expand=True)
            editor.insert("1.0", '{\n  "DFIntTextureQualityOverride": 2,\n  "FIntFRMMaxGrassDistance": 200\n}')
            actions = tk.Frame(self.inline_panel, bg=OVERLAY)
            actions.pack(fill="x", pady=(14, 0))
            self._button(actions, "Import FastFlags",
                         lambda: self._import_inline_json(editor), accent=True).pack(side="right")
            self._button(actions, "Cancel", self._hide_inline_panel).pack(side="right", padx=(0, 8))
            editor.focus_set()
        elif mode == "manual":
            fields = tk.Frame(self.inline_panel, bg=OVERLAY)
            fields.pack(fill="x", pady=(8, 0))
            tk.Label(fields, text="Flag name", bg=OVERLAY, fg=MUTED,
                     font=("TkDefaultFont", 9)).pack(anchor="w")
            name_entry = tk.Entry(fields, bg=CARD_HI, fg=TEXT, insertbackground=TEXT,
                                  relief="flat", font=("TkDefaultFont", 10))
            name_entry.pack(fill="x", pady=(4, 14), ipady=6)
            tk.Label(fields, text="JSON value", bg=OVERLAY, fg=MUTED,
                     font=("TkDefaultFont", 9)).pack(anchor="w")
            value_entry = tk.Entry(fields, bg=CARD_HI, fg=TEXT, insertbackground=TEXT,
                                   relief="flat", font=("TkDefaultFont", 10))
            value_entry.insert(0, "true")
            value_entry.pack(fill="x", pady=(4, 14), ipady=6)
            actions = tk.Frame(self.inline_panel, bg=OVERLAY)
            actions.pack(fill="x", pady=(8, 0))
            self._button(actions, "Add FastFlag",
                         lambda: self._import_inline_manual(name_entry, value_entry),
                         accent=True).pack(side="right")
            self._button(actions, "Cancel", self._hide_inline_panel).pack(side="right", padx=(0, 8))
            name_entry.focus_set()
        else:
            available = [item.name for item in FLAG_DEFINITIONS if item.name not in self.config_model.fflags]
            listbox = tk.Listbox(self.inline_panel, bg=CARD, fg=TEXT, selectbackground=ACCENT_DEEP,
                                 relief="flat", height=12, font=("TkFixedFont", 9))
            listbox.pack(fill="both", expand=True)
            for name in available:
                listbox.insert("end", name)
            actions = tk.Frame(self.inline_panel, bg=OVERLAY)
            actions.pack(fill="x", pady=(14, 0))
            self._button(actions, "Add selected",
                         lambda: self._import_inline_catalog(listbox), accent=True).pack(side="right")
            self._button(actions, "Cancel", self._hide_inline_panel).pack(side="right", padx=(0, 8))
            if available:
                listbox.selection_set(0)

    def _hide_inline_panel(self) -> None:
        self.inline_panel.place_forget()

    def _import_inline_json(self, editor) -> None:
        try:
            data = json.loads(editor.get("1.0", "end-1c"))
        except json.JSONDecodeError as error:
            self._toast(f"Invalid JSON: {error}", "error")
            return
        if not isinstance(data, dict):
            self._toast("The pasted JSON must be an object.", "error")
            return
        flags = data.get("fflags") if self.store.client == "Sober" and isinstance(data.get("fflags"), dict) else data
        if not isinstance(flags, dict):
            self._toast("The fflags property must be a JSON object.", "error")
            return
        self.config_model.fflags.update(flags)
        self._refresh_flags()
        self.status_var.set(f"Imported {len(flags)} FastFlags")
        self._hide_inline_panel()

    def _import_inline_manual(self, name_entry, value_entry) -> None:
        name = name_entry.get().strip()
        if not name:
            self._toast("Enter a FastFlag name.", "error")
            return
        try:
            value = json.loads(value_entry.get().strip())
        except json.JSONDecodeError as error:
            self._toast(f"Invalid JSON: {error}", "error")
            return
        self.config_model.fflags[name] = value
        self._refresh_flags()
        self._hide_inline_panel()

    def _import_inline_catalog(self, listbox) -> None:
        selected = listbox.curselection()
        if not selected:
            return
        self._hide_inline_panel()
        self._create_flag(listbox.get(selected[0]))

    # -- about ------------------------------------------------------------
    def _about_page(self) -> tk.Frame:
        page = self._page_frame()
        card = self._card(page, APP_TITLE, "Sober control center for Linux")
        body = tk.Frame(card, bg=CARD)
        body.pack(fill="x", padx=20, pady=(0, 18))
        if self.hero_logo is not None:
            tk.Label(body, image=self.hero_logo, bg=CARD).pack(side="right", padx=(20, 0))
        tk.Label(
            body,
            text="AquaStrap writes FastFlags into Sober's \"fflags\" object and leaves every "
                 "other property of the JSON as it was. A timestamped backup is kept before "
                 "an existing file is replaced. Close Sober before applying changes.",
            bg=CARD, fg=TEXT, wraplength=560, justify="left",
            font=("TkDefaultFont", 9),
        ).pack(anchor="w")
        tk.Label(body, text=str(self.store.path), bg=CARD, fg=MUTED,
                 font=("TkFixedFont", 8)).pack(anchor="w", pady=(12, 0))
        links = tk.Frame(body, bg=CARD)
        links.pack(anchor="w", pady=(14, 0))
        tk.Label(links, text="COMMUNITY", bg=CARD, fg=FAINT,
                 font=("TkDefaultFont", 7, "bold")).pack(side="left", padx=(0, 10))
        self._text_link(links, "Discord", DISCORD_URL, CARD).pack(side="left")
        tk.Label(links, text="·", bg=CARD, fg=FAINT).pack(side="left", padx=6)
        self._text_link(links, "GitHub", GITHUB_URL, CARD).pack(side="left")
        return page

    # -- actions ----------------------------------------------------------
    def _switch_client(self, client: str) -> None:
        try:
            self.store.switch_client(client)
            self._load(False)
            self.status_var.set(f"Loaded {client}")
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self._toast(f"Client switch failed: {error}", "error")

    def _load(self, silent: bool) -> None:
        try:
            self.config_model = self.store.load()
            self.client_var.set(self.store.client)
            for key, variable in self.setting_vars.items():
                variable.set(bool(self.config_model.settings.get(key, False)))
            self._refresh_flags()
            self.status_var.set(f"Loaded {self.store.client} configuration")
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self.status_var.set("Load failed")
            if not silent:
                self._toast(f"Configuration error: {error}", "error")

    def _save(self) -> bool:
        for key, variable in self.setting_vars.items():
            self.config_model.settings[key] = variable.get()
        try:
            path = self.store.save(self.config_model)
            self.status_var.set(f"Saved {path.name}")
            self._toast("Sober configuration saved. A backup was kept before replacing it.")
            return True
        except (OSError, TypeError, ValueError) as error:
            self._toast(f"Save failed: {error}", "error")
            return False

    def _save_and_launch(self) -> None:
        """Save changes, then start Roblox so the new configuration takes effect."""
        if not self._save():
            return
        ok, message = self.app.launch_game("roblox")
        self._toast(message, "info" if ok else "error")

    def _open_mod_browser(self) -> None:
        current = getattr(self, "_mod_browser", None)
        if current is not None:
            try:
                if current.winfo_exists():
                    current.lift()
                    current.focus_set()
                    return
            except tk.TclError:
                pass
        self._mod_browser = ModBrowserWindow(
            self,
            ModStore(),
            on_close=lambda: setattr(self, "_mod_browser", None),
        )

    def _add_font(self) -> None:
        source = filedialog.askopenfilename(
            title="Choose a Sober font",
            filetypes=(("Font files", "*.ttf *.otf *.ttc *.TTF *.OTF *.TTC"),
                       ("All files", "*.*")),
            parent=self.winfo_toplevel(),
        )
        if not source:
            return
        font_path = Path(source)
        try:
            apply_font(font_path)
        except FontOverlayError as error:
            self._toast(str(error), "error")
            return
        except OSError as error:
            self._toast(f"Could not install the font: {error}", "error")
            return
        self._font_status_var.set(f"Current: {font_path.name}")
        self.status_var.set(f"Sober font: {font_path.name}")
        self._toast("Font applied. Restart Sober to see it.")

    def _add_skybox(self) -> None:
        if getattr(self, "_skybox_busy", False):
            self._toast("A skybox is already being applied.")
            return
        folder = filedialog.askdirectory(
            title="Choose a skybox folder",
            parent=self.winfo_toplevel(),
        )
        if not folder:
            return
        folder_path = Path(folder)
        self._skybox_busy = True
        self._skybox_status_var.set("Applying skybox…")
        self.status_var.set("Converting skybox faces…")
        self._toast("Applying skybox…")

        def work() -> None:
            failure = None
            try:
                apply_skybox(folder_path)
            except (SkyboxOverlayError, OSError) as error:
                failure = str(error)
            except Exception as error:
                failure = f"Could not install the skybox: {error}"
            try:
                self.after(0, lambda: self._finish_skybox(folder_path, failure))
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _finish_skybox(self, folder_path: Path, failure: str | None) -> None:
        self._skybox_busy = False
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        if failure is not None:
            current = current_skybox()
            self._skybox_status_var.set(
                f"Current: {current}" if current else "Default Roblox sky."
            )
            self.status_var.set("Skybox apply failed")
            self._toast(failure, "error")
            return
        name = folder_path.name or str(folder_path)
        self._skybox_status_var.set(f"Current: {name}")
        self.status_var.set(f"Sober skybox: {name}")
        self._toast("Skybox applied. Restart Sober to see it.")

    def _clear_skybox(self) -> None:
        if getattr(self, "_skybox_busy", False):
            self._toast("Wait for the current skybox to finish applying.")
            return
        try:
            removed = clear_skybox()
        except (SkyboxOverlayError, OSError) as error:
            self._toast(f"Could not restore the skybox: {error}", "error")
            return
        self._skybox_status_var.set("Default Roblox sky.")
        self.status_var.set("Sober skybox restored")
        self._toast("Default skybox restored. Restart Sober." if removed
                    else "No custom skybox was installed.")

    def _delete_all(self) -> None:
        if not self.config_model.fflags:
            self._toast("There are no FastFlags to delete.")
            return
        if messagebox.askyesno("Delete all FastFlags",
                               "Remove every FastFlag from the current client configuration?",
                               parent=self.winfo_toplevel()):
            self.config_model.fflags.clear()
            self._refresh_flags()

    def _refresh_flags(self) -> None:
        if not hasattr(self, "flag_list"):
            return
        self.flag_list.delete(0, "end")
        query = self.search_var.get().lower().strip()
        for name, value in self.config_model.fflags.items():
            definition = FLAG_BY_NAME.get(name)
            category = definition.category if definition else "Manual"
            description = definition.description if definition else "Custom user flag"
            if query and query not in name.lower() and query not in category.lower() and query not in description.lower():
                continue
            display = str(value).lower() if isinstance(value, bool) else str(value)
            self.flag_list.insert("end", f"{name:<38} {category:<14} {display:<12} {description}")
        if self.flag_list.size() == 0:
            self.empty_flags_label.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.empty_flags_label.place_forget()

    def _selected_name(self) -> str | None:
        selection = self.flag_list.curselection()
        if not selection:
            return None
        return self.flag_list.get(selection[0]).split()[0]

    def _add_flag(self) -> None:
        self._show_inline_panel("add")

    def _create_flag(self, name: str) -> None:
        definition = FLAG_BY_NAME[name]
        initial = False if definition.value_type == "bool" else (
            definition.choices[0] if definition.choices else definition.minimum or 0
        )
        value = self._value_dialog(definition, initial)
        if value is not None:
            self.config_model.fflags[name] = value
            self._refresh_flags()

    def _edit_selected(self) -> None:
        name = self._selected_name()
        if not name:
            self._toast("Select a flag first.")
            return
        definition = FLAG_BY_NAME.get(name)
        if definition:
            value = self._value_dialog(definition, self.config_model.fflags[name])
        else:
            raw = self._text_dialog("Edit value", f"JSON value for {name}:",
                                    json.dumps(self.config_model.fflags[name]))
            try:
                value = json.loads(raw) if raw is not None else None
            except json.JSONDecodeError as error:
                self._toast(f"Invalid JSON: {error}", "error")
                return
        if value is not None:
            self.config_model.fflags[name] = value
            self._refresh_flags()

    def _delete_flag(self) -> None:
        name = self._selected_name()
        if name and messagebox.askyesno("Delete FastFlag", f"Remove {name} from the configuration?",
                                        parent=self.winfo_toplevel()):
            self.config_model.fflags.pop(name, None)
            self._refresh_flags()

    def _manual_flag(self) -> None:
        self._show_inline_panel("manual")

    def _paste_json(self) -> None:
        self._show_inline_panel("paste")

    def _value_dialog(self, definition, initial):
        if definition.value_type == "bool":
            return messagebox.askyesno(
                definition.name, f"{definition.description}\n\nEnable this flag?",
                default="yes" if initial else "no", parent=self.winfo_toplevel(),
            )
        raw = self._text_dialog(definition.name, f"{definition.description}\n\nValue:", str(initial))
        if raw is None:
            return None
        try:
            value = int(raw)
        except ValueError:
            self._toast("Enter a whole number.", "error")
            return None
        valid, error = definition.validate(value)
        if not valid:
            self._toast(error, "error")
            return None
        if definition.warning and not messagebox.askyesno(
            "Warning", definition.warning + "\n\nApply anyway?", parent=self.winfo_toplevel()
        ):
            return None
        return value

    def _text_dialog(self, title: str, prompt: str, initial: str) -> str | None:
        dialog = tk.Toplevel(self)
        dialog.title(title)
        dialog.configure(bg=INK)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()
        result = {"value": None}
        frame = tk.Frame(dialog, bg=INK, padx=20, pady=20)
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text=prompt, bg=INK, fg=TEXT, wraplength=460, justify="left",
                 font=("TkDefaultFont", 10)).pack(anchor="w")
        variable = tk.StringVar(value=initial)
        entry = tk.Entry(frame, textvariable=variable, bg=CARD_HI, fg=TEXT,
                         insertbackground=TEXT, relief="flat", width=54,
                         font=("TkDefaultFont", 10))
        entry.pack(fill="x", pady=14, ipady=6)
        entry.focus_set()

        def accept() -> None:
            result["value"] = variable.get()
            dialog.destroy()

        self._button(frame, "Apply", accept, accent=True).pack(anchor="e")
        dialog.bind("<Return>", lambda _event: accept())
        self.wait_window(dialog)
        return result["value"]

    def _apply_preset(self, name: str) -> None:
        if messagebox.askyesno("Apply preset", "Replace the current FastFlag section with this preset?",
                               parent=self.winfo_toplevel()):
            self.config_model.fflags = preset_values(name)
            self._refresh_flags()
            self._show_page("flags")
            self.status_var.set(f"Preset applied: {name}")


class SoberManagerApp(tk.Tk):
    def __init__(self, store: ConfigStore):
        super().__init__()
        self.store = store
        self.view: tk.Frame | None = None
        self.app_settings = AppSettings.load()
        self.music = MusicPlayer()
        self._music_job = None
        self.presence: DiscordPresence | None = None
        self.title(APP_TITLE)
        self.configure(bg=INK)
        self._fade_ok = True
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            self._fade_ok = False
        self.session_start: float | None = None
        self.overlay: AquaOverlay | None = None
        self.watermark: WatermarkOverlay | None = None
        self._watermark_job = None
        self._overlay_seen = 0.0
        self._background_job = None
        self._game_seen = False
        self.sync_presence()
        self.show_launcher()
        self.bind("<Escape>", self._on_escape)
        self.bind("<F8>", lambda _event: self.toggle_overlay())
        self._hotkey = X11Hotkey("F8", self.toggle_overlay)
        self._hotkey.start(self)
        self._escape_hotkey = X11Hotkey("Escape", self._escape_pressed)
        self._escape_hotkey.start(self)
        self._server = InstanceServer(self, self._handle_command)
        self._server.start()
        self.protocol("WM_DELETE_WINDOW", self.hide_to_background)
        self._watermark_job = self.after(1500, self._sync_watermark)
        # Warm the Dock's fonts once the launcher has settled, so F8 does not
        # pay for a font scan while the card is sliding in.
        self.after(900, lambda: prewarm(self))
        self._record_session()
        self._music_job = self.after(500, self._music_tick)

    def _record_session(self) -> None:
        """Remember the running experience so the F8 shelf builds history.

        The signed-in user is stored too, so the dock can show their avatar and
        name later when Sober is open but no experience is running.
        """
        def work() -> None:
            try:
                info = resolve(read_session())
            except Exception:
                return
            if info.place_id:
                try:
                    remember(info)
                except Exception:
                    pass
            try:
                save_profile(info)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def sync_presence(self) -> None:
        if self.presence is not None:
            self.presence.stop()
            self.presence = None
        settings = self.app_settings
        if settings.discord_enabled and settings.discord_app_id:
            self.presence = DiscordPresence(settings.discord_app_id, image_key=settings.discord_image_key)
            self.presence.start()
        self._announce_current()

    def set_presence_activity(self, state: str, details: str = "Managing Sober") -> None:
        if self.presence is not None:
            self.presence.update(details=details, state=state)

    def _announce_current(self) -> None:
        if isinstance(self.view, SettingsView):
            title = PAGE_INFO.get(self.view.active_page, ("Settings",))[0]
            self.set_presence_activity(f"Viewing {title}")
        elif isinstance(self.view, LauncherView):
            self.set_presence_activity("Ready to launch", details="Sober control center")

    def destroy(self) -> None:
        for watcher in (getattr(self, "_hotkey", None), getattr(self, "_escape_hotkey", None)):
            if watcher is not None:
                watcher.stop()
        for attribute in ("_watermark_job", "_background_job"):
            job = getattr(self, attribute, None)
            setattr(self, attribute, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        if getattr(self, "watermark", None) is not None:
            try:
                self.watermark.close()
            except tk.TclError:
                pass
            self.watermark = None
        self.close_overlay()
        server = getattr(self, "_server", None)
        if server is not None:
            server.stop()
        job, self._music_job = getattr(self, "_music_job", None), None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        music = getattr(self, "music", None)
        if music is not None:
            music.stop()
        if self.presence is not None:
            self.presence.stop()
            self.presence = None
        super().destroy()

    def _music_tick(self) -> None:
        """Advance finished tracks even while the Dock is closed."""
        self._music_job = None
        try:
            changed = self.music.poll()
        except Exception:
            changed = False
        if changed and self.overlay is not None and self.overlay.winfo_exists():
            try:
                self.overlay.sync_music()
            except tk.TclError:
                pass
        try:
            self._music_job = self.after(500, self._music_tick)
        except tk.TclError:
            self._music_job = None

    def _escape_pressed(self) -> None:
        """Global Esc: close the overlay without needing AquaStrap to have focus."""
        if self.overlay is not None and self.overlay.winfo_exists():
            self.close_overlay()

    def _on_escape(self, _event=None) -> None:
        if self.overlay is not None and self.overlay.winfo_exists():
            self.close_overlay()
            return
        if isinstance(self.view, LauncherView):
            loading = self.view.loading
            if loading is not None:
                loading.cancel()
                return
            self.hide_to_background()

    def hide_to_background(self) -> None:
        """Close the window but keep the Dock, hotkeys and music alive.

        A Tk process that exits cannot poll F8 or own a window over Sober, so
        closing AquaStrap's window hides it; launching AquaStrap again raises
        this same instance instead of starting a second copy.
        """
        try:
            self.withdraw()
        except tk.TclError:
            return
        self.set_presence_activity("Running in the background", details="Dock ready on F8")
        # A hidden copy exists to serve the session that is still open; once that
        # session ends it would be a Dock nobody can summon, so it stops itself.
        self._game_seen = self._game_seen or self._game_is_running()
        job, self._background_job = self._background_job, None
        if job is None:
            self._background_job = self.after(2000, self._watch_background)
        if not shutil.which("notify-send"):
            return
        try:
            subprocess.run(
                ["notify-send", "-a", APP_NAME, "-t", "4000",
                 "AquaStrap is still running",
                 "F8 opens the Dock over Sober. Launch AquaStrap again to reopen "
                 "this window, or run aquastrap --quit to exit."],
                capture_output=True, timeout=2,
            )
        except (OSError, subprocess.SubprocessError):
            pass

    def _game_is_running(self) -> bool:
        try:
            return bool(game_running())
        except Exception:
            return False

    def _overlay_open(self) -> bool:
        overlay = self.overlay
        if overlay is None:
            return False
        try:
            return bool(overlay.winfo_exists())
        except tk.TclError:
            return False

    def _watch_background(self) -> None:
        """Quit the hidden instance once the Sober session it waits for is gone."""
        self._background_job = None
        try:
            visible = bool(self.winfo_ismapped())
        except tk.TclError:
            return
        if visible:
            return
        if self._game_is_running():
            self._game_seen = True
        elif self._game_seen and not self._overlay_open():
            # The Dock says its own goodbye first when it happens to be open.
            self.destroy()
            return
        try:
            self._background_job = self.after(2000, self._watch_background)
        except tk.TclError:
            self._background_job = None

    def show_window(self) -> None:
        """Raise the window again after it was hidden in the background."""
        job, self._background_job = self._background_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except tk.TclError:
            return
        if self._fade_ok:
            try:
                self.attributes("-alpha", 1.0)
            except tk.TclError:
                self._fade_ok = False
        self._announce_current()

    def _handle_command(self, command: str) -> None:
        """Act on a request from a second launch, on the Tk thread."""
        if command == QUIT:
            self.destroy()
        else:
            self.show_window()

    def _center(self, width: int, height: int) -> None:
        self.update_idletasks()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _swap(self, view: tk.Frame) -> None:
        if self.view is not None:
            self.view.destroy()
        self.view = view
        view.pack(fill="both", expand=True)
        if not self._fade_ok:
            return
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            self._fade_ok = False
            return
        tween(self, "fade", 10, 20, lambda t: self.attributes("-alpha", min(1.0, t)))

    def show_launcher(self) -> None:
        self.title(APP_TITLE)
        self.resizable(False, False)
        self._center(LauncherView.WIDTH, LauncherView.HEIGHT)
        view = LauncherView(
            self,
            on_launch=self.launch_game,
            on_configure=lambda: self.show_settings("settings"),
            on_about=lambda: self.show_settings("about"),
            on_quit=self.destroy,
        )
        self._swap(view)
        self._announce_current()

    def show_settings(self, page: str = "home") -> None:
        self.close_overlay()
        self.resizable(True, True)
        self.minsize(1040, 700)
        self.title(f"{APP_TITLE} · Settings")
        self._center(1180, 780)
        view = SettingsView(self, self.store, self)
        self._swap(view)
        view.show_page(page)

    def launch_game(self, kind: str) -> tuple[bool, str]:
        """Start Sober or Studio and remember when this session began."""
        ok, message = launch_target(kind)
        if ok:
            self.session_start = time.time()
            name = "Roblox" if kind == "roblox" else "Roblox Studio"
            self.set_presence_activity(f"Playing {name}", details="AquaStrap overlay")
        if isinstance(self.view, LauncherView):
            self.view.set_status(message, ok)
        return ok, message

    def toggle_overlay(self) -> None:
        """Show the F8 Dock, but only while a Sober/Mocktail session is alive."""
        now = time.monotonic()
        if now - self._overlay_seen < 0.35:
            return
        self._overlay_seen = now
        if self.overlay is not None and self.overlay.winfo_exists():
            self.close_overlay()
            return
        if not game_running():
            if isinstance(self.view, LauncherView):
                self.view.set_status("The Dock is only available while Sober is running", False)
            return
        self.overlay = AquaOverlay(
            self,
            session_start=self.session_start,
            settings=self.app_settings,
            is_running=game_running,
            on_close=self._forget_overlay,
            on_watermark=self.refresh_watermark,
            on_join=self.join_place,
            music=self.music,
        )

    def _forget_overlay(self) -> None:
        self.overlay = None

    def join_place(self, place_id: int | None) -> tuple[bool, str]:
        """Join a recent experience picked from the overlay's shelf."""
        if place_id is None:
            return self.launch_game("roblox")
        ok, message = launch_place(place_id)
        if ok:
            self.session_start = time.time()
            self.set_presence_activity("Joining an experience", details="AquaStrap overlay")
        return ok, message

    def close_overlay(self) -> None:
        if self.overlay is not None and self.overlay.winfo_exists():
            self.overlay.close()

    def refresh_watermark(self) -> None:
        """Apply a watermark toggle immediately instead of waiting for the poll."""
        job, self._watermark_job = self._watermark_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._sync_watermark()

    def _sync_watermark(self) -> None:
        self._watermark_job = None
        try:
            wanted = bool(getattr(self.app_settings, "overlay_watermark", False)) and game_running()
        except Exception:
            wanted = False
        if wanted and (self.watermark is None or not self.watermark.winfo_exists()):
            try:
                self.watermark = WatermarkOverlay(self)
            except tk.TclError:
                self.watermark = None
        elif not wanted and self.watermark is not None:
            try:
                self.watermark.close()
            except tk.TclError:
                pass
            self.watermark = None
        try:
            self._watermark_job = self.after(2500, self._sync_watermark)
        except tk.TclError:
            self._watermark_job = None
