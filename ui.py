from __future__ import annotations

import json
import os
import shutil
from functools import partial
from pathlib import Path

from PIL import Image
from PySide6.QtCore import (
    QEvent,
    QEasingCurve,
    QRectF,
    QPropertyAnimation,
    QSignalBlocker,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPixmap,
    QDragEnterEvent,
    QDropEvent,
    QFontDatabase,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QWidget,
)
from app_config import AppSettings
from catalog import FLAG_BY_NAME, FLAG_DEFINITIONS, SETTING_DEFINITIONS
from config_store import ConfigStore
from discord_rpc import DiscordPresence
from launch import launch_target
from games import GamesPage, place_id as parse_place_id
from health import HealthWorker, InstallWorker, APP_NAMES
from loading import LoadingScreen, LaunchWorker
from models import SoberConfig
from presets import PRESETS, preset_values
from sober_fonts import FontOverlayError, apply_font, current_font
from theme import (
    APP_NAME,
    APP_VERSION,
    APP_ICON,
    BRAND_LOGO,
    GlassPanel,
    Theme,
    contrast_ink,
    icon,
)
from visual_settings import THEMES, VisualPreferences
from widgets import (
    Hero,
    SettingRow,
    Switch,
    Slider,
    TitleBar,
    Toast,
    button,
    column,
    divider,
    row,
    text,
    tool,
)

PAGES = {
    "home": ("Home", "", ""),
    "games": ("Games", "", ""),
    "settings": ("Client settings", "", ""),
    "flags": ("FastFlags", "", ""),
    "presets": ("Performance", "", ""),
    "integrations": ("Integrations", "", ""),
    "appearance": ("Appearance", "", ""),
    "discord": ("Discord", "", ""),
    "setup": ("Setup", "", ""),
    "about": ("About", "", ""),
}
NAV = (
    ("home", "home", "Home"),
    ("games", "play", "Games"),
    ("settings", "settings", "Client settings"),
    ("flags", "flags", "FastFlags"),
    ("presets", "presets", "Performance"),
    ("integrations", "integrations", "Integrations"),
    ("appearance", "appearance", "Appearance"),
    ("setup", "settings", "Setup"),
    ("about", "about", "About"),
)

SETTING_COPY = {
    "close_on_leave": ("Close on leave", "Close Sober when you leave a game."),
    "use_libsecret": (
        "Secure session storage",
        "Store your session with the Linux Secret Service.",
    ),
    "use_opengl": (
        "Use OpenGL",
        "Use OpenGL instead of the default Vulkan rendering backend.",
    ),
    "enable_gamemode": (
        "Linux GameMode",
        "Enable system performance optimisations while playing.",
    ),
    "enable_hidpi": (
        "High-DPI scaling",
        "Scale the client interface for high-density displays.",
    ),
    "enable_mobile_home_screen": (
        "Mobile home screen",
        "Use the mobile Roblox home experience.",
    ),
    "use_console_experience": (
        "Console experience",
        "Use the controller-friendly console interface.",
    ),
    "discord_rpc_enabled": (
        "In-game Rich Presence",
        "Share your current Roblox experience on Discord.",
    ),
    "discord_rpc_show_join_button": (
        "Show a join button",
        "Let friends join your game directly from Discord.",
    ),
    "server_location_indicator_enabled": (
        "Server location",
        "Show the server’s geographic location when joining.",
    ),
    "allow_gamepad_permission": (
        "Controller access",
        "Allow Sober to use connected gamepads.",
    ),
}


class SoberManagerApp(QMainWindow):
    def __init__(
        self, store: ConfigStore, app_settings=None, demo=False, startup_callback=None
    ):
        super().__init__()
        self.demo = demo
        self._startup_callback = startup_callback or (lambda value, message: None)
        self.launch_worker = None
        self.health_worker = None
        self.health_status = None
        self._launch_after_health = None
        self.install_worker = None
        self.install_dialog = None
        self._after_install = None
        self._closing = False
        self.launch_dialog = None
        self._demo_launch_timers = []
        self._pending_launch = None
        self._launch_start_timer = QTimer(self)
        self._launch_start_timer.setSingleShot(True)
        self._launch_start_timer.timeout.connect(self._dispatch_launch)
        self._startup_callback(40, "Preparing your visual preferences…")
        self.native_frame = os.environ.get("AQUASTRAP_NATIVE_FRAME", "").lower() in {
            "1",
            "true",
            "yes",
        }
        if not self.native_frame:
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.store = store
        self.app_settings = app_settings or AppSettings.load()
        self.prefs = VisualPreferences.from_dict(self.app_settings.ui)
        self.theme = Theme(self.prefs)
        self.config_model = SoberConfig()
        self.setting_switches = {}
        self.pages = {}
        self.nav_buttons = {}
        self.visual_controls = {}
        self.config_dirty = False
        self.visual_dirty = False
        self._loading = False
        self._current_page = ""
        self._transition = None
        self._fade_effect = None
        self._background_timer = QTimer(self)
        self._background_timer.setSingleShot(True)
        self._background_timer.timeout.connect(self._rebuild_background)
        self._visual_timer = QTimer(self)
        self._visual_timer.setSingleShot(True)
        self._visual_timer.timeout.connect(self._apply_visual)
        self.presence = None
        self.drag_glow = 0.0
        self._drag_timer = QTimer(self)
        self._drag_timer.setInterval(16)
        self._drag_timer.timeout.connect(self._drag_tick)
        self.setWindowTitle(APP_NAME + (" — Demo" if demo else ""))
        self.setWindowIcon(QIcon(str(APP_ICON)))
        self.setMinimumSize(760, 620)
        screen = QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            self.resize(
                min(1240, max(760, available.width() - 48)),
                min(860, max(620, available.height() - 48)),
            )
            self.move(available.center() - self.rect().center())
        else:
            self.resize(1240, 860)
        self.setAcceptDrops(True)

        self._startup_callback(48, "Building navigation and launcher controls…")
        self._build_shell()
        self._startup_callback(58, "Initializing settings and customization pages…")
        self._build_pages()
        self.theme.changed.connect(self._refresh_theme)
        self._startup_callback(70, "Applying your theme and artwork…")
        self.theme.apply()
        self._startup_callback(79, "Reading the client configuration…")
        self.load_config(silent=True)
        self.show_page("home", False)
        self._startup_callback(86, "Preparing wallpaper and frosted surfaces…")
        self._rebuild_background()
        self.hero.refresh_image()
        self._startup_callback(93, "Starting optional integrations…")
        self.sync_presence()
        self.presence_timer = QTimer(self)
        self.presence_timer.setInterval(1500)
        self.presence_timer.timeout.connect(self._refresh_presence)
        self.presence_timer.start()
        for sequence, callback in (
            ("Ctrl+S", self.save_config),
            ("Ctrl+F", self._focus_search),
            ("Ctrl+,", lambda: self.show_page("appearance")),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(callback)
        self._shortcuts_hint = "Ctrl+S save · Ctrl+F search · Ctrl+, appearance"
        if not self.demo:
            QTimer.singleShot(0, self.check_health)

    def _build_shell(self):
        self.root = QWidget()
        self.root.setObjectName("transparent")
        self.setCentralWidget(self.root)
        self.root.setMouseTracking(True)
        self.root.installEventFilter(self)
        root = column(self.root, (12, 0, 12, 12), 0)
        self.titlebar = TitleBar(self)
        self.titlebar.dragStarted.connect(self._drag_start)
        root.addWidget(self.titlebar)
        self.shell = row(spacing=12)
        root.addLayout(self.shell, 1)
        self.sidebar = GlassPanel(self.theme, opacity=92, radius=16)
        self.sidebar.setFixedWidth(218)
        side_scroll = QScrollArea(self.sidebar)
        side_scroll.setWidgetResizable(True)
        side_scroll.setFrameShape(QFrame.Shape.NoFrame)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side_body = QWidget()
        side_body.setObjectName("transparent")
        side_scroll.setWidget(side_body)
        column(self.sidebar, (0, 0, 0, 0), 0).addWidget(side_scroll)
        side = column(side_body, (10, 16, 10, 12), 3)
        brand = row(margins=(6, 0, 0, 17), spacing=10)
        self.brand_mark = QLabel()
        self.brand_mark.setFixedSize(38, 38)
        brand.addWidget(self.brand_mark)
        brand_copy = column(spacing=2)
        self.brand_title = text("AquaStrap", "section")
        self.brand_edition = text("version RIP", "eyebrow")
        brand_copy.addWidget(self.brand_title)
        brand_copy.addWidget(self.brand_edition)
        brand.addLayout(brand_copy)
        side.addLayout(brand)
        self.nav_labels = []
        for i, (key, name, value) in enumerate(NAV):
            nav = button(value, lambda checked=False, k=key: self.show_page(k), name)
            nav.setProperty("nav", True)
            nav.setCheckable(True)
            nav.setToolTip(value)
            nav.setAccessibleName(value)
            side.addWidget(nav)
            self.nav_buttons[key] = nav
        side.addStretch(1)
        self.side_status = text("", "small")
        self.side_status.hide()
        self.shell.addWidget(self.sidebar)
        self.content = QWidget()
        self.content.setObjectName("transparent")
        content = column(self.content, (8, 8, 5, 0), 14)
        top = row(spacing=10)
        self.crumb = text("", "eyebrow")
        self.crumb.hide()
        self.page_title = text("Home", "title")
        top.addWidget(self.page_title, 1)
        self.client_combo = QComboBox()
        self.client_combo.addItems(["Sober", "Mocktail"])
        self.client_combo.setAccessibleName("Active configuration client")
        self.client_combo.setMinimumWidth(125)
        self.client_combo.currentTextChanged.connect(self.switch_client)
        top.addWidget(self.client_combo)
        self.quick_theme = tool("appearance", "Quick theme switch", self._theme_menu)
        top.addWidget(self.quick_theme)
        content.addLayout(top)
        self.page_description = text("", "small")
        self.page_description.hide()
        self.edition = text("", "badge")
        self.edition.hide()
        self.stack = QStackedWidget()
        content.addWidget(self.stack, 1)
        self.shell.addWidget(self.content, 1)
        root.addSpacing(12)
        self.bottom = GlassPanel(self.theme, opacity=95, radius=12)
        bar = row(self.bottom, (16, 10, 12, 10), 10)
        status = column(spacing=3)
        self.status_label = text("Saved", "rowtitle")
        self.path_label = text(str(self.store.path), "small")
        self.path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        status.addWidget(self.status_label)
        self.path_label.hide()
        bar.addLayout(status, 1)
        self.reload_button = button("Reload", self.load_config, "reset", "ghost")
        self.save_button = button("Save", self.save_config, "save")
        self.play_button = button(
            "Save && play", self.save_and_launch, "play", "primary"
        )
        bar.addWidget(self.reload_button)
        bar.addWidget(self.save_button)
        bar.addWidget(self.play_button)
        self.resize_grip = QSizeGrip(self.bottom)
        self.resize_grip.setFixedSize(12, 20)
        self.resize_grip.setToolTip("Drag to resize")
        bar.addWidget(self.resize_grip)
        root.addWidget(self.bottom)
        self.toast = Toast(self.theme, self.root)

    def _page(self, key):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("transparent")
        layout = column(body, (0, 0, 8, 8), 20)
        scroll.setWidget(body)
        scroll.verticalScrollBar().valueChanged.connect(
            lambda _value: [panel.update() for panel in body.findChildren(GlassPanel)]
        )
        self.pages[key] = scroll
        self.stack.addWidget(scroll)
        return layout

    def _section(self, layout, title, subtitle="", eyebrow=""):
        frame = QWidget()
        frame.setObjectName("transparent")
        group = column(frame, spacing=9)
        group.addWidget(text(title, "section"))
        if subtitle:
            frame.setToolTip(subtitle)
        layout.addWidget(frame)
        return group

    def _setting(self, layout, key):
        title, description = SETTING_COPY.get(key, SETTING_DEFINITIONS[key])
        control = SettingRow(
            self.theme,
            title,
            description,
            False,
            lambda value, k=key: self._setting_changed(k, value),
        )
        layout.addWidget(control)
        self.setting_switches[key] = control.switch
        return control

    def _build_pages(self):
        self._home_page()
        self._games_page()
        self._setup_page()
        self._settings_page()
        self._flags_page()
        self._presets_page()
        self._integrations_page()
        self._appearance_page()
        self._discord_page()
        self._about_page()

    def _home_page(self):
        layout = self._page("home")
        self.setup_warning = GlassPanel(self.theme)
        warning = row(self.setup_warning, (18, 12, 18, 12), 14)
        self.setup_warning_text = text("Sober isn’t installed.", "rowtitle", True)
        warning.addWidget(self.setup_warning_text, 1)
        warning.addWidget(
            button(
                "Install Sober",
                lambda: self.install_client("roblox"),
                "plus",
                "primary",
            )
        )
        warning.addWidget(
            button("Setup", lambda: self.show_page("setup"), variant="ghost")
        )
        self.setup_warning.hide()
        layout.addWidget(self.setup_warning)
        self.hero = Hero(self.theme)
        self.hero.actions.addWidget(
            button("Play Sober", lambda: self.launch("roblox"), "play", "primary")
        )
        self.hero.actions.addWidget(
            button("Studio", lambda: self.launch("studio"), "external")
        )
        self.hero.actions.addWidget(
            button("Games", lambda: self.show_page("games"), "arrow")
        )
        self.hero.actions.addStretch()
        self.hero.wallpaperDragged.connect(self._wallpaper_drag)
        self.hero.wallpaperDragFinished.connect(
            lambda: self.notify("Background updated. Save it in Appearance.")
        )
        layout.addWidget(self.hero)
        shortcuts = row()
        for title, key, symbol in (
            ("FastFlags", "flags", "code"),
            ("Performance", "presets", "presets"),
            ("Appearance", "appearance", "appearance"),
        ):
            shortcuts.addWidget(
                button(title, lambda checked=False, k=key: self.show_page(k), symbol)
            )
        shortcuts.addStretch()
        layout.addLayout(shortcuts)
        layout.addStretch()

    def _games_page(self):
        self.games_page = GamesPage(
            self.theme, self.app_settings, self.join_game, self.notify, self.demo
        )
        self.pages["games"] = self.games_page
        self.stack.addWidget(self.games_page)

    def join_game(self, value):
        try:
            target = parse_place_id(value)
        except ValueError as error:
            self.notify(str(error), True)
            return
        self.launch("roblox", place_id=target)

    def _setup_page(self):
        layout = self._page("setup")
        self.setup_rows = {}
        for kind, name in (
            ("roblox", "Sober"),
            ("studio", "Roblox Studio via Vinegar"),
        ):
            panel = GlassPanel(self.theme)
            inside = row(panel, (20, 17, 20, 17), 14)
            copy = column(spacing=4)
            copy.addWidget(text(name, "section"))
            status = text("Not checked" if self.demo else "Checking…", "small", True)
            copy.addWidget(status)
            inside.addLayout(copy, 1)
            action = button(
                "Install",
                lambda checked=False, k=kind: self.install_client(k),
                "plus",
                "primary",
            )
            inside.addWidget(action)
            self.setup_rows[kind] = (status, action)
            layout.addWidget(panel)
        self.flatpak_status = text(
            "Demo · installation disabled" if self.demo else "Checking Flatpak…",
            "small",
            True,
        )
        layout.addWidget(self.flatpak_status)
        actions = row()
        actions.addWidget(button("Check again", self.check_health, "reset"))
        actions.addWidget(
            button("Flatpak setup", self.open_flatpak_help, "external", "ghost")
        )
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(
            text(
                "Installs use signed Flathub packages for your user. Client setup and sign-in happen inside Sober or Vinegar.",
                "small",
                True,
            )
        )
        layout.addStretch()

    def check_health(self):
        if self.demo or self._closing or self.health_worker is not None:
            return
        self.health_worker = HealthWorker(self)
        self.health_worker.resultReady.connect(self._health_checked)
        self.health_worker.finished.connect(self._release_health_worker)
        self.health_worker.start()

    def _health_checked(self, status):
        if self._closing:
            return
        self.health_status = status
        for item in (status.sober, status.studio):
            label, action = self.setup_rows[item.kind]
            label.setText("Installed" if item.installed else "Not installed")
            action.setText("Update / repair" if item.installed else "Install")
            action.setEnabled(not item.installed or item.route == "flatpak")
            if item.route == "native":
                action.setText("Native install")
                action.setToolTip("Update this installation with its package manager.")
        self.flatpak_status.setText(
            "Flatpak ready"
            if status.flatpak
            else "Flatpak is missing. Install it with your system package manager first."
        )
        self.setup_warning.setVisible(not status.sober.installed)
        self.setup_warning_text.setText(
            "Sober isn’t installed. Install it with Flatpak."
            if status.flatpak
            else "Sober and Flatpak are missing. Open Setup."
        )

        pending = self._launch_after_health
        self._launch_after_health = None
        if pending:
            QTimer.singleShot(0, lambda: self._start_launch(*pending))

    def _release_health_worker(self):
        worker = self.health_worker
        self.health_worker = None
        if worker is not None:
            worker.deleteLater()

    def open_flatpak_help(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl("https://flatpak.org/setup/"))

    def install_client(self, kind, after_launch=False, place_id=None):
        if self.demo:
            self.notify("Demo mode: installation is disabled.")
            return
        if self.install_worker is not None:
            return
        if not shutil.which("flatpak"):
            QMessageBox.information(
                self,
                "Flatpak is missing",
                "Install Flatpak first. On Parrot/Debian/Ubuntu:\n\nsudo apt install flatpak\n\nThen choose Check again. No administrator password is collected by AquaStrap.",
            )
            self.show_page("setup")
            return
        name = APP_NAMES[kind]
        if not self.ask(
            "Install " + name,
            "Install or update "
            + name
            + " from Flathub for your user? This can download large files. No client data will be deleted.",
        ):
            return
        self._after_install = (kind, place_id) if after_launch else None
        self._install_kind = kind
        if self.install_dialog is not None:
            self.install_dialog.deleteLater()
        self.install_dialog = LoadingScreen(
            self,
            "Installing " + name,
            "Downloading the signed Flathub package…",
            self.prefs.motion,
        )
        self.install_dialog.dismiss.setText("Cancel installation")
        self.install_dialog.dismiss.clicked.disconnect()
        self.install_dialog.dismiss.clicked.connect(self.cancel_install)
        self.install_dialog.dismiss.show()
        self.install_dialog.mode.setText("INSTALLATION")
        self.install_dialog.footer.setText("FLATHUB · USER INSTALLATION")
        if self.prefs.motion:
            self.install_dialog.bar.setRange(0, 0)
        self.install_dialog.finished.connect(self._continue_after_install)
        self.install_dialog.show()
        self.install_worker = InstallWorker(kind, self)
        self.install_worker.output.connect(
            lambda message: self.install_dialog.status.setText(message)
        )
        self.install_worker.resultReady.connect(self._install_completed)
        self.install_worker.finished.connect(self._release_install_worker)
        self.install_worker.start()

    def cancel_install(self):
        if self.install_worker is not None:
            self.install_worker.requestInterruption()
            self.install_dialog.dismiss.setEnabled(False)
            self.install_dialog.status.setText("Stopping installation…")

    def _install_completed(self, okay, message):
        if self._closing:
            return
        self.install_dialog.dismiss.clicked.disconnect()
        self.install_dialog.dismiss.clicked.connect(self.install_dialog.accept)
        self.install_dialog.dismiss.setEnabled(True)
        self.install_dialog.bar.setRange(0, 100)
        if okay:
            self.install_dialog.show_success(message)
            self.install_dialog.heading.setText("Installation complete")
            self.install_dialog.status.setText("Ready to launch")
            if self.health_status is not None:
                from dataclasses import replace
                from health import ClientStatus

                field = "sober" if self._install_kind == "roblox" else "studio"
                self.health_status = replace(
                    self.health_status,
                    **{field: ClientStatus(self._install_kind, True, "flatpak")},
                )
            self.check_health()
        else:
            self._after_install = None
            self.install_dialog.show_failure("Installation failed", message)

    def _release_install_worker(self):
        worker = self.install_worker
        self.install_worker = None
        if worker is not None:
            worker.deleteLater()

    def _continue_after_install(self, result):
        pending = self._after_install
        self._after_install = None
        if pending and not self._closing:
            kind, target = pending
            self.launch(kind, place_id=target)

    def _settings_page(self):
        layout = self._page("settings")
        for title, subtitle, eyebrow, keys in (
            (
                "Everyday behaviour",
                "How the client stores a session and closes.",
                "01 / GENERAL",
                ("close_on_leave", "use_libsecret"),
            ),
            (
                "Under the hood",
                "Rendering and Linux performance.",
                "02 / GRAPHICS",
                ("use_opengl", "enable_gamemode"),
            ),
            (
                "Client experience",
                "These change Sober, not AquaStrap’s interface.",
                "03 / DISPLAY",
                ("enable_hidpi", "enable_mobile_home_screen", "use_console_experience"),
            ),
        ):
            section = self._section(layout, title, subtitle, eyebrow)
            for key in keys:
                self._setting(section, key)
        layout.addStretch()

    def _integrations_page(self):
        layout = self._page("integrations")
        section = self._section(
            layout,
            "Game activity",
            "Sober’s presence is separate from AquaStrap’s app presence.",
            "01 / DISCORD",
        )
        for key in ("discord_rpc_enabled", "discord_rpc_show_join_button"):
            self._setting(section, key)
        section = self._section(
            layout,
            "Connected play",
            "A few useful extras. Nothing you don’t need.",
            "02 / EXPERIENCE",
        )
        for key in ("server_location_indicator_enabled", "allow_gamepad_permission"):
            self._setting(section, key)
        layout.addWidget(
            button(
                "AquaStrap presence",
                lambda: self.show_page("discord"),
                "discord",
                "ghost",
            )
        )
        layout.addStretch()

    def _flags_page(self):

        page = QWidget()
        page.setObjectName("transparent")
        layout = column(page, spacing=12)
        self.pages["flags"] = page
        self.stack.addWidget(page)
        toolbar = row()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search flags, categories, descriptions…")
        self.search.setAccessibleName("Search FastFlags")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self.refresh_flags)
        toolbar.addWidget(self.search, 1)
        toolbar.addWidget(button("Add flag", self.add_catalog, "plus"))
        toolbar.addWidget(button("Paste JSON", self.paste_json, "code", "primary"))
        layout.addLayout(toolbar)
        actions = row()
        self.flag_count = text("0 FLAGS", "small")
        actions.addWidget(self.flag_count)
        actions.addStretch()
        actions.addWidget(button("Manual", self.add_manual, variant="ghost"))
        actions.addWidget(button("Edit", self.edit_selected, variant="ghost"))
        actions.addWidget(button("Delete", self.delete_selected, variant="ghost"))
        actions.addWidget(button("Delete all", self.delete_all, variant="danger"))
        layout.addLayout(actions)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Flag", "Value", "Category", "Description"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setColumnWidth(0, 310)
        self.table.setColumnWidth(1, 105)
        self.table.setColumnWidth(2, 120)
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.table.horizontalHeader().setMinimumSectionSize(100)
        self.table.setAccessibleName("Configured FastFlags")
        self.table.cellDoubleClicked.connect(lambda r, c: self.edit_selected())
        layout.addWidget(self.table, 1)
        self.empty_flags = text(
            "No FastFlags yet. Add one or paste your JSON.", "muted", True
        )
        layout.addWidget(self.empty_flags)
        note = text(
            "Custom flags are not automatically verified against Sober’s current allowlist. Save only values you understand.",
            "small",
            True,
        )
        layout.addWidget(note)
        for sequence, callback in (
            ("Delete", self.delete_selected),
            ("Return", self.edit_selected),
        ):
            shortcut = QShortcut(QKeySequence(sequence), self.table)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(callback)

    def refresh_flags(self, *_):
        if not hasattr(self, "table"):
            return
        selected = self.selected_flag()
        query = self.search.text().lower().strip()
        flags = []
        for name, value in self.config_model.fflags.items():
            definition = FLAG_BY_NAME.get(name)
            category = definition.category if definition else "Manual"
            description = definition.description if definition else "Custom user flag"
            if query and not any(
                query in x.lower() for x in (name, category, description)
            ):
                continue
            flags.append(
                (name, json.dumps(value, ensure_ascii=False), category, description)
            )
        self.table.setRowCount(len(flags))
        for r, values in enumerate(flags):
            for c, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if c == 1:
                    item.setForeground(QColor(self.prefs.accent))
                self.table.setItem(r, c, item)
            if values[0] == selected:
                self.table.selectRow(r)
        self.flag_count.setText(f"{len(flags)} FLAG{'S' if len(flags) != 1 else ''}")
        self.empty_flags.setText(
            "No matching flags. Try another search."
            if query
            else "No FastFlags yet. Add one or paste your JSON."
        )
        self.empty_flags.setVisible(not flags)

    def selected_flag(self):
        r = self.table.currentRow() if hasattr(self, "table") else -1
        item = self.table.item(r, 0) if r >= 0 else None
        return item.text() if item else None

    def _dialog(self, title, description="", size=(620, 420)):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(*size)
        layout = column(dialog, (25, 24, 25, 22), 15)
        layout.addWidget(text(title, "section", True))
        if description:
            layout.addWidget(text(description, "muted", True))
        return dialog, layout

    def _dialog_actions(self, dialog, layout, submit="Apply"):
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Save
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(submit)
        buttons.button(QDialogButtonBox.StandardButton.Save).setProperty(
            "variant", "primary"
        )
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return buttons

    def paste_json(self):
        dialog, layout = self._dialog(
            "Import FastFlags JSON",
            "Accepts a flag object or a Sober object containing fflags. Changes are staged until you save.",
            (720, 530),
        )
        editor = QPlainTextEdit()
        editor.setPlaceholderText('{\n  "DFIntTextureQualityOverride": 2\n}')
        editor.setAccessibleName("FastFlags JSON")
        layout.addWidget(editor, 1)
        error = text("", "small", True)
        error.setStyleSheet("color:#FFADB7;")
        layout.addWidget(error)
        buttons = self._dialog_actions(dialog, layout, "Import flags")

        def submit():
            try:
                self.import_flags_text(editor.toPlainText())
            except ValueError as exc:
                error.setText(str(exc))
                return
            dialog.accept()
            self.notify("Flags imported. Review the result, then save.")

        buttons.accepted.connect(submit)
        dialog.exec()

    def import_flags_text(self, raw):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSON: {error}") from error
        if not isinstance(data, dict):
            raise ValueError("The JSON must be an object.")
        flags = (
            data["fflags"]
            if self.store.client == "Sober" and "fflags" in data
            else data
        )
        if not isinstance(flags, dict):
            raise ValueError("The fflags property must be an object.")
        if any(not name.strip() for name in flags):
            raise ValueError("Flag names cannot be empty.")
        self.config_model.fflags.update(flags)
        self.mark_config_dirty()
        self.refresh_flags()

    def add_catalog(self):
        available = [
            d for d in FLAG_DEFINITIONS if d.name not in self.config_model.fflags
        ]
        if not available:
            self.notify("All catalog flags are already added.")
            return
        dialog, layout = self._dialog(
            "Add a catalog flag",
            "Choose a known flag. You’ll review its value next.",
            (680, 300),
        )
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        combo.addItems([d.name for d in available])
        combo.setAccessibleName("Flag name")
        layout.addWidget(combo)
        detail = text(available[0].description, "small", True)
        layout.addWidget(detail)
        combo.currentTextChanged.connect(
            lambda name: detail.setText(
                FLAG_BY_NAME[name].description
                if name in FLAG_BY_NAME
                else "Choose a catalog entry."
            )
        )
        buttons = self._dialog_actions(dialog, layout, "Continue")
        buttons.accepted.connect(
            lambda: (
                dialog.accept()
                if combo.currentText() in {d.name for d in available}
                else None
            )
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            definition = FLAG_BY_NAME[combo.currentText()]
            initial = (
                False
                if definition.value_type == "bool"
                else definition.choices[0]
                if definition.choices
                else definition.minimum or 0
            )
            self._flag_editor(definition.name, initial, definition)

    def add_manual(self):
        self._flag_editor("", True, None, new=True)

    def edit_selected(self):
        name = self.selected_flag()
        if not name:
            self.notify("Select a flag first.")
            return
        self._flag_editor(name, self.config_model.fflags[name], FLAG_BY_NAME.get(name))

    def _flag_editor(self, name, value, definition, new=False):
        dialog, layout = self._dialog(
            "Add manual FastFlag" if new else "Edit FastFlag",
            definition.description
            if definition
            else "Use a JSON value: true, false, a number, string, object, array, or null.",
            (650, 360),
        )
        name_field = QLineEdit(name)
        name_field.setReadOnly(not new)
        name_field.setPlaceholderText("Flag name")
        name_field.setAccessibleName("Flag name")
        layout.addWidget(name_field)
        if definition and definition.value_type == "bool":
            field = QCheckBox("Enable this flag")
            field.setChecked(bool(value))
            layout.addWidget(field)
        else:
            field = QLineEdit(json.dumps(value, ensure_ascii=False))
            field.setAccessibleName("JSON flag value")
            layout.addWidget(field)
        error = text("", "small", True)
        error.setStyleSheet("color:#FFADB7;")
        layout.addWidget(error)
        buttons = self._dialog_actions(dialog, layout, "Stage change")

        def submit():
            chosen = name_field.text().strip()
            if not chosen:
                error.setText("Enter a flag name.")
                return
            try:
                result = (
                    field.isChecked()
                    if isinstance(field, QCheckBox)
                    else json.loads(field.text())
                )
            except json.JSONDecodeError as exc:
                error.setText(f"Invalid JSON value: {exc}")
                return
            check = definition or FLAG_BY_NAME.get(chosen)
            if check:
                valid, reason = check.validate(result)
                if not valid:
                    error.setText(reason)
                    return
                if check.warning and not self.ask(
                    "Review this flag", check.warning + "\n\nApply anyway?", dialog
                ):
                    return
            if (
                new
                and chosen in self.config_model.fflags
                and not self.ask("Replace flag", f"Replace {chosen}?", dialog)
            ):
                return
            self.config_model.fflags[chosen] = result
            self.mark_config_dirty()
            self.refresh_flags()
            dialog.accept()

        buttons.accepted.connect(submit)
        dialog.exec()

    def delete_selected(self):
        name = self.selected_flag()
        if not name:
            self.notify("Select a flag first.")
            return
        if self.ask(
            "Delete FastFlag", f"Remove {name}? This is not written until you save."
        ):
            self.config_model.fflags.pop(name, None)
            self.mark_config_dirty()
            self.refresh_flags()

    def delete_all(self):
        if not self.config_model.fflags:
            self.notify("No flags to delete.")
            return
        if self.ask(
            "Delete all flags",
            "Remove every configured FastFlag? This is not written until you save.",
        ):
            self.config_model.fflags.clear()
            self.mark_config_dirty()
            self.refresh_flags()

    def _presets_page(self):
        layout = self._page("presets")
        layout.addWidget(
            text(
                "Profiles replace the FastFlag section, not your other settings. Review the flags before saving.",
                "muted",
                True,
            )
        )
        descriptions = [
            "Reduce visual load. Prioritise a steadier session.",
            "A measured mix of quality and performance.",
            "Push detail further. Best suited to capable hardware.",
        ]
        for i, (name, values) in enumerate(PRESETS.items()):
            panel = GlassPanel(self.theme)
            inside = column(panel, (24, 22, 24, 22), 12)
            top = row()
            top.addWidget(text(f"PROFILE / 0{i + 1}", "eyebrow"))
            top.addStretch()
            if i == 1:
                top.addWidget(text("BALANCED", "badge"))
            inside.addLayout(top)
            inside.addWidget(text(name, "section"))
            inside.addWidget(text(descriptions[i], "muted", True))
            bottom = row()
            bottom.addWidget(text(f"{len(values)} curated FastFlags", "small"))
            bottom.addStretch()
            bottom.addWidget(
                button(
                    "Use this profile",
                    lambda checked=False, n=name: self.apply_preset(n),
                    "arrow",
                    "primary" if i == 1 else "",
                )
            )
            inside.addLayout(bottom)
            layout.addWidget(panel)
        layout.addStretch()

    def apply_preset(self, name):
        if self.ask(
            "Apply performance profile",
            f"Replace your current FastFlags with {name}? You can review before saving.",
        ):
            self.config_model.fflags = preset_values(name)
            self.mark_config_dirty()
            self.refresh_flags()
            self.show_page("flags")
            self.notify("Profile staged. Review the flags, then save.")

    def _appearance_page(self):
        layout = self._page("appearance")
        panel = GlassPanel(self.theme)
        top = row(panel, (20, 17, 20, 17), 12)
        info = column(spacing=4)
        info.addWidget(text("A look that’s only yours.", "section"))
        info.addWidget(
            text(
                "Preview changes live. Save your look separately from Sober settings.",
                "small",
                True,
            )
        )
        top.addLayout(info, 1)
        top.addWidget(button("Save look", self.save_look, "save", "primary"))
        layout.addWidget(panel)
        section = self._section(layout, "Choose your atmosphere", eyebrow="01 / THEMES")
        grid = QGridLayout()
        grid.setSpacing(10)
        self.theme_buttons = {}
        for i, (name, (_, surface, accent)) in enumerate(THEMES.items()):
            tile = button(
                name, lambda checked=False, n=name: self.choose_theme(n), "spark"
            )
            tile.setCheckable(True)
            tile.setMinimumHeight(55)
            tile.setIcon(icon("spark", accent))
            tile.setProperty("keepIconColor", True)
            self.theme_buttons[name] = tile
            grid.addWidget(tile, i // 2, i % 2)
        section.addLayout(grid)
        colors = GlassPanel(self.theme)
        color_layout = column(colors, (18, 16, 18, 16), 12)
        self.accent_button = button("", lambda: self.pick_color("accent"), "appearance")
        self.background_button = button(
            "", lambda: self.pick_color("background"), "appearance"
        )
        color_row = row()
        color_row.addWidget(self.accent_button, 1)
        color_row.addWidget(self.background_button, 1)
        color_layout.addLayout(color_row)
        section.addWidget(colors)
        section = self._section(
            layout,
            "Your backdrop",
            "Use a local image, or drop one anywhere in the window. Drag the Home artwork to reframe.",
            "02 / WALLPAPER",
        )
        image_panel = GlassPanel(self.theme)
        image_box = column(image_panel, (18, 17, 18, 17), 12)
        self.wallpaper_label = text("Built-in version RIP artwork", "small", True)
        image_box.addWidget(self.wallpaper_label)
        image_actions = row()
        image_actions.addWidget(button("Choose image", self.choose_wallpaper, "image"))
        image_actions.addWidget(
            button("Use built-in", self.reset_wallpaper, "reset", "ghost")
        )
        image_actions.addStretch()
        image_box.addLayout(image_actions)
        section.addWidget(image_panel)
        self._visual_switch(
            section,
            "wallpaper_enabled",
            "Show wallpaper",
            "Keep your image visible behind the interface.",
        )
        self._visual_slider(section, "wallpaper_dim", "Background dimming", 20, 95, "%")
        self._visual_slider(section, "wallpaper_x", "Horizontal position", 0, 100, "%")
        self._visual_slider(section, "wallpaper_y", "Vertical position", 0, 100, "%")
        section = self._section(
            layout,
            "The material details",
            "Glass samples and blurs your in-app wallpaper. It does not expose your desktop.",
            "03 / SURFACES",
        )
        self._visual_slider(section, "glass_opacity", "Glass opacity", 50, 98, "%")
        self._visual_slider(section, "blur", "Frosted blur", 0, 48, " px")
        self._visual_slider(section, "radius", "Corner radius", 4, 28, " px")
        self._visual_slider(section, "ui_scale", "Interface scale", 85, 125, "%")
        font_panel = GlassPanel(self.theme)
        font_row = row(font_panel, (18, 13, 18, 13), 14)
        font_row.addWidget(text("Interface font", "rowtitle"), 1)
        fonts = QComboBox()
        families = QFontDatabase.families()
        preferred = [
            n
            for n in (
                "DejaVu Sans",
                "Noto Sans",
                "Liberation Sans",
                "Lato",
                "Ubuntu",
                "Cantarell",
            )
            if n in families
        ]
        if self.prefs.font not in preferred:
            preferred.insert(0, self.prefs.font)
        fonts.addItems(preferred or [QApplication.font().family()])
        fonts.setCurrentText(self.prefs.font)
        fonts.setAccessibleName("Interface font")
        fonts.currentTextChanged.connect(lambda value: self.set_visual("font", value))
        self.visual_controls["font"] = fonts
        font_row.addWidget(fonts)
        section.addWidget(font_panel)
        self._visual_switch(
            section,
            "compact",
            "Compact density",
            "Fit more settings into the same space.",
        )
        section = self._section(
            layout, "Motion with intention", eyebrow="04 / INTERACTION"
        )
        self._visual_switch(
            section,
            "animations",
            "Interface animations",
            "Smooth page entrances and spring-loaded switches.",
        )
        self._visual_switch(
            section,
            "parallax",
            "Pointer parallax",
            "A subtle depth shift in the Home artwork.",
        )
        self._visual_switch(
            section,
            "drag_effects",
            "Drag interactions",
            "Drag the Home artwork to position it; glow feedback when moving the window.",
        )
        self._visual_switch(
            section,
            "reduce_motion",
            "Reduce motion",
            "Disable decorative motion while keeping controls and wallpaper positioning usable.",
        )
        section = self._section(
            layout, "Take your look with you", eyebrow="05 / PORTABILITY"
        )
        actions = row()
        actions.addWidget(button("Export theme", self.export_theme, "external"))
        actions.addWidget(button("Import theme", self.import_theme, "folder"))
        actions.addWidget(button("Reset appearance", self.reset_look, "reset", "ghost"))
        actions.addStretch()
        section.addLayout(actions)
        section = self._section(
            layout,
            "In-game typography",
            "This installs a font into Sober’s asset overlay. It does not change your desktop or the Roblox APK.",
            "06 / SOBER FONT",
        )
        font = GlassPanel(self.theme)
        box = column(font, (19, 18, 19, 18), 10)
        box.addWidget(text("Aa  /  0123456789", "title"))
        applied = current_font()
        self.font_status = text(
            f"Current: {applied}" if applied else "Using the default game font.",
            "small",
            True,
        )
        box.addWidget(self.font_status)
        box.addWidget(button("Choose game font", self.add_game_font, "plus"))
        section.addWidget(font)
        layout.addStretch()
        self._sync_visual_controls()

    def _visual_switch(self, layout, key, title, desc):
        control = SettingRow(
            self.theme,
            title,
            desc,
            getattr(self.prefs, key),
            lambda value, k=key: self.set_visual(k, value),
        )
        self.visual_controls[key] = control.switch
        layout.addWidget(control)

    def _visual_slider(self, layout, key, title, low, high, suffix=""):
        panel = GlassPanel(self.theme)
        box = column(panel, (18, 13, 18, 13), 10)
        top = row()
        top.addWidget(text(title, "rowtitle"), 1)
        number = QSpinBox()
        number.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        number.setRange(low, high)
        number.setSuffix(suffix)
        number.setValue(getattr(self.prefs, key))
        number.setAccessibleName(title)
        number.setFixedWidth(96)
        top.addWidget(number)
        box.addLayout(top)
        slider = Slider(self.theme)
        slider.setRange(low, high)
        slider.setValue(getattr(self.prefs, key))
        slider.setAccessibleName(title)
        slider.valueChanged.connect(number.setValue)
        number.valueChanged.connect(slider.setValue)
        slider.valueChanged.connect(lambda value, k=key: self.set_visual(k, value))
        box.addWidget(slider)
        layout.addWidget(panel)
        self.visual_controls[key] = (slider, number)

    def set_visual(self, key, value):
        if getattr(self.prefs, key) == value:
            return
        setattr(self.prefs, key, value)
        self.visual_dirty = True
        self._update_status()
        self._visual_timer.start(100)

    def _apply_visual(self):
        self.theme.prefs = self.prefs
        self._rebuild_background()
        self.theme.apply()
        self.hero.refresh_image()
        self._sync_visual_controls()

    def _sync_visual_controls(self):
        for key, control in self.visual_controls.items():
            value = getattr(self.prefs, key)
            if isinstance(control, tuple):
                for part in control:
                    with QSignalBlocker(part):
                        part.setValue(value)
            elif isinstance(control, Switch):
                with QSignalBlocker(control):
                    control.setChecked(value)
                control.position = float(value)
                control.update()
            elif isinstance(control, QComboBox):
                with QSignalBlocker(control):
                    if control.findText(value) < 0:
                        control.addItem(value)
                    control.setCurrentText(value)
        for name, control in self.theme_buttons.items():
            control.setChecked(name == self.prefs.theme)
        self.accent_button.setText(f"Accent  {self.prefs.accent.upper()}")
        self.accent_button.setIcon(icon("appearance", self.prefs.accent))
        self.accent_button.setProperty("keepIconColor", True)
        self.background_button.setText(f"Base  {self.prefs.background.upper()}")
        self.wallpaper_label.setText(
            self.prefs.wallpaper or "Built-in version RIP artwork"
        )

    def choose_theme(self, name):
        self.prefs.set_theme(name)
        self.visual_dirty = True
        self._update_status()
        self._apply_visual()

    def _theme_menu(self):
        menu = QMenu(self)
        for name in THEMES:
            action = menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(name == self.prefs.theme)
            action.triggered.connect(lambda checked=False, n=name: self.choose_theme(n))
        menu.addSeparator()
        menu.addAction("More appearance settings", lambda: self.show_page("appearance"))
        menu.exec(self.quick_theme.mapToGlobal(self.quick_theme.rect().bottomLeft()))

    def pick_color(self, key):
        color = QColorDialog.getColor(
            QColor(getattr(self.prefs, key)), self, "Choose " + key
        )
        if color.isValid():
            self.set_visual(key, color.name())

    def choose_wallpaper(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Choose a wallpaper", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if filename:
            self.set_wallpaper(filename)

    def set_wallpaper(self, filename):
        try:
            path = Path(filename).expanduser().resolve()
            if not path.is_file():
                raise ValueError("Choose a local image file.")
            with Image.open(path) as source:
                if source.width * source.height > 40_000_000:
                    raise ValueError("Choose an image smaller than 40 megapixels.")
                source.verify()
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.notify(f"Cannot use this wallpaper: {error}", True)
            return False
        self.prefs.wallpaper = str(path)
        self.prefs.wallpaper_enabled = True
        self.theme._wallpaper_key = None
        self.visual_dirty = True
        self._update_status()
        self._apply_visual()
        self.notify("Wallpaper updated. Save your look in Appearance.")
        return True

    def reset_wallpaper(self):
        self.prefs.wallpaper_dim = VisualPreferences().wallpaper_dim
        self.prefs.wallpaper = ""
        self.prefs.wallpaper_enabled = True
        self.prefs.wallpaper_x = 50
        self.prefs.wallpaper_y = 50
        self.visual_dirty = True
        self._update_status()
        self._apply_visual()

    def _wallpaper_drag(self, x, y):
        self.prefs.wallpaper_x = x
        self.prefs.wallpaper_y = y
        self.visual_dirty = True
        self._update_status()
        self.hero.update()
        self._background_timer.start(120)
        self._sync_visual_controls()

    def save_look(self, quiet=False):
        previous = self.app_settings.ui
        self.app_settings.ui = self.prefs.to_dict()
        try:
            self.app_settings.save()
        except OSError as error:
            self.app_settings.ui = previous
            self.notify(f"Could not save appearance: {error}", True)
            return False
        self.visual_dirty = False
        self._update_status()
        if not quiet:
            self.notify("Your look is saved. Welcome to your version RIP.")
        return True

    def export_theme(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export appearance", "aquastrap-version-r.json", "JSON (*.json)"
        )
        if not filename:
            return
        try:
            Path(filename).write_text(
                json.dumps(
                    {
                        "format": "aquastrap-appearance-v1",
                        "appearance": self.prefs.to_dict(),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
        except OSError as error:
            self.notify(f"Export failed: {error}", True)
            return
        self.notify("Theme exported. Wallpaper files are not embedded.")

    def import_theme(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import appearance", "", "JSON (*.json)"
        )
        if not filename:
            return
        try:
            if Path(filename).stat().st_size > 128_000:
                raise ValueError("Theme file is too large.")
            data = json.loads(Path(filename).read_text(encoding="utf-8"))
            if (
                not isinstance(data, dict)
                or data.get("format") != "aquastrap-appearance-v1"
                or not isinstance(data.get("appearance"), dict)
            ):
                raise ValueError("Not an AquaStrap appearance file.")
            prefs = VisualPreferences.from_dict(data["appearance"])
            if prefs.wallpaper and not Path(prefs.wallpaper).is_file():
                prefs.wallpaper = ""
        except (OSError, ValueError) as error:
            self.notify(f"Import failed: {error}", True)
            return
        self.prefs = prefs
        self.visual_dirty = True
        self._update_status()
        self._apply_visual()
        self.notify("Theme imported. Preview it, then save your look.")

    def reset_look(self):
        if self.ask(
            "Reset appearance",
            "Restore the default red-black version RIP look? Sober settings will not change.",
        ):
            self.prefs = VisualPreferences()
            self.visual_dirty = True
            self._update_status()
            self._apply_visual()

    def add_game_font(self):
        if self.demo:
            self.notify("Demo mode: game font installation is disabled.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a game font",
            "",
            "Fonts (*.ttf *.otf *.ttc *.TTF *.OTF *.TTC)",
        )
        if not filename:
            return
        try:
            apply_font(Path(filename))
        except (OSError, FontOverlayError) as error:
            self.notify(str(error), True)
            return
        self.font_status.setText("Current: " + Path(filename).name)
        self.notify("Game font applied. Restart Sober to see it.")

    def _discord_page(self):
        layout = self._page("discord")
        section = self._section(
            layout,
            "AquaStrap on your profile",
            "This shows your AquaStrap activity, not your current Roblox game.",
            "APP PRESENCE",
        )
        panel = GlassPanel(self.theme)
        inside = column(panel, (20, 20, 20, 20), 12)
        self.presence_status = text("Starting…", "muted", True)
        inside.addWidget(self.presence_status)
        section.addWidget(panel)
        self.presence_switch = SettingRow(
            self.theme,
            "Show AquaStrap in Discord",
            "Requires Discord desktop. Changes apply immediately.",
            self.app_settings.discord_enabled,
            self.toggle_presence,
        )
        section.addWidget(self.presence_switch)
        layout.addWidget(
            button(
                "Configure in-game presence",
                lambda: self.show_page("integrations"),
                "arrow",
            )
        )
        layout.addStretch()

    def sync_presence(self):
        if self.presence is not None:
            self.presence.stop()
            self.presence = None
        prefs = self.app_settings
        if prefs.discord_enabled and prefs.discord_app_id and not self.demo:
            self.presence = DiscordPresence(
                prefs.discord_app_id, image_key=prefs.discord_image_key
            )
            self.presence.start()
        self._announce_presence()
        self._refresh_presence()

    def _announce_presence(self):
        if self.presence:
            self.presence.update(
                details="AquaStrap version RIP",
                state="Viewing " + PAGES.get(self._current_page, ("Home",))[0],
            )

    def _refresh_presence(self):
        if self.demo:
            status = "Demo mode · Discord connection disabled."
        elif not self.app_settings.discord_enabled:
            status = "Presence is off."
        elif not self.app_settings.discord_app_id:
            status = "Presence is not configured."
        elif self.presence and self.presence.connected:
            status = "Connected · sharing your AquaStrap activity."
        elif self.presence and self.presence.last_error:
            status = "Discord: " + self.presence.last_error
        else:
            status = "Waiting for the Discord desktop app…"
        self.presence_status.setText(status)

    def toggle_presence(self, checked):
        previous = self.app_settings.discord_enabled
        self.app_settings.discord_enabled = checked
        try:
            self.app_settings.save()
        except OSError as error:
            self.app_settings.discord_enabled = previous
            with QSignalBlocker(self.presence_switch.switch):
                self.presence_switch.switch.setChecked(previous)
            self.presence_switch.switch.position = float(previous)
            self.presence_switch.switch.update()
            self.notify(f"Could not save presence settings: {error}", True)
            return
        self.sync_presence()

    def _about_page(self):
        layout = self._page("about")
        section = self._section(
            layout,
            APP_NAME,
            "Release " + APP_VERSION + " · Native Linux desktop interface",
            "THE RED EDITION",
        )
        panel = GlassPanel(self.theme)
        inside = column(panel, (24, 23, 24, 23), 15)
        inside.addWidget(text("Personal by design.\nLocal by default.", "title", True))
        inside.addWidget(
            text(
                "Configure Sober, curate your FastFlags, and make this space your own. The original configuration, backup, font overlay and launcher services remain behind the new interface.",
                "muted",
                True,
            )
        )
        inside.addWidget(divider())
        inside.addWidget(text("ACTIVE CONFIGURATION", "eyebrow"))
        self.about_path = QLineEdit(str(self.store.path))
        self.about_path.setReadOnly(True)
        self.about_path.setAccessibleName("Active configuration path")
        inside.addWidget(self.about_path)
        inside.addWidget(
            button(
                "Copy path",
                lambda: QApplication.clipboard().setText(str(self.store.path)),
                "folder",
            )
        )
        section.addWidget(panel)
        layout.addWidget(
            text(
                "Wallpaper-backed glass works without a desktop blur extension. Custom themes and appearance live in AquaStrap’s preferences, separate from Sober’s JSON.",
                "small",
                True,
            )
        )
        layout.addWidget(
            text(
                "Keyboard: Ctrl+S save · Ctrl+F FastFlag search · Ctrl+, appearance. Tab and Space navigate controls.",
                "small",
                True,
            )
        )
        layout.addStretch()

    def _setting_changed(self, key, value):
        if self._loading:
            return
        self.config_model.settings[key] = value
        self.mark_config_dirty()

    def mark_config_dirty(self):
        self.config_dirty = True
        self._update_status()

    def _update_status(self):
        pending = []
        if self.config_dirty:
            pending.append("Unsaved settings")
        if self.visual_dirty:
            pending.append("Unsaved appearance")
        self.status_label.setText(
            ("Demo · " if self.demo else "")
            + (" · ".join(pending) if pending else "Saved")
        )
        self.path_label.setText(str(self.store.path))
        self.path_label.setToolTip(str(self.store.path))
        self.path_label.setMaximumWidth(440 if self.width() > 1050 else 210)

    def ask(self, title, message, parent=None):
        return (
            QMessageBox.question(
                parent or self,
                title,
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def _discard_client(self):
        return not self.config_dirty or self.ask(
            "Unsaved client changes",
            "Discard your unsaved client configuration changes?",
        )

    def load_config(self, checked=False, silent=False):
        if not silent and not self._discard_client():
            return False
        try:
            model = self.store.load()
        except (OSError, ValueError) as error:
            self.notify(f"Configuration load failed: {error}", True)
            return False
        self._apply_model(model)
        if not silent:
            self.notify("Configuration reloaded.")
        return True

    def _apply_model(self, model):
        self._loading = True
        self.config_model = model
        for key, control in self.setting_switches.items():
            with QSignalBlocker(control):
                control.setChecked(bool(model.settings.get(key, False)))
            control.position = float(control.isChecked())
            control.update()
        with QSignalBlocker(self.client_combo):
            self.client_combo.setCurrentText(self.store.client)
        self.config_dirty = False
        self.refresh_flags()
        self._update_status()
        self.about_path.setText(str(self.store.path))
        self._loading = False

    def save_config(self, checked=False, quiet=False):
        try:
            path = self.store.save(self.config_model)
        except (OSError, TypeError, ValueError) as error:
            self.notify(f"Save failed: {error}", True)
            return False
        self.config_dirty = False
        self._update_status()
        if not quiet:
            self.notify(
                f"{self.store.client} configuration saved. Existing files are backed up automatically."
            )
        return True

    def switch_client(self, client):
        if self._loading or client == self.store.client:
            return
        previous_client, previous_path = self.store.client, self.store.path
        if not self._discard_client():
            with QSignalBlocker(self.client_combo):
                self.client_combo.setCurrentText(previous_client)
            return
        try:
            self.store.switch_client(client)
            model = self.store.load()
        except (OSError, ValueError) as error:
            self.store.client, self.store.path = previous_client, previous_path
            with QSignalBlocker(self.client_combo):
                self.client_combo.setCurrentText(previous_client)
            self.notify(f"Client switch failed: {error}", True)
            return
        self._apply_model(model)
        self.notify(f"Loaded {client} configuration.")

    def save_and_launch(self):
        if self.store.client != "Sober":
            self.notify("Switch to Sober before using Save & launch Sober.", True)
            return
        self._start_launch("roblox", save_first=True)

    def launch(self, kind, check_dirty=True, place_id=None):
        if not self.demo and self.health_status is not None:
            status = (
                self.health_status.sober
                if kind == "roblox"
                else self.health_status.studio
            )
            if not status.installed:
                self.install_client(kind, after_launch=True, place_id=place_id)
                return
        save_first = False
        if not self.demo and check_dirty and self.config_dirty:
            result = QMessageBox.question(
                self,
                "Unsaved client changes",
                "Save client changes before launching?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if result == QMessageBox.StandardButton.Cancel:
                return
            save_first = result == QMessageBox.StandardButton.Save
        self._start_launch(kind, save_first, place_id)

    def _start_launch(self, kind, save_first=False, place_id=None):
        if not self.demo and kind in APP_NAMES:
            if self.health_status is None:
                self._launch_after_health = (kind, save_first, place_id)
                self.check_health()
                return
            status = (
                self.health_status.sober
                if kind == "roblox"
                else self.health_status.studio
            )
            if not status.installed:
                self.install_client(kind, after_launch=True, place_id=place_id)
                return
        if self.launch_worker is not None or self._launch_start_timer.isActive():
            if self.launch_dialog:
                self.launch_dialog.raise_()
            return
        if self.launch_dialog is not None:
            self.launch_dialog.accept()
            self.launch_dialog.deleteLater()
        for timer in self._demo_launch_timers:
            timer.stop()
            timer.deleteLater()
        self._demo_launch_timers.clear()
        name = "Sober" if kind == "roblox" else "Roblox Studio"
        self.launch_dialog = LoadingScreen(
            self,
            title="Starting " + name,
            detail="Preparing the launcher handoff. Game loading is handled by the client.",
            motion=self.prefs.motion,
        )
        self.launch_dialog.bar.setAccessibleName("Client launch stages")
        self.launch_dialog.mode.setText(
            "DEMO PREVIEW" if self.demo else "CLIENT STARTUP"
        )
        self.launch_dialog.footer.setText(
            "DEMO · NO CLIENT WILL BE STARTED"
            if self.demo
            else "LAUNCHER PROGRESS · NOT GAME LOADING"
        )
        self.launch_dialog.show()
        if self.demo:
            self.launch_dialog.set_stage(
                10,
                "Simulating client startup…",
                "Demo preview only. No process or game will be launched.",
            )
            for delay, value, message in (
                (260, 35, "Preview: locate the installed client"),
                (560, 70, "Preview: start the launcher"),
            ):
                timer = QTimer(self)
                timer.setSingleShot(True)
                timer.timeout.connect(
                    lambda v=value, m=message: self.launch_dialog.set_stage(v, m)
                )
                timer.start(delay)
                self._demo_launch_timers.append(timer)
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(
                lambda: self.launch_dialog.show_success(
                    "Demo preview finished. No client was launched.", demo=True
                )
            )
            timer.start(900)
            self._demo_launch_timers.append(timer)
            return
        self.launch_dialog.set_stage(
            4,
            "Saving your client settings…"
            if save_first
            else "Preparing the client launcher…",
        )
        self._pending_launch = (kind, save_first, place_id)
        self._launch_start_timer.start(0)

    def _dispatch_launch(self):
        if self._closing or self._pending_launch is None:
            return
        kind, save_first, target = self._pending_launch
        self._pending_launch = None
        if save_first and not self.save_config(quiet=True):
            self.launch_dialog.show_failure(
                "Client was not started",
                "Configuration could not be saved. Resolve the save error before launching.",
            )
            return
        runner = (
            partial(launch_target, place_id=target)
            if target is not None
            else launch_target
        )
        self.launch_worker = LaunchWorker(kind, runner, self)
        self.launch_worker.progress.connect(self.launch_dialog.set_stage)
        self.launch_worker.resultReady.connect(self._launch_completed)
        self.launch_worker.finished.connect(self._release_launch_worker)
        self.launch_worker.start()

    def _launch_completed(self, okay, message):
        if self._closing:
            return
        if okay:
            self.launch_dialog.show_success(message)
        else:
            self.launch_dialog.show_failure("Client startup failed", message)
        self.notify(message, not okay)

    def _release_launch_worker(self):
        worker = self.launch_worker
        self.launch_worker = None
        if worker is not None:
            worker.deleteLater()

    def notify(self, message, error=False):
        if hasattr(self, "toast"):
            self.toast.show_message(message, error)

    def _focus_search(self):
        self.show_page("flags")
        self.search.setFocus()
        self.search.selectAll()

    def show_page(self, key, animate=True):
        if key not in self.pages:
            return
        if key == "games":
            self.games_page.activate()
        if self._transition:
            self._transition.stop()
            self._transition.deleteLater()
            self._transition = None
        if self._fade_effect:
            old = self.stack.currentWidget()
            if old:
                old.setGraphicsEffect(None)
            self._fade_effect = None
        self._current_page = key
        self.stack.setCurrentWidget(self.pages[key])
        title, subtitle, section = PAGES[key]
        self.crumb.setText(section + "  /  " + title.upper())
        self.page_title.setText(title)
        self.page_description.setText(subtitle)
        for name, control in self.nav_buttons.items():
            control.setChecked(name == key)
        if animate and self.prefs.motion:
            effect = QGraphicsOpacityEffect(self.pages[key])
            self._fade_effect = effect
            self.pages[key].setGraphicsEffect(effect)
            transition = QPropertyAnimation(effect, b"opacity", self)
            transition.setStartValue(0.45)
            transition.setEndValue(1.0)
            transition.setDuration(190)
            transition.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._transition = transition
            transition.start()
        self._announce_presence()

    def _refresh_theme(self):
        self.sidebar.opacity = min(98, self.prefs.glass_opacity + 9)
        self.bottom.opacity = min(98, self.prefs.glass_opacity + 12)
        self.sidebar.update()
        self.bottom.update()
        self.brand_mark.setPixmap(
            QPixmap(str(BRAND_LOGO)).scaled(
                38,
                38,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.setWindowIcon(QIcon(str(APP_ICON)))
        for control in self.findChildren(QPushButton) + self.findChildren(QToolButton):
            name = control.property("iconName")
            if name and not control.property("keepIconColor"):
                foreground = (
                    contrast_ink(self.prefs.accent)
                    if control.property("variant") == "primary"
                    else "#D4CCD1"
                )
                control.setIcon(icon(name, foreground))
        self.edition.setText(APP_VERSION + "  /  " + self.prefs.theme.upper())
        self.root.update()
        self.refresh_flags()
        if not self.prefs.motion:
            self._drag_timer.stop()
            self.drag_glow = 0
            if self._transition:
                self._transition.stop()
            if self._fade_effect:
                self._fade_effect.setOpacity(1)

    def _rebuild_background(self):
        if self.width() < 1:
            return
        self.theme.build_background(self.width(), self.height())
        self.update()
        for panel in self.findChildren(GlassPanel):
            panel.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.native_frame and not self.isMaximized():
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(self.rect()), 14, 14)
            painter.setClipPath(clip)
        if not self.theme.background_image.isNull():
            painter.drawImage(self.rect(), self.theme.background_image)
        else:
            painter.fillRect(self.rect(), QColor(self.prefs.background))
        if self.drag_glow > 0.01:
            color = QColor(self.prefs.accent)
            color.setAlphaF(min(0.8, self.drag_glow * 0.65))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, 3))
            painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 12, 12)
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, "hero"):
            return
        compact = self.width() < 1040
        self.sidebar.setFixedWidth(66 if compact else 218)
        self.brand_title.setVisible(not compact)
        self.brand_edition.setVisible(not compact)
        self.side_status.hide()
        for caption in self.nav_labels:
            caption.setVisible(not compact)
        for key, _, value in NAV:
            control = self.nav_buttons[key]
            control.setText("" if compact else value)
            control.setStyleSheet("padding:12px 8px;" if compact else "")
        self.edition.hide()
        self.hero.heading.setProperty("role", "title" if compact else "hero")
        self.hero.heading.style().unpolish(self.hero.heading)
        self.hero.heading.style().polish(self.hero.heading)
        self.hero.live.hide()
        self.hero.hint.hide()
        self.reload_button.setVisible(not compact)
        self.play_button.setText("Save && play" if compact else "Save && play")
        self.titlebar.demo.setVisible(self.demo and not compact)
        self._update_status()
        self._background_timer.start(90)

    def _drag_start(self):
        if self.prefs.drag_effects and self.prefs.motion:
            self.drag_glow = 1
            self._drag_timer.start()
            self.update()

    def _drag_tick(self):
        self.drag_glow *= 0.94
        if self.drag_glow < 0.01:
            self.drag_glow = 0
            self._drag_timer.stop()
        self.update()

    def eventFilter(self, watched, event):
        if (
            watched is getattr(self, "root", None)
            and not self.native_frame
            and not self.isMaximized()
        ):
            if event.type() in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress):
                pos = event.position()
                edges = Qt.Edge(0)
                if pos.x() < 8:
                    edges |= Qt.Edge.LeftEdge
                if pos.x() > self.width() - 8:
                    edges |= Qt.Edge.RightEdge
                if pos.y() < 8:
                    edges |= Qt.Edge.TopEdge
                if pos.y() > self.height() - 8:
                    edges |= Qt.Edge.BottomEdge
                if edges:
                    horizontal = bool(edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge))
                    vertical = bool(edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge))
                    self.root.setCursor(
                        Qt.CursorShape.SizeFDiagCursor
                        if horizontal and vertical
                        else Qt.CursorShape.SizeHorCursor
                        if horizontal
                        else Qt.CursorShape.SizeVerCursor
                    )
                    if (
                        event.type() == QEvent.Type.MouseButtonPress
                        and event.button() == Qt.MouseButton.LeftButton
                    ):
                        handle = self.windowHandle()
                        if handle and handle.startSystemResize(edges):
                            return True
                else:
                    self.root.unsetCursor()
        return super().eventFilter(watched, event)

    def dragEnterEvent(self, event: QDragEnterEvent):
        urls = event.mimeData().urls()
        if (
            len(urls) == 1
            and urls[0].isLocalFile()
            and Path(urls[0].toLocalFile()).suffix.lower()
            in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
        ):
            event.acceptProposedAction()
            self._drag_start()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if (
            len(urls) == 1
            and urls[0].isLocalFile()
            and self.set_wallpaper(urls[0].toLocalFile())
        ):
            event.acceptProposedAction()

    def closeEvent(self, event):
        if self.config_dirty or self.visual_dirty:
            response = QMessageBox.question(
                self,
                "Unsaved changes",
                "Save your pending changes before closing?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if response == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if response == QMessageBox.StandardButton.Save:
                if self.config_dirty and not self.save_config(quiet=True):
                    event.ignore()
                    return
                if self.visual_dirty and not self.save_look(quiet=True):
                    event.ignore()
                    return
        self._closing = True
        self.games_page.catalog.close()
        for worker in (self.health_worker, self.install_worker):
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                if not worker.wait(11000):
                    self._closing = False
                    self.notify("Finishing the current task. Try closing again.")
                    event.ignore()
                    return
        if self.install_dialog is not None:
            self.install_dialog.accept()
        if self.launch_worker is not None and self.launch_worker.isRunning():
            self.launch_worker.requestInterruption()
            if not self.launch_worker.wait(2500):
                self._closing = False
                self.notify("Finishing the launch handoff. Please try closing again.")
                event.ignore()
                return
        self._launch_start_timer.stop()
        self._pending_launch = None
        for timer in self._demo_launch_timers:
            timer.stop()
        if self.launch_dialog is not None:
            self.launch_dialog.accept()
        if self.presence:
            self.presence.stop()
            self.presence = None
        self.presence_timer.stop()
        self._visual_timer.stop()
        self._background_timer.stop()
        self._drag_timer.stop()
        event.accept()
