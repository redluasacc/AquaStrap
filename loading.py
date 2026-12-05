from __future__ import annotations


from PySide6.QtCore import QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from assets import BRAND_LOGO, APP_ICON


class LoadingScreen(QDialog):
    def __init__(
        self,
        parent=None,
        title="Starting AquaStrap",
        detail="Preparing your control room.",
        motion=True,
    ):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(title)
        self.setWindowIcon(QIcon(str(APP_ICON)))
        self.setModal(parent is not None)
        self.setFixedSize(590, 430)
        self.setAccessibleName(title)
        self.motion = motion
        self.phase = 0.0
        self._terminal = False
        self.logo_pixmap = QPixmap(str(BRAND_LOGO))
        self.setStyleSheet("""
            QLabel { background:transparent; color:#F7F2F4; font-family:'DejaVu Sans'; }
            QProgressBar { background:#30232B; border:0; border-radius:3px; min-height:6px; max-height:6px; }
            QProgressBar::chunk { background:#FA455D; border-radius:3px; }
            QPushButton { background:#FA455D; color:#100B0D; border:1px solid #FF788A; border-radius:9px; padding:10px 22px; font-weight:600; }
            QPushButton:hover { background:#FF788A; }
            QPushButton:focus { border:2px solid #FFFFFF; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(35, 25, 35, 25)
        layout.setSpacing(10)
        top = QHBoxLayout()
        edition = QLabel("AQUASTRAP  /  version RIP")
        edition.setStyleSheet(
            "color:#FA455D;font-size:10px;font-weight:700;letter-spacing:2px;"
        )
        top.addWidget(edition)
        top.addStretch()
        self.mode = QLabel("INITIALIZATION")
        self.mode.setStyleSheet("color:#B7ABB7;font-size:9px;letter-spacing:1px;")
        top.addWidget(self.mode)
        layout.addLayout(top)
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo.setPixmap(
            self.logo_pixmap.scaled(
                108,
                108,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        layout.addWidget(self.logo)
        self.heading = QLabel(title)
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heading.setStyleSheet(
            "font-size:25px;font-weight:700;letter-spacing:-.5px;"
        )
        layout.addWidget(self.heading)
        self.status = QLabel("Initializing…")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("font-size:13px;color:#E2D9E0;")
        layout.addWidget(self.status)
        self.detail = QLabel(detail)
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setStyleSheet("font-size:11px;color:#B7ABB7;")
        self.detail.setMinimumHeight(38)
        layout.addWidget(self.detail)
        layout.addStretch(1)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Initialization stages")
        layout.addWidget(self.bar)
        footer = QHBoxLayout()
        self.footer = QLabel("LOCAL FIRST  ·  MADE FOR LINUX")
        self.footer.setStyleSheet("font-size:9px;color:#A89AA9;letter-spacing:1px;")
        footer.addWidget(self.footer, 1)
        self.dismiss = QPushButton("Close")
        self.dismiss.clicked.connect(self.accept)
        self.dismiss.hide()
        footer.addWidget(self.dismiss)
        layout.addLayout(footer)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self.auto_close = QTimer(self)
        self.auto_close.setSingleShot(True)
        self.auto_close.timeout.connect(self.accept)
        if motion:
            self.timer.start()
        if parent is not None:
            center = parent.frameGeometry().center()
        elif self.screen():
            center = self.screen().availableGeometry().center()
        else:
            center = self.rect().center()
        self.move(center - self.rect().center())

    def set_motion(self, motion):
        self.motion = motion
        if motion:
            self.timer.start()
        else:
            self.timer.stop()
            self.update()

    def set_stage(self, value, message, detail=None):
        if self._terminal:
            return
        self.bar.setValue(max(0, min(100, value)))
        self.status.setText(message)
        self.status.setAccessibleDescription(message)
        if detail is not None:
            self.detail.setText(detail)
        self.update()

    def show_failure(self, title, message):
        self._terminal = True
        self.auto_close.stop()
        self.heading.setText(title)
        self.status.setText("The operation could not be completed.")
        self.detail.setText(message)
        self.detail.setStyleSheet("font-size:11px;color:#FFAFBA;")
        self.mode.setText("NEEDS ATTENTION")
        self.dismiss.setText("Back to AquaStrap" if self.parentWidget() else "Close")
        self.dismiss.show()
        self.dismiss.setFocus()
        self.timer.stop()
        self.update()

    def show_success(self, message, demo=False):
        self._terminal = True
        self.bar.setValue(100)
        self.status.setText("Preview complete" if demo else "Launcher handoff complete")
        self.detail.setText(message)
        self.mode.setText("DEMO PREVIEW" if demo else "HANDED OFF")
        self.dismiss.setText("Back to AquaStrap")
        self.dismiss.show()
        self.dismiss.setFocus()
        self.auto_close.start(1100)

    def reject(self):
        if self.parentWidget() and not self._terminal:
            return
        super().reject()

    def closeEvent(self, event):
        if self.parentWidget() and not self._terminal:
            event.ignore()
            return
        self.timer.stop()
        self.auto_close.stop()
        super().closeEvent(event)

    def done(self, result):
        self.timer.stop()
        self.auto_close.stop()
        super().done(result)

    def _tick(self):
        self.phase += 0.045
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 22, 22)
        p.setClipPath(path)
        p.fillRect(rect, QColor("#110D12"))
        light = QLinearGradient(0, 0, self.width(), self.height())
        light.setColorAt(0, QColor(115, 20, 42, 64))
        light.setColorAt(0.6, QColor(12, 11, 15, 0))
        light.setColorAt(1, QColor(111, 25, 45, 42))
        p.fillRect(rect, light)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 22, 22)
        if self.motion:
            import math

            alpha = round(38 + 24 * (math.sin(self.phase) + 1))
            p.setPen(QPen(QColor(250, 69, 93, alpha), 1.5))
            p.drawArc(
                QRectF(self.width() / 2 - 63, 49, 126, 126),
                round(self.phase * 45) * 16,
                70 * 16,
            )
        p.end()


class LaunchWorker(QThread):
    progress = Signal(int, str)
    resultReady = Signal(bool, str)

    def __init__(self, kind, runner, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.runner = runner

    def run(self):
        try:
            okay, message = self.runner(
                self.kind,
                on_progress=self.progress.emit,
                should_stop=self.isInterruptionRequested,
            )
        except Exception as error:
            okay, message = False, f"Could not start the launcher: {error}"
        self.resultReady.emit(okay, message)
