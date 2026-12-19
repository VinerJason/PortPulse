"""Main workspace page: project header + Bento service cards + log console."""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from portpulse.core.log_buffer import LogLine
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceRuntime
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.flow_layout import FlowContainer, FlowLayout
from portpulse.ui.widgets.log_console import LogConsole
from portpulse.ui.widgets.push_button import PushButton
from portpulse.ui.widgets.service_card import ServiceCard

__all__ = ["ProjectPage"]


class ProjectPage(QWidget):
    startAllRequested = Signal(str)
    stopAllRequested = Signal(str)
    startServiceRequested = Signal(str, str)
    stopServiceRequested = Signal(str, str)
    restartServiceRequested = Signal(str, str)
    killServiceRequested = Signal(str, str)
    openBrowserRequested = Signal(str, str)
    editProjectRequested = Signal(str)
    addServiceRequested = Signal(str)
    importRequested = Signal()
    portEditRequested = Signal(str, str)  # project_id, service_id
    copyTextRequested = Signal(str)

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._project: ProjectConfig | None = None
        self._cards: dict[str, ServiceCard] = {}
        self._runtimes: dict[str, ServiceRuntime] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 20)
        root.setSpacing(16)

        # ---- header -----------------------------------------------------
        header = QHBoxLayout()
        header.setSpacing(16)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.title = QLabel(self)
        self.title.setObjectName("PageTitle")
        titles.addWidget(self.title)
        self.subtitle = QLabel(self)
        self.subtitle.setObjectName("PageSubtitle")
        self.subtitle.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        titles.addWidget(self.subtitle)
        header.addLayout(titles, 1)

        self.btn_start_all = PushButton(
            tr("启动全部"), self, palette=palette, variant="accent", icon_name="play"
        )
        self.btn_start_all.clicked.connect(lambda: self.startAllRequested.emit(self._pid()))
        header.addWidget(self.btn_start_all)

        self.btn_stop_all = PushButton(tr("停止全部"), self, palette=palette, icon_name="stop")
        self.btn_stop_all.clicked.connect(lambda: self.stopAllRequested.emit(self._pid()))
        header.addWidget(self.btn_stop_all)

        self.btn_copy_path = PushButton(
            "", self, palette=palette, variant="ghost", icon_name="copy"
        )
        self.btn_copy_path.setToolTip(tr("复制 .dev-runtime.json 的完整路径"))
        self.btn_copy_path.clicked.connect(self._copy_snapshot_path)
        header.addWidget(self.btn_copy_path)

        self.btn_edit = PushButton("", self, palette=palette, variant="ghost", icon_name="settings")
        self.btn_edit.setToolTip(tr("编辑项目"))
        self.btn_edit.clicked.connect(lambda: self.editProjectRequested.emit(self._pid()))
        header.addWidget(self.btn_edit)

        self.btn_import = PushButton("", self, palette=palette, variant="ghost", icon_name="import")
        self.btn_import.setToolTip(tr("智能导入项目"))
        self.btn_import.clicked.connect(self.importRequested.emit)
        header.addWidget(self.btn_import)

        self.btn_add = PushButton(tr("添加服务"), self, palette=palette, icon_name="plus")
        self.btn_add.clicked.connect(lambda: self.addServiceRequested.emit(self._pid()))
        header.addWidget(self.btn_add)
        root.addLayout(header)

        # ---- cards grid + log console (user resizable) --------------------
        from PySide6.QtWidgets import QSplitter

        self.splitter = QSplitter(Qt.Orientation.Vertical, self)
        self.splitter.setHandleWidth(6)
        self.splitter.setChildrenCollapsible(False)

        self.scroll = QScrollArea(self.splitter)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = FlowContainer(self.scroll)
        self.grid = FlowLayout(self.container, spacing=18)
        self.grid.setContentsMargins(0, 4, 4, 4)
        self.container.setLayout(self.grid)
        self.scroll.setWidget(self.container)

        self.empty_label = QLabel(
            tr("该项目还没有配置服务。\n点击右上角「智能导入」自动识别，或用「添加服务」手动填写。"),
            self.splitter,
        )
        self.empty_label.setObjectName("HintLabel")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.logs = LogConsole(palette, self.splitter)
        self.logs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.splitter.addWidget(self.scroll)
        self.splitter.addWidget(self.logs)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([640, 280])
        root.addWidget(self.splitter, 1)

    # ------------------------------------------------------------------ #
    def _pid(self) -> str:
        return self._project.id if self._project else ""

    def _copy_snapshot_path(self) -> None:
        if self._project is None:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(str(self._project.runtime_file))

    # ------------------------------------------------------------------ #
    def set_project(self, project: ProjectConfig, runtimes: dict[str, ServiceRuntime]) -> None:
        self._project = project
        self.title.setText(project.name)
        self.subtitle.setText(f"{project.root_path.as_posix()}  ·  {project.runtime_file.name}")
        self.subtitle.setToolTip(str(project.runtime_file))

        keep = {svc.id for svc in project.services}
        for service_id in list(self._cards):
            if service_id not in keep:
                card = self._cards.pop(service_id)
                self.grid.removeWidget(card)
                card.deleteLater()

        for service in project.services:
            runtime = runtimes.get(service.id) or ServiceRuntime(
                name=service.name,
                type=service.type,
                port=service.port,
                cwd=service.cwd,
                entry=service.command,
            )
            self._runtimes[service.id] = runtime
            card = self._cards.get(service.id)
            if card is None:
                card = ServiceCard(service.id, runtime, self._palette, self.container)
                self._connect_card(card)
                self._cards[service.id] = card
                self.grid.addWidget(card)
            else:
                card.set_runtime(runtime)

        self.empty_label.setVisible(not project.services)
        self.scroll.setVisible(bool(project.services))
        self.logs.set_services([(svc.id, svc.name) for svc in project.services])
        self._sync_splitter()

    def _sync_splitter(self) -> None:
        """Keep the card area dominant; the log panel gets at least a quarter.

        Applied once - afterwards the user owns the splitter position.
        """
        if getattr(self, "_splitter_ready", False):
            return
        self._splitter_ready = True
        if not self._project or not self._project.services:
            self.splitter.setSizes([200, 320])
            return
        total = max(600, self.height() - 120)
        self.splitter.setSizes([int(total * 0.66), int(total * 0.34)])

    def _connect_card(self, card: ServiceCard) -> None:
        pid = lambda: self._pid()  # noqa: E731
        card.startRequested.connect(lambda sid: self.startServiceRequested.emit(pid(), sid))
        card.stopRequested.connect(lambda sid: self.stopServiceRequested.emit(pid(), sid))
        card.restartRequested.connect(lambda sid: self.restartServiceRequested.emit(pid(), sid))
        card.killRequested.connect(lambda sid: self.killServiceRequested.emit(pid(), sid))
        card.openBrowserRequested.connect(lambda sid: self.openBrowserRequested.emit(pid(), sid))
        card.showLogsRequested.connect(lambda sid: self.logs.focus_service(sid))
        card.portEditRequested.connect(lambda sid: self.portEditRequested.emit(pid(), sid))
        card.copyTextRequested.connect(self.copyTextRequested.emit)

    # ------------------------------------------------------------------ #
    def update_runtime(self, service_id: str, runtime: ServiceRuntime) -> None:
        self._runtimes[service_id] = runtime
        card = self._cards.get(service_id)
        if card is not None:
            card.set_runtime(runtime)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        for card in self._cards.values():
            card.set_palette(palette)
        for button in self.findChildren(PushButton):
            button.set_palette(palette)
        self.logs.set_palette(palette)

    @property
    def log_console(self) -> LogConsole:
        return self.logs

    @property
    def project(self) -> ProjectConfig | None:
        return self._project
