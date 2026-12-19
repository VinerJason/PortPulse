"""Soft toast notifications (fade in, hold, fade out).

Used for every user action feedback instead of a bare status bar message.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QPropertyAnimation, QEasingCurve, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QWidget

from portpulse.ui.theme import Palette

__all__ = ["Toast"]


class Toast(QWidget):
    """Floating notification pill anchored to the bottom of a window."""

    _live: list["Toast"] = []

    def __init__(
        self,
        parent: QWidget,
        message: str,
        palette: Palette,
        *,
        kind: str = "info",
        duration: int = 3200,
    ) -> None:
        super().__init__(parent)
        self._message = message
        self._palette = palette
        self._kind = kind
        self._opacity = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)

        self._fade = QPropertyAnimation(self, b"opacity", self)
        self._fade.setDuration(180)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(palette.shadow))
        self.setGraphicsEffect(shadow)

        self._relayout(parent)

        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()
        QTimer.singleShot(duration, self.dismiss)

    # ------------------------------------------------------------------ #
    def getOpacity(self) -> float:  # noqa: N802
        return self._opacity

    def setQtOpacity(self, value: float) -> None:  # noqa: N802
        self._opacity = value
        self.update()

    opacity = Property(float, getOpacity, setQtOpacity)

    # ------------------------------------------------------------------ #
    def _relayout(self, parent: QWidget) -> None:
        width = min(parent.width() - 64, 560)
        height = 52
        self.setGeometry((parent.width() - width) // 2, parent.height() - height - 28, width, height)

    def dismiss(self) -> None:
        try:
            self._fade.stop()
            self._fade.setStartValue(self._opacity)
            self._fade.setEndValue(0.0)
            self._fade.finished.connect(self._destroy)
            self._fade.start()
        except RuntimeError:
            self._destroy()

    def _destroy(self) -> None:
        if self in Toast._live:
            Toast._live.remove(self)
        self.hide()
        self.deleteLater()

    # ------------------------------------------------------------------ #
    def paintEvent(self, event) -> None:  # noqa: N802
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setOpacity(max(0.0, min(1.0, self._opacity)))

        rect = self.rect().adjusted(2, 2, -2, -2)
        colour = {
            "error": QColor(palette.error),
            "success": QColor(palette.running),
        }.get(self._kind, QColor(palette.accent))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(palette.surface))
        painter.drawRoundedRect(rect, 14, 14)

        # accent stripe
        painter.setBrush(colour)
        painter.drawRoundedRect(rect.adjusted(2, 2, -rect.width() + 12, -2), 5, 5)

        painter.setPen(QPen(QColor(palette.text), 1))
        font = QFont(self.font())
        font.setPointSize(15)
        painter.setFont(font)
        painter.drawText(rect.adjusted(26, 0, -16, 0), Qt.AlignmentFlag.AlignVCenter, self._message)
        painter.end()

    # ------------------------------------------------------------------ #
    @classmethod
    def notify(
        cls,
        parent: QWidget,
        message: str,
        palette: Palette,
        *,
        kind: str = "info",
        duration: int = 3200,
    ) -> "Toast":
        """Show a toast; keep at most three alive at once.

        Named ``notify`` on purpose - ``show`` would shadow ``QWidget.show``.
        """
        while len(cls._live) >= 3:
            cls._live.pop(0)._destroy()
        toast = cls(parent, message, palette, kind=kind, duration=duration)
        cls._live.append(toast)
        toast.raise_()
        QWidget.show(toast)  # explicit: avoid the classmethod shadowing show()
        return toast
