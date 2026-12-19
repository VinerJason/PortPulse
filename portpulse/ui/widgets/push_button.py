"""Self painted push button with smooth hover/press transitions + line icons.

Qt stylesheets cannot animate, so the button paints its own rounded surface
and blends colours over ~120ms on hover/press. Variants: ``default`` /
``accent`` / ``ghost`` / ``danger``; optional Lucide style icon.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QPropertyAnimation, QEasingCurve, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from portpulse.ui.icons import paint_icon
from portpulse.ui.theme import Palette

__all__ = ["PushButton"]

_VARIANTS = ("default", "accent", "ghost", "danger")


class PushButton(QPushButton):
    """Animated rounded button."""

    def __init__(
        self,
        text: str = "",
        parent: QWidget | None = None,
        *,
        palette: Palette | None = None,
        variant: str = "default",
        small: bool = False,
        icon_name: str | None = None,
        align: str = "center",
    ) -> None:
        super().__init__(text, parent)
        self._palette = palette
        self._variant = variant if variant in _VARIANTS else "default"
        self._small = small
        self._icon_name = icon_name
        self._align = align
        self._hover = 0.0
        self._press = 0.0

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setProperty("variant", self._variant)
        if small:
            self.setProperty("small", "true")

        self._hover_anim = self._make_anim(b"hoverLevel")
        self._press_anim = self._make_anim(b"pressLevel")

    def _make_anim(self, prop: bytes) -> QPropertyAnimation:
        anim = QPropertyAnimation(self, prop, self)
        anim.setDuration(120)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        return anim

    # ------------------------------------------------------------------ #
    def getHoverLevel(self) -> float:  # noqa: N802
        return self._hover

    def setHoverLevel(self, value: float) -> None:  # noqa: N802
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hoverLevel = Property(float, getHoverLevel, setHoverLevel)

    def getPressLevel(self) -> float:  # noqa: N802
        return self._press

    def setPressLevel(self, value: float) -> None:  # noqa: N802
        self._press = max(0.0, min(1.0, float(value)))
        self.update()

    pressLevel = Property(float, getPressLevel, setPressLevel)

    # ------------------------------------------------------------------ #
    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def set_icon_name(self, name: str | None) -> None:
        self._icon_name = name
        self.updateGeometry()
        self.update()

    def set_variant(self, variant: str) -> None:
        self._variant = variant if variant in _VARIANTS else "default"
        self.setProperty("variant", self._variant)
        self.update()

    # ------------------------------------------------------------------ #
    def _icon_size(self) -> int:
        return 15 if self._small else 17

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = QFontMetrics(self.font())
        pad_x = 11 if self._small else 15
        pad_y = 7 if self._small else 10
        icon_w = (self._icon_size() + 7) if self._icon_name else 0
        return QSize(
            metrics.horizontalAdvance(self.text()) + pad_x * 2 + icon_w,
            metrics.height() + pad_y * 2,
        )

    # ------------------------------------------------------------------ #
    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate(self._hover_anim, self._hover, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate(self._hover_anim, self._hover, 0.0)
        self._animate(self._press_anim, self._press, 0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self._animate(self._press_anim, self._press, 1.0)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._animate(self._press_anim, self._press, 0.0)
        super().mouseReleaseEvent(event)

    @staticmethod
    def _animate(anim: QPropertyAnimation, current: float, target: float) -> None:
        if abs(current - target) < 1e-6:
            return
        anim.stop()
        anim.setStartValue(current)
        anim.setEndValue(target)
        anim.start()

    # ------------------------------------------------------------------ #
    def paintEvent(self, event) -> None:  # noqa: N802
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = 8 if self._small else 9

        if palette is None:
            base, hover, press = QColor("#232429"), QColor("#2B2C31"), QColor("#3B3C43")
            text_colour, border = QColor("#EDECEA"), QColor("#2A2B30")
        else:
            text_colour = QColor(palette.text)
            if self._variant == "accent":
                base = QColor(palette.accent)
                hover = QColor(palette.accent_hover)
                press = QColor(palette.accent_press)
                text_colour = QColor(palette.accent_text)
                border = QColor(base)
            elif self._variant == "ghost":
                base = QColor(0, 0, 0, 0)
                hover = QColor(palette.surface_alt)
                press = QColor(palette.surface_high)
                text_colour = QColor(palette.text_muted if self._hover < 0.5 else palette.text)
                border = QColor(0, 0, 0, 0)
            elif self._variant == "danger":
                base = QColor(0, 0, 0, 0)
                hover = QColor(palette.error)
                press = QColor(palette.error).darker(118)
                text_colour = QColor(palette.error) if self._hover < 0.5 else QColor("#FFFFFF")
                border = QColor(palette.error)
            else:
                base = QColor(palette.surface_alt)
                hover = QColor(palette.surface_high)
                press = QColor(palette.border)
                border = QColor(palette.border)

        colour = QColor(base)
        for channel in ("red", "green", "blue"):
            start = getattr(colour, channel)()
            target = getattr(hover, channel)()
            value = start + (target - start) * self._hover
            value = value + (getattr(press, channel)() - value) * self._press
            getattr(colour, f"set{channel.capitalize()}")(int(value))

        if self.isEnabled():
            painter.setBrush(colour)
        else:
            painter.setBrush(QColor(palette.surface if palette else "#232429"))
            text_colour = QColor(palette.text_faint if palette else "#6F6C68")

        pen_colour = QColor(border)
        if pen_colour.alpha() > 0:
            pen_colour.setAlpha(max(pen_colour.alpha(), int(255 * (0.5 + 0.5 * self._hover))))
            painter.setPen(QPen(pen_colour, 1))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, radius, radius)

        # icon + label
        icon_size = self._icon_size()
        metrics = QFontMetrics(self.font())
        text = self.text()
        text_w = metrics.horizontalAdvance(text) if text else 0
        gap = 7 if (self._icon_name and text) else 0
        total = (icon_size + gap if self._icon_name else 0) + text_w
        if self._align == "left":
            left = rect.x() + 12
        else:
            left = rect.x() + (rect.width() - total) / 2
        baseline = rect.y() + (rect.height() - metrics.height()) / 2

        if self._icon_name:
            icon_rect = QRectF(left, rect.y() + (rect.height() - icon_size) / 2, icon_size, icon_size)
            paint_icon(self._icon_name, painter, icon_rect, text_colour)
            left += icon_size + gap

        if text:
            painter.setPen(QPen(text_colour, 1))
            painter.drawText(
                QRectF(left, baseline, text_w + 4, metrics.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )
        painter.end()
