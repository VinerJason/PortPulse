"""Ghost port scanner page: LISTEN processes on 3000~9999 with one-click kill."""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from portpulse.core.port_utils import Listener
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.push_button import PushButton

__all__ = ["GhostPortsPage"]


class GhostPortsPage(QWidget):
    scanRequested = Signal(int, int)
    killRequested = Signal(int)

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._rows: list[Listener] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(16)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(4)
        title = QLabel(tr("幽灵端口扫描器"), self)
        title.setObjectName("PageTitle")
        titles.addWidget(title)
        subtitle = QLabel(tr("扫描本机处于 LISTEN 状态的残留进程，支持一键查杀"), self)
        subtitle.setObjectName("PageSubtitle")
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)

        header.addWidget(QLabel(tr("端口范围"), self))
        self.spin_start = QSpinBox(self)
        self.spin_start.setRange(1, 65535)
        self.spin_start.setValue(3000)
        header.addWidget(self.spin_start)
        header.addWidget(QLabel("—", self))
        self.spin_end = QSpinBox(self)
        self.spin_end.setRange(1, 65535)
        self.spin_end.setValue(9999)
        header.addWidget(self.spin_end)

        self.btn_scan = PushButton(tr("扫描"), self, palette=palette, variant="accent")
        self.btn_scan.clicked.connect(self._on_scan)
        header.addWidget(self.btn_scan)
        root.addLayout(header)

        self.status = QLabel(tr("尚未扫描"), self)
        self.status.setObjectName("HintLabel")
        root.addWidget(self.status)

        self.table = QTableWidget(0, 5, self)
        self.table.setHorizontalHeaderLabels([tr("端口"), "PID", tr("进程"), tr("命令行"), tr("操作")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setWordWrap(False)
        root.addWidget(self.table, 1)

        self.empty = QLabel(tr("扫描范围内没有发现 LISTEN 进程"), self)
        self.empty.setObjectName("HintLabel")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setVisible(False)
        root.addWidget(self.empty)

    # ------------------------------------------------------------------ #
    def _on_scan(self) -> None:
        start = self.spin_start.value()
        end = max(start, self.spin_end.value())
        self.status.setText(tr("扫描中…"))
        self.scanRequested.emit(start, end)

    def set_results(self, listeners: list[Listener]) -> None:
        self._rows = listeners
        self.table.setRowCount(len(listeners))
        for row, item in enumerate(listeners):
            self.table.setItem(row, 0, _text(str(item.port)))
            self.table.setItem(row, 1, _text(str(item.pid or "?")))
            self.table.setItem(row, 2, _text(item.name or "unknown"))
            self.table.setItem(row, 3, _text(item.cmdline or ""))
            kill = PushButton(tr("强杀"), self.table, palette=self._palette, variant="danger", small=True)
            kill.clicked.connect(lambda _=False, port=item.port: self.killRequested.emit(port))
            self.table.setCellWidget(row, 4, kill)
        self.status.setText(tr("发现 {n} 个 LISTEN 进程", n=len(listeners)))
        self.empty.setVisible(not listeners)

    def set_busy(self, busy: bool) -> None:
        self.btn_scan.setEnabled(not busy)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        for button in self.findChildren(PushButton):
            button.set_palette(palette)


def _text(value: str) -> QTableWidgetItem:
    item = QTableWidgetItem(value)
    item.setToolTip(value)
    return item
