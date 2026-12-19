"""Tray popup menu: system popup mechanics + self painted appearance.

Two hard requirements collide:

* the menu must **open** reliably - so it is a real :class:`QMenu` registered
  with ``QSystemTrayIcon.setContextMenu``, which the shell triggers itself;
* it must **look** right on machines with shell enhancers (Windhawk et al.)
  that hook the Windows theme APIs and render native menus black.

So we keep QMenu's event/popup logic but paint every pixel ourselves - no
theme API is involved in drawing.
"""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import QMenu, QWidget

from portpulse.ui.icons import paint_icon
from portpulse.ui.theme import Palette

__all__ = ["TrayMenu"]


class TrayMenu(QMenu):
    """QMenu whose items are painted by QPainter only."""

    actionTriggered = Signal(str)  # "show" | "stop_all" | "quit" | "project:<id>"

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._icons: dict[str, str] = {}
        self.setWindowFlags(
            self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    # ------------------------------------------------------------------ #
    def rebuild(self, running: list[tuple[str, str, int]]) -> None:
        """``[(project_id, name, running_count), ...]`` -> fresh menu content."""
        self.clear()
        self._icons.clear()
        self._add("show", tr("打开主窗口"), "external")
        if running:
            self.addSeparator()
            for project_id, name, count in running:
                self._add(
                    f"project:{project_id}",
                    tr("{name} · {count} 个服务运行中", name=name, count=count),
                    "pulse",
                )
        self.addSeparator()
        self._add("stop_all", tr("全部停止"), "stop")
        self._add("quit", tr("退出 PortPulse"), "close")

    def _add(self, action_id: str, label: str, icon_name: str) -> None:
        action = self.addAction(label)
        action.setData(action_id)
        self._icons[action_id] = icon_name
        action.triggered.connect(lambda _=False, aid=action_id: self._trigger(aid))

    def _trigger(self, action_id: str) -> None:
        self.actionTriggered.emit(action_id)

    # ------------------------------------------------------------------ #
    # self painting
    # ------------------------------------------------------------------ #
    def paintEvent(self, event) -> None:  # noqa: N802
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(palette.border_strong), 1))
        painter.setBrush(QColor(palette.surface))
        painter.drawRoundedRect(rect, 12, 12)

        active = self.activeAction()
        for action in self.actions():
            item_rect = QRectF(self.actionGeometry(action))
            if action.isSeparator():
                painter.setPen(QPen(QColor(palette.border), 1))
                y = item_rect.center().y()
                painter.drawLine(int(item_rect.left() + 12), int(y), int(item_rect.right() - 12), int(y))
                continue

            if action is active and action.isEnabled():
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(palette.surface_high))
                painter.drawRoundedRect(item_rect.adjusted(8, 2, -8, -2), 8, 8)

            icon_name = self._icons.get(action.data() or "")
            if icon_name:
                icon_size = 17
                icon_rect = QRectF(item_rect.left() + 14, item_rect.center().y() - icon_size / 2, icon_size, icon_size)
                colour = QColor(palette.text if action.isEnabled() else palette.text_faint)
                paint_icon(icon_name, painter, icon_rect, colour)

            text_colour = palette.text if action.isEnabled() else palette.text_faint
            painter.setPen(QPen(QColor(text_colour), 1))
            font = painter.font()
            font.setPointSize(14)
            painter.setFont(font)
            text_left = item_rect.left() + (42 if icon_name else 14)
            painter.drawText(
                QRectF(text_left, item_rect.top(), item_rect.width() - 56, item_rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                action.text(),
            )
        painter.end()

    def sizeHint(self) -> "QSize":  # noqa: N802
        from PySide6.QtCore import QSize

        base = super().sizeHint()
        return QSize(max(248, base.width()), base.height() + 10)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()
