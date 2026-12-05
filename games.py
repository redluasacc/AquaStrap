from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import json
from urllib.parse import urlencode
import uuid

from PIL import Image
from PySide6.QtCore import QObject, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLineEdit,
    QScrollArea,
    QWidget,
)

from game_links import place_id, allowed_url
from theme import GlassPanel
from widgets import button, column, row, text

SEEDS = [
    (920587237, "Adopt Me!"),
    (2753915549, "Blox Fruits"),
    (4924922222, "Brookhaven"),
    (6516141723, "DOORS"),
    (15101393044, "Dress To Impress"),
    (17625359962, "RIVALS"),
    (286090429, "Arsenal"),
    (189707, "Natural Disaster Survival"),
]


@dataclass
class Game:
    place_id: int
    name: str
    universe_id: int = 0
    creator: str = ""
    players: int | None = None
    image: QPixmap | None = None


class RobloxCatalog(QObject):
    updated = Signal(object)
    failed = Signal(str)
    searched = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.session = str(uuid.uuid4())
        self.games = {}
        self.replies = set()
        self.search_generation = 0
        self.images = {}
        self.icon_pending = set()

    def close(self):
        for reply in list(self.replies):
            reply.abort()

    def _request(self, url, callback, image=False, quiet=False, finished=None):
        if not allowed_url(url, image):
            return
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(10000)
        request.setRawHeader(b"Accept", b"image/*" if image else b"application/json")
        request.setRawHeader(b"User-Agent", b"AquaStrap-RIP/1.0")
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        request.setAttribute(
            QNetworkRequest.Attribute.CookieLoadControlAttribute,
            QNetworkRequest.LoadControl.Manual,
        )
        request.setAttribute(
            QNetworkRequest.Attribute.CookieSaveControlAttribute,
            QNetworkRequest.LoadControl.Manual,
        )
        reply = self.network.get(request)
        self.replies.add(reply)
        raw = bytearray()

        def read():
            raw.extend(bytes(reply.readAll()))
            if len(raw) > 2_000_000:
                reply.abort()

        reply.readyRead.connect(read)

        def done():
            read()
            self.replies.discard(reply)
            if finished is not None:
                finished()
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if (
                reply.error() != QNetworkReply.NetworkError.NoError
                or status != 200
                or len(raw) > 2_000_000
            ):
                if not quiet:
                    self.failed.emit(
                        "Roblox is unavailable or rate-limiting requests. Your saved games still work."
                    )
                reply.deleteLater()
                return
            try:
                data = bytes(raw) if image else json.loads(raw)
                if not image and not isinstance(data, dict):
                    raise ValueError("Invalid response")
                callback(data)
            except (
                ValueError,
                TypeError,
                KeyError,
                OSError,
                AttributeError,
                OverflowError,
                Image.DecompressionBombError,
            ):
                if not quiet:
                    self.failed.emit(
                        "Roblox returned an unexpected response. Try again later."
                    )
            reply.deleteLater()

        reply.finished.connect(done)

    def resolve(self, game):
        self.games[game.place_id] = game
        if game.universe_id:
            self._details(game.universe_id)
            return
        url = f"https://apis.roblox.com/universes/v1/places/{game.place_id}/universe"

        def found(data):
            universe = data.get("universeId")
            if type(universe) is int and universe > 0:
                game.universe_id = universe
                self._details(universe)

        self._request(url, found, quiet=True)

    def _details(self, universe):
        def found(data):
            for item in data.get("data", [])[:25]:
                if not isinstance(item, dict):
                    continue
                root = item.get("rootPlaceId")
                if type(root) is not int or root <= 0:
                    continue
                name = str(item.get("name") or "Roblox game")[:160]
                creator = item.get("creator", {})
                game = self.games.get(root) or Game(root, name)
                game.name = name
                game.universe_id = universe
                game.creator = (
                    str(creator.get("name", ""))[:100]
                    if isinstance(creator, dict)
                    else ""
                )
                game.players = (
                    item.get("playing") if type(item.get("playing")) is int else None
                )
                self.games[root] = game
                self.updated.emit(game)
                self._icon(game)

        self._request(
            "https://games.roblox.com/v1/games?" + urlencode({"universeIds": universe}),
            found,
            quiet=True,
        )

    def search(self, query):
        query = query.strip()[:100]
        if len(query) < 2:
            return
        self.search_generation += 1
        generation = self.search_generation
        url = "https://apis.roblox.com/search-api/omni-search?" + urlencode(
            {"searchQuery": query, "sessionId": self.session, "pageToken": ""}
        )

        def found(data):
            if generation != self.search_generation:
                return
            results = []
            seen = set()
            for group in data.get("searchResults", []):
                if (
                    not isinstance(group, dict)
                    or group.get("contentGroupType") != "Game"
                ):
                    continue
                for item in group.get("contents", []):
                    if not isinstance(item, dict):
                        continue
                    root, universe = item.get("rootPlaceId"), item.get("universeId")
                    if (
                        type(root) is not int
                        or root <= 0
                        or root in seen
                        or type(universe) is not int
                        or universe <= 0
                    ):
                        continue
                    seen.add(root)
                    game = self.games.get(root) or Game(
                        root, str(item.get("name") or "Roblox game")[:160]
                    )
                    game.universe_id = universe
                    game.creator = str(item.get("creatorName", ""))[:100]
                    game.players = (
                        item.get("playerCount")
                        if type(item.get("playerCount")) is int
                        else None
                    )
                    self.games[root] = game
                    results.append(game)
                    self._icon(game)
                    if len(results) >= 24:
                        break
                if len(results) >= 24:
                    break
            self.searched.emit(results)

        self._request(url, found)

    def _icon(self, game):
        if game.universe_id in self.images:
            game.image = self.images[game.universe_id]
            self.updated.emit(game)
            return
        if game.universe_id in self.icon_pending:
            return
        self.icon_pending.add(game.universe_id)
        url = "https://thumbnails.roblox.com/v1/games/icons?" + urlencode(
            {
                "universeIds": game.universe_id,
                "size": "256x256",
                "format": "Png",
                "isCircular": "false",
                "returnPolicy": "PlaceHolder",
            }
        )

        def found(data):
            for item in data.get("data", [])[:1]:
                if not isinstance(item, dict) or item.get("state") != "Completed":
                    continue
                image_url = item.get("imageUrl", "")
                if not allowed_url(image_url, True):
                    return

                def loaded(raw):
                    with Image.open(BytesIO(raw)) as source:
                        if source.width * source.height > 1_048_576:
                            return
                        source.verify()
                    image = QImage.fromData(raw)
                    if image.isNull():
                        return
                    pixmap = QPixmap.fromImage(image)
                    if len(self.images) >= 128:
                        expired = next(iter(self.images))
                        del self.images[expired]
                        for cached in self.games.values():
                            if cached.universe_id == expired:
                                cached.image = None
                    self.images[game.universe_id] = pixmap
                    game.image = pixmap
                    self.updated.emit(game)

                self._request(image_url, loaded, image=True, quiet=True)

        self._request(
            url,
            found,
            quiet=True,
            finished=lambda: self.icon_pending.discard(game.universe_id),
        )


class GameCard(GlassPanel):
    def __init__(self, theme, game, join, favorite, is_favorite, parent=None):
        super().__init__(theme, parent)
        self.game = game
        box = column(self, (16, 15, 16, 14), 9)
        top = row()
        self.art = text("◈", "title")
        self.art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.art.setFixedSize(76, 76)
        top.addWidget(self.art)
        details = column(spacing=4)
        self.name = text(game.name, "rowtitle", True)
        self.name.setMinimumHeight(36)
        self.name.setMaximumHeight(48)
        self.name.setToolTip(game.name)
        self.creator = text(game.creator, "small", True)
        details.addWidget(self.name)
        details.addWidget(self.creator)
        top.addLayout(details, 1)
        box.addLayout(top)
        actions = row()
        self.favorite = button(
            "Saved" if is_favorite else "Save", favorite, variant="ghost"
        )
        self.favorite.setAccessibleName("Save " + game.name)
        actions.addWidget(self.favorite)
        actions.addWidget(button("Play", join, "play", "primary"), 1)
        box.addLayout(actions)
        self.refresh(game)

    def refresh(self, game):
        self.game = game
        self.name.setText(game.name)
        self.creator.setText(game.creator)
        if game.image is not None:
            self.art.setPixmap(
                game.image.scaled(
                    76,
                    76,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )


class GamesPage(QWidget):
    def __init__(self, theme, settings, join, notify, demo=False, parent=None):
        super().__init__(parent)
        self.setObjectName("transparent")
        self.theme, self.settings, self.join, self.notify, self.demo = (
            theme,
            settings,
            join,
            notify,
            demo,
        )
        self.catalog = RobloxCatalog(self)
        self.catalog.updated.connect(self._updated)
        self.catalog.searched.connect(self._searched)
        self.catalog.failed.connect(self._failed)
        self.saved = {}
        for item in settings.games[:100]:
            try:
                if isinstance(item, dict):
                    root = place_id(item.get("place_id", ""))
                    self.saved[root] = str(item.get("name") or "Saved game")[:160]
            except ValueError:
                pass
        self.entries = [Game(root, name) for root, name in SEEDS]
        for root, name in self.saved.items():
            if root not in {g.place_id for g in self.entries}:
                self.entries.append(Game(root, name))
        self.current = self.entries
        self.search_active = False
        self.cards = {}
        self.started = False
        layout = column(self, spacing=12)
        tools = row()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search Roblox…")
        self.query.setAccessibleName("Search Roblox games")
        self.query.setMaxLength(100)
        self.query.returnPressed.connect(self.search)
        tools.addWidget(self.query, 1)
        tools.addWidget(button("Search", self.search, "search"))
        tools.addWidget(button("Add link", self.add_link, "plus"))
        layout.addLayout(tools)
        filters = row()
        self.filter = QComboBox()
        self.filter.addItems(["Discover", "Saved"])
        self.filter.currentTextChanged.connect(self._filter)
        self.filter.setAccessibleName("Game library view")
        filters.addWidget(self.filter)
        self.status = text("", "small", True)
        filters.addWidget(self.status, 1)
        filters.addWidget(button("Refresh", self.refresh, "reset", "ghost"))
        layout.addLayout(filters)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.body = QWidget()
        self.body.setObjectName("transparent")
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(0, 0, 7, 0)
        self.grid.setSpacing(12)
        scroll.setWidget(self.body)
        layout.addWidget(scroll, 1)
        self._render()

    def activate(self):
        if not self.started:
            self.started = True
            self.refresh()

    def refresh(self):
        if self.demo:
            self.status.setText("Demo · live lookup disabled")
            return
        self.status.setText("Loading Roblox…")
        for game in self.entries:
            self.catalog.resolve(game)
        QTimer.singleShot(1500, lambda: self.status.setText(""))

    def _render(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.cards = {}
        for index, game in enumerate(self.current[:100]):
            card = GameCard(
                self.theme,
                game,
                lambda checked=False, g=game: self.join(g.place_id),
                lambda checked=False, g=game: self.toggle_saved(g),
                game.place_id in self.saved,
            )
            self.cards[game.place_id] = card
            self.grid.addWidget(card, index // 2, index % 2)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        self.grid.setRowStretch((len(self.current) + 1) // 2, 1)
        if not self.current:
            self.status.setText("No games here yet. Search or add a link.")

    def _updated(self, game):
        card = self.cards.get(game.place_id)
        if card:
            card.refresh(game)

    def _searched(self, results):
        if not self.search_active:
            return
        self.current = results
        self.status.setText(
            f"{len(results)} results"
            if results
            else "No results. Try another name or add a link."
        )
        self._render()

    def _failed(self, message):
        self.status.setText(message)

    def _filter(self, value):
        self.search_active = False
        self.catalog.search_generation += 1
        if value == "Saved":
            self.current = [
                self.catalog.games.get(root) or Game(root, name)
                for root, name in self.saved.items()
            ]
        else:
            self.current = self.entries
        self._render()

    def search(self):
        query = self.query.text().strip()
        if len(query) < 2:
            self.search_active = False
            self.catalog.search_generation += 1
            self.filter.setCurrentText("Discover")
            self.current = self.entries
            self._render()
            return
        if self.demo:
            self.current = [g for g in self.entries if query.lower() in g.name.lower()]
            self._render()
            return
        self.filter.setCurrentText("Discover")
        self.search_active = True
        self.status.setText("Searching Roblox…")
        self.catalog.search(query)

    def toggle_saved(self, game):
        previous = dict(self.saved)
        if game.place_id in self.saved:
            del self.saved[game.place_id]
        else:
            if len(self.saved) >= 100:
                self.notify("Your library is full (100 games).", True)
                return
            self.saved[game.place_id] = game.name
        old_settings = self.settings.games
        self.settings.games = [
            {"place_id": root, "name": name} for root, name in self.saved.items()
        ]
        try:
            self.settings.save()
        except OSError as error:
            self.saved = previous
            self.settings.games = old_settings
            self.notify(f"Could not save library: {error}", True)
            return
        if self.filter.currentText() == "Saved":
            self._filter("Saved")
        else:
            self._render()

    def add_link(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Add a Roblox game")
        dialog.resize(500, 220)
        box = column(dialog, (22, 22, 22, 22), 12)
        box.addWidget(text("Paste a game link or place ID", "section"))
        field = QLineEdit()
        field.setPlaceholderText("https://www.roblox.com/games/…")
        field.setAccessibleName("Public Roblox game link or place ID")
        field.setMaxLength(600)
        box.addWidget(field)
        error = text("", "small", True)
        box.addWidget(error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        box.addWidget(buttons)
        buttons.rejected.connect(dialog.reject)

        def add():
            try:
                root = place_id(field.text())
            except ValueError as reason:
                error.setText(str(reason))
                return
            game = self.catalog.games.get(root) or Game(root, "Game " + str(root))
            if root not in {g.place_id for g in self.entries}:
                self.entries.insert(0, game)
            if root not in self.saved:
                self.toggle_saved(game)
            self.filter.setCurrentText("Saved")
            self._filter("Saved")
            if not self.demo:
                self.catalog.resolve(game)
            dialog.accept()

        buttons.accepted.connect(add)
        field.returnPressed.connect(add)
        dialog.exec()
