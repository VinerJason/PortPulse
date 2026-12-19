"""Left navigation: workspace list with status dots + global actions."""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from portpulse.models.project import ProjectConfig
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.push_button import PushButton
from portpulse.ui.widgets.status_dot import StatusDot, status_label

__all__ = ["NavItem", "NavPanel"]


class NavItem(QFrame):
    """One workspace entry in the sidebar."""

    clicked = Signal(str)

    def __init__(
        self,
        project: ProjectConfig,
        palette: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.project_id = project.id
        self._palette = palette
        self.setObjectName("NavItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(10)

        self.dot = StatusDot(palette, self, size=10)
        row.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)

        column = QVBoxLayout()
        column.setSpacing(2)
        self.title = QLabel(project.name, self)
        self.title.setObjectName("NavItemTitle")
        column.addWidget(self.title)
        self.meta = QLabel(self)
        self.meta.setObjectName("NavItemMeta")
        column.addWidget(self.meta)
        row.addLayout(column, 1)

        self.set_state("stopped", 0, len(project.services))

    def set_state(self, status: str, running: int = 0, total: int = 0) -> None:
        """Aggregate status of the workspace (running/partial/stopped/error)."""
        self.dot.set_status(status)
        summary = {
            "running": tr("{running}/{total} 运行中", running=running, total=total),
            "partial": tr("{running}/{total} 部分运行", running=running, total=total),
            "starting": tr("正在启动…"),
            "stopping": tr("正在停止…"),
            "error": status_label("error"),
            "stopped": tr("已停止"),
        }.get(status, status_label(status))
        self.meta.setText(summary)

    def set_active(self, active: bool) -> None:
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.project_id)
        super().mouseReleaseEvent(event)


class NavPanel(QFrame):
    """Sidebar container."""

    projectSelected = Signal(str)
    importRequested = Signal()
    ghostPortsRequested = Signal()
    settingsRequested = Signal()

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self.setObjectName("NavPanel")
        self.setFixedWidth(272)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 22, 18, 18)
        root.setSpacing(6)

        title = QLabel("PortPulse", self)
        title.setObjectName("AppTitle")
        root.addWidget(title)
        subtitle = QLabel(tr("本地多项目进程与端口管理器"), self)
        subtitle.setObjectName("AppSubtitle")
        root.addWidget(subtitle)
        root.addSpacing(18)

        section = QLabel(tr("工 作 区"), self)
        section.setObjectName("NavSectionLabel")
        root.addWidget(section)

        self.list_layout = QVBoxLayout()
        self.list_layout.setSpacing(6)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        root.addLayout(self.list_layout)

        self.empty_label = QLabel(tr("还没有项目\n点击下方「设置」导入或新建"), self)
        self.empty_label.setObjectName("HintLabel")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.empty_label)

        root.addStretch(1)

        self.btn_import = PushButton(
            tr("＋ 智能导入项目"), self, palette=palette, variant="accent"
        )
        self.btn_import.setToolTip(tr("选择项目文件夹，自动识别其中的服务并生成配置"))
        self.btn_import.clicked.connect(self.importRequested.emit)
        root.addWidget(self.btn_import)

        self.btn_ghost = QPushButton(tr("幽灵端口扫描器"), self)
        self.btn_ghost.setToolTip(tr("扫描 3000~9999 端口上残留的 LISTEN 进程"))
        self.btn_ghost.clicked.connect(self.ghostPortsRequested.emit)
        root.addWidget(self.btn_ghost)

        self.btn_settings = QPushButton(tr("全局设置"), self)
        self.btn_settings.clicked.connect(self.settingsRequested.emit)
        root.addWidget(self.btn_settings)

        self._items: dict[str, NavItem] = {}

    # ------------------------------------------------------------------ #
    def set_projects(self, projects: list[ProjectConfig]) -> None:
        keep = {project.id for project in projects}
        for project_id in list(self._items):
            if project_id not in keep:
                item = self._items.pop(project_id)
                self.list_layout.removeWidget(item)
                item.deleteLater()
        for project in projects:
            item = self._items.get(project.id)
            if item is None:
                item = NavItem(project, self._palette, self)
                item.clicked.connect(self.projectSelected.emit)
                self._items[project.id] = item
                self.list_layout.addWidget(item)
        self.empty_label.setVisible(not projects)

    def set_project_state(self, project_id: str, status: str, running: int, total: int) -> None:
        item = self._items.get(project_id)
        if item is not None:
            item.set_state(status, running, total)

    def set_active(self, project_id: str | None) -> None:
        for key, item in self._items.items():
            item.set_active(key == project_id)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        for item in self._items.values():
            item.dot.set_palette(palette)
