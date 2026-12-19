"""Create / edit a workspace and its services (folder + script pickers)."""

from __future__ import annotations

from portpulse.i18n import tr

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from portpulse.errors import ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.service import SERVICE_TYPES, ServiceConfig
from portpulse.ui.theme import Palette

__all__ = ["ProjectDialog"]


class ProjectDialog(QDialog):
    """Modal editor returning a validated :class:`ProjectConfig`."""

    def __init__(
        self,
        palette: Palette,
        project: ProjectConfig | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._source = project
        self.result_project: ProjectConfig | None = None
        self.setWindowTitle(tr("编辑项目") if project else tr("新建项目"))
        self.setMinimumSize(880, 620)
        self.resize(940, 660)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(14)

        # ---- workspace header ------------------------------------------
        head = QFormLayout()
        head.setHorizontalSpacing(18)
        head.setVerticalSpacing(12)

        self.edit_name = QLineEdit(self)
        self.edit_name.setPlaceholderText(tr("例如 demo_lab"))
        head.addRow(tr("项目名称"), self.edit_name)

        root_row = QHBoxLayout()
        self.edit_root = QLineEdit(self)
        self.edit_root.setPlaceholderText(tr("工作区根目录（用于生成 .dev-runtime.json）"))
        root_row.addWidget(self.edit_root, 1)
        btn_root = QPushButton(tr("浏览…"), self)
        btn_root.clicked.connect(self._pick_root)
        root_row.addWidget(btn_root)
        head.addRow(tr("工作区目录"), root_row)
        root.addLayout(head)

        # ---- services ---------------------------------------------------
        body = QHBoxLayout()
        body.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(8)
        label = QLabel(tr("服务列表"), self)
        label.setObjectName("NavSectionLabel")
        left.addWidget(label)
        self.list_services = QListWidget(self)
        self.list_services.setMinimumWidth(210)
        self.list_services.currentRowChanged.connect(self._on_select_service)
        left.addWidget(self.list_services, 1)
        row = QHBoxLayout()
        btn_add = QPushButton(tr("添加"), self)
        btn_add.clicked.connect(self._add_service)
        row.addWidget(btn_add)
        btn_remove = QPushButton(tr("删除"), self)
        btn_remove.setProperty("variant", "danger")
        btn_remove.clicked.connect(self._remove_service)
        row.addWidget(btn_remove)
        left.addLayout(row)
        body.addLayout(left, 1)

        form_box = QFrame(self)
        form_box.setObjectName("SectionPanel")
        form = QFormLayout(form_box)
        form.setContentsMargins(20, 18, 20, 18)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)

        self.edit_service_name = QLineEdit(form_box)
        form.addRow(tr("服务名称"), self.edit_service_name)

        self.combo_type = QComboBox(form_box)
        for kind in SERVICE_TYPES:
            self.combo_type.addItem(kind, kind)
        form.addRow(tr("类型"), self.combo_type)

        cwd_row = QHBoxLayout()
        self.edit_cwd = QLineEdit(form_box)
        self.edit_cwd.setPlaceholderText(tr("服务工作目录"))
        cwd_row.addWidget(self.edit_cwd, 1)
        btn_cwd = QPushButton(tr("目录…"), form_box)
        btn_cwd.clicked.connect(self._pick_cwd)
        cwd_row.addWidget(btn_cwd)
        btn_script = QPushButton(tr("选择 .py/脚本…"), form_box)
        btn_script.clicked.connect(self._pick_script)
        cwd_row.addWidget(btn_script)
        form.addRow(tr("工作目录"), cwd_row)

        self.edit_command = QLineEdit(form_box)
        self.edit_command.setPlaceholderText(tr("例如 npm run dev 或 uvicorn app.main:app --port 8001"))
        form.addRow(tr("启动命令"), self.edit_command)

        port_row = QHBoxLayout()
        self.spin_port = QSpinBox(form_box)
        self.spin_port.setRange(1, 65535)
        self.spin_port.setValue(8000)
        port_row.addWidget(self.spin_port)
        port_row.addWidget(QLabel(tr("健康检查 URL（可选）"), form_box))
        self.edit_health = QLineEdit(form_box)
        self.edit_health.setPlaceholderText("http://127.0.0.1:8000/health")
        port_row.addWidget(self.edit_health, 1)
        form.addRow(tr("端口"), port_row)

        self.edit_env = QPlainTextEdit(form_box)
        self.edit_env.setPlaceholderText(tr("环境变量，每行一条 KEY=VALUE（可留空）"))
        self.edit_env.setFixedHeight(96)
        form.addRow(tr("环境变量"), self.edit_env)

        self.chk_browser = QCheckBox(tr("启动成功后自动打开浏览器"), form_box)
        form.addRow(tr("浏览器"), self.chk_browser)
        body.addWidget(form_box, 2)
        root.addLayout(body, 1)

        # ---- footer -----------------------------------------------------
        footer = QHBoxLayout()
        self.status = QLabel(" ", self)
        self.status.setObjectName("HintLabel")
        footer.addWidget(self.status, 1)
        btn_cancel = QPushButton(tr("取消"), self)
        btn_cancel.clicked.connect(self.reject)
        footer.addWidget(btn_cancel)
        btn_save = QPushButton(tr("保存"), self)
        btn_save.setProperty("variant", "accent")
        btn_save.clicked.connect(self._save)
        footer.addWidget(btn_save)
        root.addLayout(footer)

        # ---- state ------------------------------------------------------
        self._drafts: list[dict[str, object]] = []
        if project is not None:
            self.edit_name.setText(project.name)
            self.edit_root.setText(project.root_dir)
            self._drafts = [svc.to_dict() for svc in project.services]
            for index, draft in enumerate(self._drafts):
                self.list_services.addItem(
                    QListWidgetItem(str(draft["name"]) or tr("服务 {n}", n=index + 1))
                )
            if self._drafts:
                self.list_services.setCurrentRow(0)
        else:
            self._add_service()

    # ================================================================== #
    # pickers
    # ================================================================== #
    def _pick_root(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, tr("选择工作区根目录"), self.edit_root.text())
        if directory:
            self.edit_root.setText(directory)
            if not self.edit_name.text().strip():
                self.edit_name.setText(Path(directory).name)

    def _pick_cwd(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, tr("选择服务工作目录"), self.edit_cwd.text())
        if directory:
            self.edit_cwd.setText(directory)

    def _pick_script(self) -> None:
        start_dir = self.edit_cwd.text() or self.edit_root.text()
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("选择启动脚本"),
            start_dir,
            tr("脚本文件 (*.py *.js *.mjs *.cjs *.ps1 *.bat *.cmd *.sh);;所有文件 (*.*)"),
        )
        if not path:
            return
        script = Path(path)
        self.edit_cwd.setText(str(script.parent))
        suffix = script.suffix.lower()
        if suffix == ".py":
            runner = f'"{sys.executable}"'
            self.edit_command.setText(f'{runner} "{script}"')
        else:
            self.edit_command.setText(f'"{script}"')
        self.combo_type.setCurrentIndex(
            max(0, self.combo_type.findData("python" if suffix == ".py" else "node"))
        )

    # ================================================================== #
    # service list
    # ================================================================== #
    def _add_service(self) -> None:
        self._flush_current()
        root = self.edit_root.text().strip() or "."
        self._drafts.append(
            {
                "name": f"service{len(self._drafts)+1}",
                "type": "custom",
                "cwd": root,
                "command": "",
                "env": {},
                "port": 8000 + len(self._drafts),
                "health_url": None,
                "auto_open_browser": False,
            }
        )
        self.list_services.addItem(QListWidgetItem(str(self._drafts[-1]["name"])))
        self.list_services.setCurrentRow(len(self._drafts) - 1)

    def _remove_service(self) -> None:
        row = self.list_services.currentRow()
        if row < 0 or row >= len(self._drafts):
            return
        self._drafts.pop(row)
        self.list_services.takeItem(row)
        if self._drafts:
            self.list_services.setCurrentRow(min(row, len(self._drafts) - 1))

    def _on_select_service(self, row: int) -> None:
        if 0 <= row < len(self._drafts):
            self._load_draft(self._drafts[row])

    def _load_draft(self, draft: dict[str, object]) -> None:
        self.edit_service_name.setText(str(draft.get("name") or ""))
        self.combo_type.setCurrentIndex(max(0, self.combo_type.findData(str(draft.get("type") or "custom"))))
        self.edit_cwd.setText(str(draft.get("cwd") or ""))
        self.edit_command.setText(str(draft.get("command") or ""))
        self.spin_port.setValue(int(draft.get("port") or 8000))
        self.edit_health.setText(str(draft.get("health_url") or ""))
        self.chk_browser.setChecked(bool(draft.get("auto_open_browser")))
        env = draft.get("env") or {}
        self.edit_env.setPlainText(
            "\n".join(f"{key}={value}" for key, value in sorted(dict(env).items()))
        )

    def _flush_current(self) -> None:
        row = self.list_services.currentRow()
        if 0 <= row < len(self._drafts):
            self._drafts[row] = self._read_form()

    def _read_form(self) -> dict[str, object]:
        env: dict[str, str] = {}
        for line in self.edit_env.toPlainText().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
        health = self.edit_health.text().strip()
        return {
            "name": self.edit_service_name.text().strip(),
            "type": self.combo_type.currentData(),
            "cwd": self.edit_cwd.text().strip(),
            "command": self.edit_command.text().strip(),
            "env": env,
            "port": self.spin_port.value(),
            "health_url": health or None,
            "auto_open_browser": self.chk_browser.isChecked(),
        }

    # ================================================================== #
    # save
    # ================================================================== #
    def _save(self) -> None:
        self._flush_current()
        try:
            services = [ServiceConfig.from_dict(dict(draft)) for draft in self._drafts]
            if self._source is not None:
                project = ProjectConfig(
                    id=self._source.id,
                    name=self.edit_name.text(),
                    root_dir=self.edit_root.text(),
                    services=services,
                    created_at=self._source.created_at,
                    updated_at=self._source.updated_at,
                )
            else:
                project = ProjectConfig(
                    name=self.edit_name.text(),
                    root_dir=self.edit_root.text(),
                    services=services,
                )
            project.validate()
        except (ValidationError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, tr("无法保存"), str(exc))
            self.status.setText(f"⚠ {exc}")
            return
        self.result_project = project
        self.accept()
