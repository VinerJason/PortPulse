"""Hand-drawn line icon set (Lucide-like, 24px grid, 2px strokes).

Icons are painted on demand with :class:`QPainterPath`, so they scale crisply
and follow the current theme colour. No image assets, no icon font.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

__all__ = ["IconName", "icon", "paint_icon", "available_icons"]

IconName = str
_GRID = 24.0
_STROKE = 1.8

ICON_NAMES = (
    "play", "stop", "restart", "kill", "browser", "logs", "copy", "import",
    "scan", "settings", "plus", "minus", "close", "chevron_down", "chevron_up", "check",
    "warning", "folder", "refresh", "external", "trash", "pulse", "port",
    "search", "bolt", "terminal",
)


def available_icons() -> tuple[str, ...]:
    return ICON_NAMES


# --------------------------------------------------------------------------- #
# primitives
# --------------------------------------------------------------------------- #
def _pen(painter: QPainter, colour: QColor, width: float = _STROKE) -> QPen:
    pen = QPen(colour, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _rect(x: float, y: float, w: float, h: float, r: float = 0.0) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def _circle(cx: float, cy: float, r: float) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), r, r)
    return path


def _line(painter: QPainter, colour: QColor, *points: tuple[float, float]) -> None:
    painter.setPen(_pen(painter, colour))
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(QPointF(*point))
    painter.drawPath(path)


# --------------------------------------------------------------------------- #
# icon drawings (24 x 24 viewport)
# --------------------------------------------------------------------------- #
def _draw_play(p: QPainter, c: QColor) -> None:
    path = QPainterPath()
    path.moveTo(8, 5.5)
    path.lineTo(18, 12)
    path.lineTo(8, 18.5)
    path.closeSubpath()
    p.setPen(_pen(p, c))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def _draw_stop(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_rect(6.5, 6.5, 11, 11, 2.5))


def _draw_restart(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    arc = QPainterPath()
    arc.arcMoveTo(QRectF(4.5, 4.5, 15, 15), -60)
    arc.arcTo(QRectF(4.5, 4.5, 15, 15), -60, 260)
    p.drawPath(arc)
    _line(p, c, (17.2, 4.6), (19.8, 7.6), (16.6, 9.2))


def _draw_kill(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_circle(12, 12, 7.2))
    _line(p, c, (7.4, 16.6), (16.6, 7.4))


def _draw_browser(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_circle(12, 12, 7.6))
    p.drawPath(_rect(4.4, 9.6, 15.2, 4.8, 0))
    _line(p, c, (12, 4.4), (12, 19.6))


def _draw_logs(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_rect(4.6, 5, 14.8, 14, 3))
    _line(p, c, (8.2, 10), (10.4, 12), (8.2, 14))
    _line(p, c, (12.4, 14), (15.8, 14))


def _draw_copy(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_rect(8.4, 8.4, 10, 10, 2.6))
    path = QPainterPath()
    path.moveTo(15.4, 5.6)
    path.lineTo(6.6, 5.6)
    path.arcTo(QRectF(5.4, 5.4, 2.4, 2.4), 180, -90)
    path.lineTo(5.6, 15.4)
    p.drawPath(path)


def _draw_import(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    _line(p, c, (12, 4.2), (12, 13.4))
    _line(p, c, (8.2, 10), (12, 13.8), (15.8, 10))
    _line(p, c, (4.8, 16.4), (4.8, 18.2), (19.2, 18.2), (19.2, 16.4))


def _draw_scan(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_circle(12, 12, 7.6))
    p.drawPath(_circle(12, 12, 3.6))
    p.drawPoint(QPointF(12, 12))
    _line(p, c, (12, 12), (17.4, 6.6))


def _draw_settings(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    _line(p, c, (4.4, 8.2), (19.6, 8.2))
    _line(p, c, (4.4, 15.8), (19.6, 15.8))
    p.drawPath(_circle(9.4, 8.2, 2.1))
    p.drawPath(_circle(15.2, 15.8, 2.1))


def _draw_plus(p: QPainter, c: QColor) -> None:
    _line(p, c, (12, 5.6), (12, 18.4))
    _line(p, c, (5.6, 12), (18.4, 12))


def _draw_minus(p: QPainter, c: QColor) -> None:
    _line(p, c, (5.6, 12), (18.4, 12))


def _draw_close(p: QPainter, c: QColor) -> None:
    _line(p, c, (6.4, 6.4), (17.6, 17.6))
    _line(p, c, (17.6, 6.4), (6.4, 17.6))


def _draw_chevron_down(p: QPainter, c: QColor) -> None:
    _line(p, c, (6.6, 9.6), (12, 15), (17.4, 9.6))


def _draw_chevron_up(p: QPainter, c: QColor) -> None:
    _line(p, c, (6.6, 14.4), (12, 9), (17.4, 14.4))


def _draw_check(p: QPainter, c: QColor) -> None:
    _line(p, c, (5.6, 12.6), (10.2, 17.2), (18.4, 7.2))


def _draw_warning(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    path = QPainterPath()
    path.moveTo(12, 4.6)
    path.lineTo(20, 18.4)
    path.lineTo(4, 18.4)
    path.closeSubpath()
    p.drawPath(path)
    _line(p, c, (12, 10), (12, 13.8))
    p.drawPoint(QPointF(12, 16))


def _draw_folder(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    path = QPainterPath()
    path.moveTo(4.4, 7.2)
    path.lineTo(9.6, 7.2)
    path.lineTo(11.4, 9.4)
    path.lineTo(19.6, 9.4)
    path.arcTo(QRectF(18.2, 9.4, 2.8, 2.8), 180, -90)
    path.lineTo(21, 17.6)
    path.arcTo(QRectF(19.6, 16.2, 2.8, 2.8), 90, -90)
    path.lineTo(5.8, 16.2)
    path.arcTo(QRectF(4.4, 14.8, 2.8, 2.8), 180, -90)
    path.lineTo(4.4, 8.6)
    path.arcTo(QRectF(4.4, 7.2, 2.8, 2.8), 90, -90)
    p.drawPath(path)


def _draw_refresh(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    arc = QPainterPath()
    arc.arcMoveTo(QRectF(5, 5, 14, 14), 40)
    arc.arcTo(QRectF(5, 5, 14, 14), 40, 280)
    p.drawPath(arc)
    _line(p, c, (16.4, 3.2), (19.4, 5.6), (16.6, 8.6))


def _draw_external(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_rect(4.6, 9.4, 9.8, 9.8, 2.6))
    _line(p, c, (11.6, 12.4), (19.4, 4.6))
    _line(p, c, (13.8, 4.6), (19.4, 4.6), (19.4, 10.2))


def _draw_trash(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    _line(p, c, (5, 7.2), (19, 7.2))
    _line(p, c, (9.4, 7.2), (9.4, 5.2), (14.6, 5.2), (14.6, 7.2))
    _line(p, c, (6.6, 7.2), (7.6, 19.2), (16.4, 19.2), (17.4, 7.2))
    _line(p, c, (10.4, 10.6), (10.4, 15.8))
    _line(p, c, (13.6, 10.6), (13.6, 15.8))


def _draw_pulse(p: QPainter, c: QColor) -> None:
    _line(p, c, (3.4, 12), (8, 12), (10.2, 6.4), (13.6, 17.6), (15.8, 12), (20.6, 12))


def _draw_port(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_rect(4.6, 7.4, 14.8, 9.2, 2.8))
    _line(p, c, (8.2, 10.8), (8.2, 13.2))
    _line(p, c, (11.2, 10.8), (11.2, 13.2))
    _line(p, c, (14.2, 10.8), (14.2, 13.2))


def _draw_search(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_circle(10.8, 10.8, 5.6))
    _line(p, c, (15, 15), (19.4, 19.4))


def _draw_bolt(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    path = QPainterPath()
    path.moveTo(13.2, 3.6)
    path.lineTo(6.6, 13.2)
    path.lineTo(11.2, 13.2)
    path.lineTo(10.2, 20.4)
    path.lineTo(17.4, 10.6)
    path.lineTo(12.6, 10.6)
    path.closeSubpath()
    p.drawPath(path)


def _draw_terminal(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(p, c))
    p.drawPath(_rect(4.4, 5.2, 15.2, 13.6, 3))
    _line(p, c, (7.8, 9.8), (10.4, 12), (7.8, 14.2))
    _line(p, c, (12.4, 14.4), (16.2, 14.4))


_DRAWERS = {
    "play": _draw_play,
    "stop": _draw_stop,
    "restart": _draw_restart,
    "kill": _draw_kill,
    "browser": _draw_browser,
    "logs": _draw_logs,
    "copy": _draw_copy,
    "import": _draw_import,
    "scan": _draw_scan,
    "settings": _draw_settings,
    "plus": _draw_plus,
    "minus": _draw_minus,
    "close": _draw_close,
    "chevron_down": _draw_chevron_down,
    "chevron_up": _draw_chevron_up,
    "chevron_up": _draw_chevron_up,
    "check": _draw_check,
    "warning": _draw_warning,
    "folder": _draw_folder,
    "refresh": _draw_refresh,
    "external": _draw_external,
    "trash": _draw_trash,
    "pulse": _draw_pulse,
    "port": _draw_port,
    "search": _draw_search,
    "bolt": _draw_bolt,
    "terminal": _draw_terminal,
}


# --------------------------------------------------------------------------- #
# public api
# --------------------------------------------------------------------------- #
def paint_icon(name: str, painter: QPainter, rect: QRectF, colour: QColor) -> None:
    """Paint *name* into *rect* with *colour* (used for custom widgets)."""
    drawer = _DRAWERS.get(name)
    if drawer is None:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.translate(rect.x(), rect.y())
    scale = min(rect.width(), rect.height()) / _GRID
    painter.scale(scale, scale)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    drawer(painter, colour)
    painter.restore()


@lru_cache(maxsize=256)
def _pixmap(name: str, size: int, colour: str) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    paint_icon(name, painter, QRectF(0, 0, size, size), QColor(colour))
    painter.end()
    return pixmap


def icon(name: str, size: int = 16, colour: str | QColor = "#A9A6A1") -> QIcon:
    """Cached :class:`QIcon` for *name*."""
    hex_colour = colour.name() if isinstance(colour, QColor) else str(colour)
    return QIcon(_pixmap(name, size, hex_colour))
