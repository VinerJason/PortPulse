"""Smart import wizard: pick a folder -> auto detect services -> create project.

This replaces the painful manual setup: PortPulse looks at ``package.json``,
``manage.py``, FastAPI entry points and ``Procfile`` inside the folder and
proposes ready-to-run services that the user only has to confirm.
"""

from __future__ import annotations

from portpulse.i18n import tr

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from portpulse.core.discovery import DiscoveredService, discover_services
from portpulse.errors import ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.service import ServiceConfig
from portpulse.ui.theme import Palette, card_shadow

__all__ = ["ImportWizardDialog"]

_TYPE_CHOICES = ("fastapi", "nextjs", "python", "node", "custom")
_COLUMNS = (tr("使用"), tr("服务名称"), tr("启动命令"), tr("端口"), tr("类型"), tr("识别依据"))


class ImportWizardDialog(QDialog):
    """Two step import: choose folder, confirm the detected services."""

    projectCreated = Signal(object)  # ProjectConfig

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._rows: list[DiscoveredService] = []
        self.result_project: ProjectConfig | None = None

        self.setWindowTitle(tr("智能导入项目"))
        self.setMinimumSize(940, 620)
        self.resize(1000, 660)

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 26, 22)
        root.setSpacing(16)

        self.stack = QStackedWidget(self)
        self.stack.addWidget(self._build_pick_page())
        self.stack.addWidget(self._build_result_page())
        root.addWidget(self.stack, 1)

        footer = QHBoxLayout()
        self.status = QLabel(" ", self)
        self.status.setObjectName("HintLabel")
        footer.addWidget(self.status, 1)
        self.btn_back = QPushButton(tr("上一步"), self)
        self.btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        self.btn_back.setVisible(False)
        footer.addWidget(self.btn_back)
        self.btn_cancel = QPushButton(tr("取消"), self)
        self.btn_cancel.clicked.connect(self.reject)
        footer.addWidget(self.btn_cancel)
        self.btn_next = QPushButton(tr("开始扫描"), self)
        self.btn_next.setProperty("variant", "accent")
        self.btn_next.clicked.connect(self._on_next)
        footer.addWidget(self.btn_next)
        root.addLayout(footer)

    # ================================================================== #
    # page 1: pick a folder
    # ================================================================== #
    def _build_pick_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 60, 40, 20)
        layout.setSpacing(18)

        title = QLabel(tr("把项目文件夹交给 PortPulse"), page)
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        hint = QLabel(
            tr("选择项目根目录后，PortPulse 会自动扫描其中的服务并生成启动配置：\n")
            + tr("· package.json（npm / pnpm / yarn 的 dev、start 脚本）\n")
            + tr("· manage.py（Django）、FastAPI 入口（uvicorn）、Procfile\n")
            + tr("扫描只读取文件，不会修改你的项目。"),
            page,
        )
        hint.setObjectName("HintLabel")
        hint.setStyleSheet("font-size: 15px; line-height: 26px;")
        layout.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.edit_folder = QLineEdit(page)
        self.edit_folder.setPlaceholderText(tr("例如 C:/Users/<user>/Projects/my-app"))
        self.edit_folder.setClearButtonEnabled(True)
        row.addWidget(self.edit_folder, 1)
        btn_browse = QPushButton(tr("浏览…"), page)
        btn_browse.clicked.connect(self._pick_folder)
        row.addWidget(btn_browse)
        layout.addLayout(row)

        self.pick_status = QLabel(" ", page)
        self.pick_status.setObjectName("HintLabel")
        layout.addWidget(self.pick_status)
        layout.addStretch(1)
        return page

    def _pick_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, tr("选择项目文件夹"), self.edit_folder.text() or str(Path.home())
        )
        if folder:
            self.edit_folder.setText(folder)

    # ================================================================== #
    # page 2: confirm the detected services
    # ================================================================== #
    def _build_result_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setSpacing(14)

        name_row = QHBoxLayout()
        name_row.setSpacing(12)
        label = QLabel(tr("项目名称"), page)
        label.setObjectName("fieldLabel")
        label.setProperty("role", "fieldLabel")
        label.setMinimumWidth(88)
        name_row.addWidget(label)
        self.edit_name = QLineEdit(page)
        self.edit_name.setPlaceholderText(tr("工作区名称，例如 my-app"))
        name_row.addWidget(self.edit_name, 1)
        self.btn_rescan = QPushButton(tr("重新扫描"), page)
        self.btn_rescan.setProperty("variant", "ghost")
        self.btn_rescan.clicked.connect(self._scan)
        name_row.addWidget(self.btn_rescan)
        layout.addLayout(name_row)

        self.summary = QLabel(" ", page)
        self.summary.setObjectName("HintLabel")
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, len(_COLUMNS), page)
        self.table.setHorizontalHeaderLabels(list(_COLUMNS))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(46)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(320)
        self._column_defaults()
        layout.addWidget(self.table, 1)

        self.empty = QLabel(
            tr("没有识别到可运行的服务。\n可以回到上一步换一个目录，或点击「手动添加服务」。"),
            page,
        )
        self.empty.setObjectName("HintLabel")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setVisible(False)
        layout.addWidget(self.empty)

        btn_row = QHBoxLayout()
        btn_add = QPushButton(tr("手动添加服务"), page)
        btn_add.setProperty("variant", "ghost")
        btn_add.clicked.connect(self._add_manual_row)
        btn_row.addWidget(btn_add)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)
        return page

    # ================================================================== #
    # actions
    # ================================================================== #
    def _on_next(self) -> None:
        if self.stack.currentIndex() == 0:
            self._scan()
            return
        self._create_project()

    def _scan(self) -> None:
        folder = self.edit_folder.text().strip()
        if not folder:
            self.pick_status.setText(tr("⚠ 请先选择项目文件夹"))
            return
        if not Path(folder).expanduser().is_dir():
            self.pick_status.setText(tr("⚠ 目录不存在，请重新选择"))
            return

        self._rows = discover_services(folder)
        self.edit_name.setText(Path(folder).name)
        self._fill_table()
        self.summary.setText(
                tr(
                    "识别到 {n} 个服务 · 源目录 {folder} —— 请确认名称、命令与端口",
                    n=len(self._rows),
                    folder=folder,
                )
        )
        self.pick_status.setText(" ")
        self.btn_back.setVisible(True)
        self.btn_next.setText(tr("创建项目"))
        self.stack.setCurrentIndex(1)

    def _column_defaults(self) -> None:
        """Cell widgets do not drive the header size hint - set explicit widths."""
        self.table.setColumnWidth(0, 62)  # 使用
        self.table.setColumnWidth(3, 110)  # 端口
        self.table.setColumnWidth(4, 118)  # 类型

    def _fill_table(self) -> None:
        self.table.setRowCount(len(self._rows))
        for row, service in enumerate(self._rows):
            check = QCheckBox(self.table)
            check.setChecked(True)
            check.setStyleSheet("margin-left: 10px;")
            holder = QWidget(self.table)
            holder_layout = QHBoxLayout(holder)
            holder_layout.setContentsMargins(8, 0, 0, 0)
            holder_layout.addWidget(check)
            self.table.setCellWidget(row, 0, holder)

            name_item = QTableWidgetItem(service.name)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(row, 2, QTableWidgetItem(service.command))

            port = QSpinBox(self.table)
            port.setRange(1, 65535)
            port.setValue(service.port)
            port.setMinimumHeight(34)
            self.table.setCellWidget(row, 3, port)

            kind = QComboBox(self.table)
            kind.setMinimumHeight(34)
            for choice in _TYPE_CHOICES:
                kind.addItem(choice, choice)
            index = kind.findData(service.type)
            kind.setCurrentIndex(index if index >= 0 else _TYPE_CHOICES.index("custom"))
            self.table.setCellWidget(row, 4, kind)

            reason = QTableWidgetItem(service.reason)
            reason.setFlags(reason.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 5, reason)

        self.empty.setVisible(not self._rows)
        self.table.setVisible(bool(self._rows))
        self._column_defaults()

    def _add_manual_row(self) -> None:
        folder = self.edit_folder.text().strip() or "."
        self._rows.append(
            DiscoveredService(
                name="service",
                cwd=folder,
                command="",
                port=8000,
                type="custom",
                reason=tr("手动添加"),
                confidence="medium",
            )
        )
        self._fill_table()

    def _create_project(self) -> None:
        services: list[ServiceConfig] = []
        for row, base in enumerate(self._rows):
            holder = self.table.cellWidget(row, 0)
            check = holder.findChild(QCheckBox) if holder is not None else None
            if check is not None and not check.isChecked():
                continue
            name_item = self.table.item(row, 1)
            command_item = self.table.item(row, 2)
            port_widget = self.table.cellWidget(row, 3)
            kind_widget = self.table.cellWidget(row, 4)
            services.append(
                ServiceConfig.from_dict(
                    {
                        "name": (name_item.text() if name_item else base.name).strip(),
                        "command": (command_item.text() if command_item else base.command).strip(),
                        "cwd": base.cwd,
                        "port": port_widget.value() if isinstance(port_widget, QSpinBox) else base.port,
                        "type": kind_widget.currentData()
                        if isinstance(kind_widget, QComboBox)
                        else base.type,
                    }
                )
            )

        if not services:
            QMessageBox.warning(self, tr("无法创建"), tr("至少保留一个已勾选的服务。"))
            return

        try:
            project = ProjectConfig(
                name=self.edit_name.text().strip(),
                root_dir=self.edit_folder.text().strip(),
                services=services,
            ).validate()
        except (ValidationError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, tr("无法创建"), str(exc))
            self.status.setText(f"⚠ {exc}")
            return

        self.result_project = project
        self.projectCreated.emit(project)
        self.accept()
