from __future__ import annotations
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from theme import BRAND_LOGO, GlassPanel, icon, mix


def text(value, role="", wrap=False):
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
    return widget


def button(value, callback=None, name="", variant="", theme=None):
    widget = QPushButton(value)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setProperty("variant", variant)
    widget.setProperty("iconName", name)
    if name:
        widget.setIcon(icon(name))
        widget.setIconSize(QSize(18, 18))
    if callback:
        widget.clicked.connect(callback)
    return widget


def tool(name, tooltip, callback):
    widget = QToolButton()
    widget.setProperty("iconName", name)
    widget.setIcon(icon(name))
    widget.setToolTip(tooltip)
    widget.setAccessibleName(tooltip)
    widget.setFixedSize(36, 32)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


def divider():
    frame = QFrame()
    frame.setProperty("divider", True)
    frame.setFixedHeight(1)
    return frame


def column(parent=None, margins=(0, 0, 0, 0), spacing=12):
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout


def row(parent=None, margins=(0, 0, 0, 0), spacing=10):
    layout = QHBoxLayout(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout


class Switch(QCheckBox):
    def __init__(self, theme, checked=False, label="", parent=None):
        super().__init__(parent)
        self.theme = theme
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setChecked(checked)
        self.setFixedSize(54, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.position = float(checked)
        self.velocity = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._step)
        self.toggled.connect(self._start)
        theme.changed.connect(self._theme_changed)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def _theme_changed(self):
        if not self.theme.prefs.motion:
            self.position = float(self.isChecked())
            self.timer.stop()
        self.update()

    def _start(self, value):
        if not self.theme.prefs.motion:
            self.position = float(value)
            self.update()
            return
        self.timer.start()

    def _step(self):
        target = float(self.isChecked())
        self.velocity += ((target - self.position) * 340 - self.velocity * 29) / 60
        self.position += self.velocity / 60
        if abs(target - self.position) < 0.001 and abs(self.velocity) < 0.01:
            self.position = target
            self.velocity = 0
            self.timer.stop()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = max(0, min(1, self.position))
        track = QColor(mix("#56505A", self.theme.accent, p))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(3, 10, 48, 24), 12, 12)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QPointF(15 + 24 * p, 22), 8.5, 8.5)
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(self.theme.accent), 1.5))
            painter.drawRoundedRect(QRectF(0.8, 6.5, 52, 31), 15, 15)
        painter.end()


class Slider(QSlider):
    def __init__(self, theme, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.theme = theme
        self.setMinimumHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.changed.connect(self.update)

    def paintEvent(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderHandle,
            self,
        )
        x = float(handle.center().x())
        y = self.height() / 2
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(mix(self.theme.surface, "#FFFFFF", 0.14)))
        painter.drawRoundedRect(QRectF(8, y - 2, max(1, self.width() - 16), 4), 2, 2)
        painter.setBrush(QColor(self.theme.accent))
        painter.drawRoundedRect(QRectF(8, y - 2, max(1, x - 8), 4), 2, 2)
        if self.hasFocus() or self.isSliderDown():
            glow = QColor(self.theme.accent)
            glow.setAlpha(45)
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(x, y), 11, 11)
        painter.setPen(QPen(QColor(self.theme.accent), 2.5))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QPointF(x, y), 6.5, 6.5)
        painter.end()


class SettingRow(GlassPanel):
    def __init__(self, theme, title, description, checked, callback, parent=None):
        super().__init__(theme, parent)
        self.setMinimumHeight(68 if theme.prefs.compact else 78)
        layout = row(self, (18, 10, 15, 10), 18)
        copy = column(spacing=4)
        copy.addWidget(text(title, "rowtitle", True))
        if description:
            copy.addWidget(text(description, "small", True))
        layout.addLayout(copy, 1)
        self.switch = Switch(theme, checked, title)
        self.switch.toggled.connect(callback)
        layout.addWidget(self.switch)
        theme.changed.connect(
            lambda: self.setMinimumHeight(68 if theme.prefs.compact else 78)
        )


class TitleBar(QWidget):
    dragStarted = Signal()

    def __init__(self, window):
        super().__init__()
        self.host = window
        self.origin = None
        self.setFixedHeight(44)
        layout = row(self, (17, 4, 10, 4), 8)
        mark = QLabel()
        mark.setPixmap(
            QPixmap(str(BRAND_LOGO)).scaled(
                20,
                20,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        mark.setFixedWidth(20)
        layout.addWidget(mark)
        layout.addWidget(text("AquaStrap", "small"))
        layout.addWidget(text("/  version RIP", "small"))
        layout.addStretch()
        self.demo = text("DEMO · NO SYSTEM CHANGES", "eyebrow")
        self.demo.setVisible(window.demo)
        layout.addWidget(self.demo)
        layout.addSpacing(16)
        layout.addWidget(tool("minimize", "Minimize", window.showMinimized))
        layout.addWidget(tool("maximize", "Maximize / restore", self.maximize))
        close = tool("close", "Close", window.close)
        close.setObjectName("windowClose")
        layout.addWidget(close)

    def maximize(self):
        if self.host.isMaximized():
            self.host.showNormal()
        else:
            self.host.showMaximized()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.maximize()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = (
                event.globalPosition().toPoint() - self.host.frameGeometry().topLeft()
            )
            self.dragStarted.emit()
            handle = self.host.windowHandle()
            if handle and handle.startSystemMove():
                self.origin = None
            event.accept()

    def mouseMoveEvent(self, event):
        if self.origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.host.move(event.globalPosition().toPoint() - self.origin)

    def mouseReleaseEvent(self, event):
        self.origin = None


class Hero(GlassPanel):
    wallpaperDragged = Signal(int, int)
    wallpaperDragFinished = Signal()

    def __init__(self, theme, parent=None):
        super().__init__(theme, parent, opacity=0, radius=20)
        self.setMinimumHeight(260)
        self.setMouseTracking(True)
        self.setAcceptDrops(False)
        self._image = QPixmap()
        self._origin = None
        self._start = (50, 50)
        self._dragging = False
        self.offset = QPointF(0, 0)
        self.target = QPointF(0, 0)
        self.ripple = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._step)
        layout = column(self, (30, 26, 30, 25), 12)
        top = row()

        top.addStretch()
        self.live = text("LINUX NATIVE", "badge")
        self.live.setParent(self)
        self.live.hide()
        layout.addStretch()
        self.heading = text("Less friction.\nMore play.", "hero")
        layout.addWidget(self.heading)
        self.caption = text(
            "Your games. Your settings. Entirely your own.", "muted", True
        )
        self.caption.setParent(self)
        self.caption.hide()
        self.actions = row(spacing=10)
        layout.addLayout(self.actions)
        self.hint = text(
            "DRAG TO REFRAME THE BACKGROUND  ·  DROP AN IMAGE TO MAKE IT YOURS", "small"
        )
        self.hint.setParent(self)
        self.hint.hide()
        theme.changed.connect(self.refresh_image)
        self.refresh_image()

    def refresh_image(self):
        self._image = QPixmap(str(BRAND_LOGO))
        if not self.theme.prefs.motion:
            self.offset = QPointF()
            self.target = QPointF()
            self.timer.stop()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 20, 20)
        painter.setClipPath(path)
        painter.fillRect(rect, QColor(self.theme.surface))
        if not self._image.isNull():
            ratio = min(
                self.width() * 0.45 / self._image.width(),
                self.height() * 0.88 / self._image.height(),
            )
            width, height = self._image.width() * ratio, self._image.height() * ratio
            x = self.width() - width - 28 + self.offset.x()
            y = (self.height() - height) / 2 + self.offset.y()
            painter.drawPixmap(
                QRectF(x, y, width, height), self._image, QRectF(self._image.rect())
            )
        shade = QLinearGradient(0, 0, self.width(), self.height() / 2)
        shade.setColorAt(0, QColor(5, 4, 8, 225))
        shade.setColorAt(0.6, QColor(5, 4, 8, 80))
        shade.setColorAt(1, QColor(5, 4, 8, 15))
        painter.fillRect(rect, shade)
        if self._dragging and self.theme.prefs.drag_effects:
            painter.setPen(QPen(QColor(self.theme.accent), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for radius in (20 + self.ripple * 12, 38 + self.ripple * 16):
                painter.drawEllipse(QPointF(self.width() - 60, 65), radius, radius)
        painter.setClipping(False)
        painter.setPen(QPen(QColor(255, 255, 255, 37), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 20, 20)
        painter.end()

    def _step(self):
        self.offset += (self.target - self.offset) * 0.14
        self.ripple += 0.035
        self.update()
        if not self._dragging and (self.offset - self.target).manhattanLength() < 0.05:
            self.timer.stop()

    def enterEvent(self, event):
        if self.theme.prefs.drag_effects:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.target = QPointF()
        if self.theme.prefs.motion:
            self.timer.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.theme.prefs.drag_effects
        ):
            self._origin = event.position()
            self._start = (self.theme.prefs.wallpaper_x, self.theme.prefs.wallpaper_y)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event):
        if self._origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.position() - self._origin
            if delta.manhattanLength() > 5:
                self._dragging = True
            if self._dragging:
                x = max(
                    0, min(100, round(self._start[0] - delta.x() / self.width() * 100))
                )
                y = max(
                    0, min(100, round(self._start[1] - delta.y() / self.height() * 100))
                )
                self.wallpaperDragged.emit(x, y)
                if self.theme.prefs.motion:
                    self.timer.start()
                self.update()
        elif self.theme.prefs.motion and self.theme.prefs.parallax:
            self.target = QPointF(
                (event.position().x() / self.width() - 0.5) * 10,
                (event.position().y() / self.height() - 0.5) * 7,
            )
            self.timer.start()

    def mouseReleaseEvent(self, event):
        if self._dragging:
            self.wallpaperDragFinished.emit()
        self._origin = None
        self._dragging = False
        self.update()
        self.setCursor(
            Qt.CursorShape.OpenHandCursor
            if self.theme.prefs.drag_effects
            else Qt.CursorShape.ArrowCursor
        )


class Toast(GlassPanel):
    def __init__(self, theme, parent):
        super().__init__(theme, parent, opacity=97, radius=12)
        layout = row(self, (16, 11, 10, 11), 12)
        self.message = text("", wrap=True)
        layout.addWidget(self.message, 1)
        layout.addWidget(tool("close", "Dismiss notification", self.hide))
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, message, error=False):
        self.message.setText(message)
        self.message.setStyleSheet("color:#FFADB7;" if error else "")
        width = min(500, max(300, self.parentWidget().width() - 70))
        self.setFixedWidth(width)
        self.adjustSize()
        self.move(
            self.parentWidget().width() - width - 24,
            self.parentWidget().height() - self.height() - 90,
        )
        self.show()
        self.raise_()
        self.timer.start(7000 if error else 4500)
