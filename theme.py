from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps
from PIL.ImageQt import ImageQt
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QFrame
from visual_settings import THEMES
from assets import BRAND_LOGO as BRAND_LOGO, APP_ICON as APP_ICON, DEFAULT_WALLPAPER

APP_NAME = "AquaStrap version RIP"
APP_VERSION = "RIP.1"


def mix(a, b, amount):
    a, b = QColor(a), QColor(b)
    t = max(0.0, min(1.0, amount))
    return QColor(
        *(round(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))
    ).name()


def luminance(color):
    rgb = QColor(color).getRgbF()[:3]
    values = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return sum(c * w for c, w in zip(values, (0.2126, 0.7152, 0.0722)))


def contrast_ink(color):
    return "#09090B" if luminance(color) > 0.18 else "#FFFFFF"


def icon(name, color="#D4CCD1", size=20):

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 24, size / 24)
    p.setPen(
        QPen(
            QColor(color),
            1.65,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )

    def line(*coords):
        for i in range(0, len(coords) - 2, 2):
            p.drawLine(
                QPointF(coords[i], coords[i + 1]), QPointF(coords[i + 2], coords[i + 3])
            )

    def box(x, y, w, h, r=2):
        p.drawRoundedRect(QRectF(x, y, w, h), r, r)

    def circle(x, y, r):
        p.drawEllipse(QPointF(x, y), r, r)

    if name == "home":
        line(3, 11, 12, 3, 21, 11)
        line(6, 9, 6, 21, 18, 21, 18, 9)
        line(10, 21, 10, 14, 14, 14, 14, 21)
    elif name == "settings":
        for y, x in ((6, 9), (12, 16), (18, 8)):
            line(3, y, x - 3, y)
            line(x + 3, y, 21, y)
            circle(x, y, 2.5)
    elif name == "flags":
        line(5, 21, 5, 3, 20, 3, 16, 8, 20, 13, 5, 13)
    elif name == "appearance":
        circle(12, 12, 9)
        circle(9, 8, 1)
        circle(15, 8, 1)
        circle(7, 13, 1)
        line(12, 21, 16, 17, 13, 14, 19, 14)
    elif name == "presets":
        line(3, 7, 12, 3, 21, 7, 12, 11, 3, 7)
        line(3, 12, 12, 16, 21, 12)
        line(3, 17, 12, 21, 21, 17)
    elif name == "integrations":
        p.drawArc(QRectF(2, 10, 12, 11), 25 * 16, 290 * 16)
        p.drawArc(QRectF(10, 2, 12, 11), 205 * 16, 290 * 16)
        line(8, 16, 16, 8)
    elif name == "discord":
        box(3, 5, 18, 13, 5)
        circle(8, 11.5, 1)
        circle(16, 11.5, 1)
        line(7, 18, 5, 21)
        line(17, 18, 19, 21)
    elif name == "about":
        circle(12, 12, 9)
        line(12, 11, 12, 17)
        circle(12, 7, 0.5)
    elif name == "play":
        path = QPainterPath()
        path.moveTo(8, 5)
        path.lineTo(20, 12)
        path.lineTo(8, 19)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "arrow":
        line(5, 12, 19, 12)
        line(13, 6, 19, 12, 13, 18)
    elif name == "external":
        line(13, 4, 20, 4, 20, 11)
        line(20, 4, 10, 14)
        line(9, 5, 4, 5, 4, 20, 19, 20, 19, 15)
    elif name == "image":
        box(3, 4, 18, 16)
        circle(8, 9, 1.5)
        line(4, 18, 10, 12, 14, 16, 17, 12, 21, 17)
    elif name == "folder":
        line(3, 7, 3, 20, 21, 20, 21, 7, 12, 7, 10, 4, 3, 4, 3, 7)
    elif name == "save":
        box(4, 3, 16, 18)
        box(8, 3, 8, 6, 0)
        box(8, 14, 8, 7, 1)
    elif name == "search":
        circle(10, 10, 6)
        line(15, 15, 21, 21)
    elif name == "plus":
        line(12, 4, 12, 20)
        line(4, 12, 20, 12)
    elif name == "close":
        line(6, 6, 18, 18)
        line(18, 6, 6, 18)
    elif name == "minimize":
        line(5, 12, 19, 12)
    elif name == "maximize":
        box(5, 5, 14, 14, 1)
    elif name == "menu":
        line(4, 6, 20, 6)
        line(4, 12, 20, 12)
        line(4, 18, 20, 18)
    elif name == "reset":
        p.drawArc(QRectF(4, 4, 16, 16), 35 * 16, 300 * 16)
        line(3, 4, 3, 10, 9, 10)
    elif name == "spark":
        line(12, 2, 15, 9, 22, 12, 15, 15, 12, 22, 9, 15, 2, 12, 9, 9, 12, 2)
    elif name == "code":
        line(8, 6, 2, 12, 8, 18)
        line(16, 6, 22, 12, 16, 18)
        line(14, 3, 10, 21)
    elif name == "check":
        line(5, 12, 10, 17, 20, 6)
    elif name == "logo":
        line(4, 19, 11, 4, 18, 19)
        line(7, 14, 20, 14)
        line(17, 14, 21, 19)
    else:
        circle(12, 12, 7)
    p.end()
    return QIcon(pixmap)


class Theme(QObject):
    changed = Signal()

    def __init__(self, prefs):
        super().__init__()
        self.prefs = prefs
        self.background_image = QImage()
        self.blur_image = QImage()
        self._wallpaper_key = None
        self._wallpaper_source = None
        self.using_builtin = True
        self.last_wallpaper_error = ""

    @property
    def accent(self):
        return self.prefs.accent

    @property
    def surface(self):
        return THEMES[self.prefs.theme][1]

    @property
    def muted(self):
        return "#BCB6C0"

    @property
    def text(self):
        return "#F7F2F4"

    def apply(self):
        app = QApplication.instance()
        font = QFont(self.prefs.font)
        font.setPointSizeF(10 * self.prefs.ui_scale / 100)
        app.setFont(font)
        app.setStyleSheet(self.stylesheet())
        self.changed.emit()

    def stylesheet(self):
        a = self.accent
        ink = contrast_ink(a)
        s = self.surface
        raised = mix(s, "#FFFFFF", 0.055)
        border = mix(s, "#FFFFFF", 0.115)
        r = self.prefs.radius
        scale = self.prefs.ui_scale / 100
        return f"""
        QWidget {{ color: #F7F2F4; font-family: '{self.prefs.font.replace(chr(39), "")}'; }}
        QMainWindow {{ background: transparent; }}
        QDialog {{ background: {self.prefs.background}; }}
        QWidget#transparent, QScrollArea, QScrollArea > QWidget > QWidget, QStackedWidget {{ background: transparent; border: none; }}
        QLabel {{ background: transparent; border: none; }}
        QLabel[role='muted'] {{ color: #BCB6C0; }}
        QLabel[role='eyebrow'] {{ color: {a}; font-size: {int(10 * scale)}px; font-weight: 700; letter-spacing: 2px; }}
        QLabel[role='title'] {{ font-size: {int(30 * scale)}px; font-weight: 700; letter-spacing: -1px; }}
        QLabel[role='hero'] {{ font-size: {int(47 * scale)}px; font-weight: 750; letter-spacing: -2px; }}
        QLabel[role='section'] {{ font-size: {int(17 * scale)}px; font-weight: 650; }}
        QLabel[role='rowtitle'] {{ font-weight: 600; }}
        QLabel[role='small'] {{ font-size: {int(11 * scale)}px; color: #BCB6C0; }}
        QLabel[role='badge'] {{ background: {mix(s, a, 0.12)}; color: {a}; border: 1px solid {mix(s, a, 0.3)}; border-radius: 7px; padding: 5px 10px; font-size: 10px; font-weight: 700; letter-spacing: 1px; }}
        QPushButton {{ background: {raised}; border: 1px solid {border}; border-radius: {min(r, 12)}px; padding: 10px 16px; font-weight: 600; min-height: 18px; }}
        QPushButton:hover {{ background: {mix(raised, a, 0.1)}; border-color: {mix(border, a, 0.55)}; }}
        QPushButton:checked {{ border-color:{a}; background:{mix(s, a, 0.13)}; }}
        QPushButton:pressed {{ background: {mix(s, a, 0.18)}; padding-top: 12px; padding-bottom: 8px; }}
        QPushButton:focus-visible, QToolButton:focus-visible, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus, QTableWidget:focus {{ border: 2px solid {a}; }}
        QPushButton[variant='primary'] {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {mix(a, "#FFFFFF", 0.1)},stop:1 {mix(a, "#000000", 0.16)}); color:{ink}; border:1px solid {mix(a, "#FFFFFF", 0.2)}; }}
        QPushButton[variant='primary']:hover {{ background:{mix(a, "#FFFFFF", 0.14)}; }}
        QPushButton[variant='primary']:pressed {{ background:{mix(a, "#000000", 0.16)}; }}
        QPushButton[variant='danger'] {{ color: #FFADB7; background: #31191F; border-color: #59303A; }}
        QPushButton[variant='ghost'] {{ background: transparent; border-color: transparent; }}
        QPushButton[variant='ghost']:hover {{ background: {raised}; }}
        QPushButton[nav='true'] {{ text-align:left; padding: 9px 12px; background:transparent; border:1px solid transparent; border-radius:10px; color:#C4BCC5; }}
        QPushButton[nav='true']:checked {{ background:{mix(s, a, 0.105)}; border-color:{mix(s, a, 0.17)}; color:#FFFFFF; }}
        QPushButton[nav='true']:hover {{ background:{raised}; color:#FFFFFF; }}
        QToolButton {{ background:transparent; border:1px solid transparent; border-radius:7px; padding:6px; }}
        QToolButton:hover {{ background:{raised}; }}
        QToolButton#windowClose:hover {{ background:#9F2239; }}
        QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{ background:{mix(s, "#000000", 0.2)}; border:1px solid {border}; border-radius:9px; padding:9px 11px; selection-background-color:{a}; selection-color:{ink}; }}
        QComboBox::drop-down {{ border:none; width:24px; }}
        QComboBox QAbstractItemView {{ background:{s}; selection-background-color:{mix(s, a, 0.25)}; color:#FFFFFF; padding:6px; }}
        QFrame[card='true'] {{ background:{s}; border:1px solid {border}; border-radius:{r}px; }}
        QFrame[divider='true'] {{ background:{border}; max-height:1px; min-height:1px; border: none; }}
        QScrollBar:vertical {{ width:7px; background:transparent; margin:3px 0; }}
        QScrollBar::handle:vertical {{ background:{mix(s, "#FFFFFF", 0.2)}; border-radius:3px; min-height:30px; }}
        QScrollBar::handle:vertical:hover {{ background:{a}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        QScrollBar:horizontal {{ height:7px; background:transparent; }}
        QScrollBar::handle:horizontal {{ background:{border}; border-radius:3px; min-width:30px; }}
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width:0; }}
        QTableWidget {{ background:{mix(s, "#000000", 0.15)}; alternate-background-color:{s}; border:1px solid {border}; border-radius:10px; gridline-color:{border}; selection-background-color:{mix(s, a, 0.24)}; selection-color:#FFFFFF; }}
        QHeaderView::section {{ background:{raised}; color:#C6BEC7; border:none; padding:12px; text-align:left; }}
        QTableWidget::item {{ padding:8px; border-bottom:1px solid {border}; }}
        QSlider::groove:horizontal {{ height:4px; background:{border}; border-radius:2px; }}
        QSlider::sub-page:horizontal {{ background:{a}; border-radius:2px; }}
        QSlider::handle:horizontal {{ background:#FFFFFF; border:3px solid {a}; width:12px; height:12px; margin:-6px 0; border-radius:9px; }}
        QCheckBox {{ spacing:10px; }}
        QCheckBox::indicator {{ width:18px; height:18px; }}
        QCheckBox::indicator:unchecked {{ background:{raised}; border:1px solid {border}; border-radius:5px; }}
        QCheckBox::indicator:checked {{ background:{a}; border:1px solid {a}; border-radius:5px; }}
        QToolTip {{ color:#FFFFFF; background:#29232A; border:1px solid {border}; padding:7px; }}
        QMenu {{ background:{s}; border:1px solid {border}; padding:6px; }}
        QMenu::item {{ padding:8px 20px; }}
        QMenu::item:selected {{ background:{mix(s, a, 0.2)}; }}
        """

    def build_background(self, width, height):
        width, height = max(1, width), max(1, height)
        prefs = self.prefs
        path = Path(prefs.wallpaper) if prefs.wallpaper else DEFAULT_WALLPAPER
        key = (str(path), prefs.wallpaper_enabled)
        self.last_wallpaper_error = ""
        if self._wallpaper_key != key:
            self._wallpaper_key = key
            self._wallpaper_source = None
            self.using_builtin = not prefs.wallpaper
            if prefs.wallpaper_enabled:
                try:
                    with Image.open(path) as src:
                        if src.width * src.height > 40_000_000:
                            raise ValueError("Wallpaper exceeds 40 megapixels")
                        self._wallpaper_source = ImageOps.exif_transpose(src).convert(
                            "RGBA"
                        )
                except (OSError, ValueError, Image.DecompressionBombError) as error:
                    self.last_wallpaper_error = str(error)
                    try:
                        with Image.open(DEFAULT_WALLPAPER) as fallback:
                            self._wallpaper_source = fallback.convert("RGBA")
                            self.using_builtin = True
                    except OSError:
                        pass
        base = Image.new("RGB", (width, height), prefs.background)
        if self._wallpaper_source is not None and prefs.wallpaper_enabled:
            canvas = Image.new("RGBA", (width, height), prefs.background)
            artwork = ImageOps.fit(
                self._wallpaper_source,
                (width, height),
                Image.Resampling.LANCZOS,
                centering=(prefs.wallpaper_x / 100, prefs.wallpaper_y / 100),
            )
            canvas.alpha_composite(artwork)
            fitted = canvas.convert("RGB")
            base = Image.blend(fitted, base, prefs.wallpaper_dim / 100)
        else:
            glow = Image.new("RGB", (width, height), prefs.background)
            draw = ImageDraw.Draw(glow)
            draw.ellipse(
                (width * 0.35, -height * 0.7, width * 1.35, height * 0.7),
                fill=mix(prefs.background, prefs.accent, 0.17),
            )
            glow = glow.filter(
                ImageFilter.GaussianBlur(max(1, min(width, height) // 5))
            )
            base = Image.blend(base, glow, 0.75)
        self.background_image = QImage(ImageQt(base)).copy()
        self.blur_image = QImage(
            ImageQt(base.filter(ImageFilter.GaussianBlur(prefs.blur)))
        ).copy()


class GlassPanel(QFrame):
    def __init__(self, theme, parent=None, *, opacity=None, radius=None):
        super().__init__(parent)
        self.theme = theme
        self.opacity = opacity
        self.radius = radius
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        theme.changed.connect(self.update)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = self.radius if self.radius is not None else self.theme.prefs.radius
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.setClipPath(path)
        image = self.theme.blur_image
        if not image.isNull():
            pos = self.mapTo(self.window(), self.rect().topLeft())
            p.drawImage(
                rect, image, QRectF(pos.x(), pos.y(), self.width(), self.height())
            )
        tint = QColor(self.theme.surface)
        tint.setAlphaF(
            (
                self.opacity
                if self.opacity is not None
                else self.theme.prefs.glass_opacity
            )
            / 100
        )
        p.fillRect(rect, tint)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 24), 1))
        p.drawRoundedRect(rect, radius, radius)

        p.setClipPath(path)
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawLine(QPointF(radius, 1), QPointF(max(radius, self.width() - radius), 1))
        p.end()
