"""System tray: quick status overview, one-click stop-all and quit.

Reliability notes (Windows + shell enhancers such as Windhawk):

* the popup is registered with ``QSystemTrayIcon.setContextMenu`` so the shell
  opens it on right click by itself - our own ``activated``-signal handling is
  unreliable under shell hooks (right click simply never arrives);
* the menu itself is painted by :class:`TrayMenu` (no theme API), so it cannot
  be rendered as a black box;
* single click / double click still try to open the main window, and the menu
  has an explicit "打开主窗口" entry as the guaranteed path.
"""

from __future__ import annotations

import traceback

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QSystemTrayIcon

from portpulse.ui.theme import Palette, status_color
from portpulse.ui.widgets.tray_menu import TrayMenu

__all__ = ["TrayController", "build_tray_icon"]


def build_tray_icon(palette: Palette, status: str = "stopped") -> QIcon:
    """Draw a simple app icon (rounded stone tile + pulse dot) at runtime."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(palette.surface))
    painter.setPen(QColor(palette.border_strong))
    painter.drawRoundedRect(4, 4, 56, 56, 16, 16)
    painter.setBrush(QColor(status_color(palette, status)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(22, 22, 20, 20)
    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    """Owns the :class:`QSystemTrayIcon` and its self painted popup menu."""

    showRequested = Signal()
    stopAllRequested = Signal()
    quitRequested = Signal()
    projectSelected = Signal(str)

    def __init__(self, palette: Palette, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._running: list[tuple[str, str, int]] = []

        self.tray = QSystemTrayIcon(parent)
        self.tray.setIcon(build_tray_icon(palette))
        self.tray.setToolTip("PortPulse")

        # self painted menu, but registered so the SHELL opens it on right click
        self.menu = TrayMenu(palette, None)
        self.menu.actionTriggered.connect(self._on_action)
        self.menu.rebuild([])
        self.tray.setContextMenu(self.menu)

        self.tray.activated.connect(self._on_activated)

    # ------------------------------------------------------------------ #
    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # Right click is handled by setContextMenu(); this covers clicks that
        # shell hooks do forward. Wrapped so a failure can never swallow input.
        try:
            if reason in (
                QSystemTrayIcon.ActivationReason.Trigger,
                QSystemTrayIcon.ActivationReason.DoubleClick,
                QSystemTrayIcon.ActivationReason.MiddleClick,
            ):
                self.showRequested.emit()
        except Exception:  # pragma: no cover - never lose the signal
            traceback.print_exc()

    def _on_action(self, action_id: str) -> None:
        try:
            if action_id == "show":
                self.showRequested.emit()
            elif action_id == "stop_all":
                self.stopAllRequested.emit()
            elif action_id == "quit":
                self.quitRequested.emit()
            elif action_id.startswith("project:"):
                self.projectSelected.emit(action_id.split(":", 1)[1])
        except Exception:  # pragma: no cover
            traceback.print_exc()

    # ------------------------------------------------------------------ #
    def show_message(self, title: str, message: str) -> None:
        self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 4000)

    def open_menu(self) -> None:
        """Open the popup at the cursor (fallback when right click is eaten)."""
        from PySide6.QtGui import QCursor

        self.menu.rebuild(self._running)
        self.menu.popup(QCursor.pos())

    def set_status(self, status: str) -> None:
        self.tray.setIcon(build_tray_icon(self._palette, status))

    def show(self) -> None:
        """Make the icon visible - without this call Windows shows nothing."""
        self.tray.show()

    def is_available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def set_running_projects(self, entries: list[tuple[str, str, int]]) -> None:
        """``[(project_id, display_name, running_count), ...]``."""
        self._running = list(entries)
        self.menu.rebuild(self._running)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.menu.set_palette(palette)
        self.set_status("stopped")

    def visible(self) -> bool:
        return self.tray.isVisible()

    def hide(self) -> None:
        self.menu.hide()
        self.tray.hide()
