"""Breathing status dot for the navigation / cards."""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import QPropertyAnimation, QEasingCurve, Property, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from portpulse.ui.theme import Palette, status_color

__all__ = ["StatusDot"]

_STATUS_LABELS = {
    "running": tr("运行中"),
    "partial": tr("部分运行"),
    "starting": tr("启动中"),
    "stopping": tr("停止中"),
    "stopped": tr("已停止"),
    "error": tr("报错"),
}


def status_label(status: str) -> str:
    return _STATUS_LABELS.get(status, status)


class StatusDot(QWidget):
    """A round dot that breathes while the service is active."""

    def __init__(self, palette: Palette, parent: QWidget | None = None, size: int = 12) -> None:
        super().__init__(parent)
        self._palette = palette
        self._status = "stopped"
        self._size = size
        self._opacity = 1.0
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        self._animation = QPropertyAnimation(self, b"opacity", self)
        self._animation.setDuration(1400)
        self._animation.setStartValue(0.35)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._animation.setLoopCount(-1)

    # ------------------------------------------------------------------ #
    def getOpacity(self) -> float:  # noqa: N802 - Qt property naming
        return self._opacity

    def setOpacity(self, value: float) -> None:  # noqa: N802 - Qt property naming
        self._opacity = value
        self.update()

    # NOTE: the class attribute name IS the Qt property name used by
    # QPropertyAnimation, so it must stay "opacity".
    opacity = Property(float, getOpacity, setOpacity)

    # ------------------------------------------------------------------ #
    @property
    def status(self) -> str:
        return self._status

    def set_status(self, status: str) -> None:
        self._status = status
        active = status in {"running", "starting", "stopping", "partial"}
        if active and self._animation.state() != QPropertyAnimation.State.Running:
            self._animation.start()
        elif not active:
            self._animation.stop()
        self.setOpacity(0.85 if status != "error" else 1.0)
        self.setToolTip(status_label(status))
        self.update()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    # ------------------------------------------------------------------ #
    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(status_color(self._palette, self._status))
        color.setAlphaF(max(0.15, min(1.0, self._opacity)))
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(0, 0, self._size, self._size)
        painter.end()
