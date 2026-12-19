"""iOS style toggle switch - replaces checkboxes for boolean settings.

Unambiguous states (knob position + track colour) and a smooth slide
animation, so "is this on?" never needs a second look.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QPropertyAnimation, QEasingCurve, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from portpulse.ui.theme import Palette

__all__ = ["SwitchButton"]


class SwitchButton(QAbstractButton):
    """Animated on/off switch backed by :class:`QAbstractButton` state."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        palette: Palette | None = None,
        width: int = 52,
        height: int = 28,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._progress = 0.0
        self._width = width
        self._height = height
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedSize(width, height)

        self._animation = QPropertyAnimation(self, b"progress", self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.toggled.connect(self._animate_to_state)

    # ------------------------------------------------------------------ #
    # Qt property "progress" (0.0 off -> 1.0 on)
    # ------------------------------------------------------------------ #
    def getProgress(self) -> float:  # noqa: N802 - Qt property naming
        return self._progress

    def setProgress(self, value: float) -> None:  # noqa: N802 - Qt property naming
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    progress = Property(float, getProgress, setProgress)

    # ------------------------------------------------------------------ #
    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(self._width, self._height)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    # ------------------------------------------------------------------ #
    def _animate_to_state(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._progress)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    # ------------------------------------------------------------------ #
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if palette is None:
            track_on, track_off = QColor("#D9A066"), QColor("#4A4B52")
            knob, border = QColor("#FFFFFF"), QColor("#33343A")
        else:
            track_on, track_off = QColor(palette.accent), QColor(palette.border_strong)
            knob = QColor("#FFFFFF" if palette.mode == "light" else palette.accent_text)
            border = QColor(palette.border)

        rect = self.rect().adjusted(1, 1, -1, -1)
        radius = rect.height() / 2

        # animated track colour
        track = QColor(track_off)
        track.setRed(int(track.red() + (track_on.red() - track.red()) * self._progress))
        track.setGreen(int(track.green() + (track_on.green() - track.green()) * self._progress))
        track.setBlue(int(track.blue() + (track_on.blue() - track.blue()) * self._progress))

        painter.setPen(QPen(border if self._progress < 0.5 else track_on, 1))
        painter.setBrush(track)
        painter.drawRoundedRect(rect, radius, radius)

        # knob
        margin = 3
        diameter = rect.height() - 2 * margin
        travel = rect.width() - diameter - 2 * margin
        x = rect.x() + margin + travel * self._progress
        y = rect.y() + margin
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(knob)
        painter.drawEllipse(int(x), int(y), diameter, diameter)
        painter.end()
