"""Quick port editor - the fast way out of a port conflict."""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from portpulse.models.service import ServiceConfig
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.number_input import NumberInput
from portpulse.ui.widgets.push_button import PushButton

__all__ = ["PortEditDialog"]


class PortEditDialog(QDialog):
    """Edit one service's port without opening the full project editor."""

    def __init__(
        self,
        palette: Palette,
        service: ServiceConfig,
        *,
        conflict: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self.service = service
        self.result_port: int | None = None
        self.restart_after = False

        self.setWindowTitle(tr("修改端口 · {name}", name=service.name))
        self.setModal(True)
        self.setMinimumWidth(430)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        title = QLabel((tr("端口冲突") if conflict else tr("修改端口")), self)
        title.setObjectName("CardTitle")
        root.addWidget(title)

        hint = QLabel(self)
        hint.setObjectName("HintLabel")
        hint.setWordWrap(True)
        if conflict:
            hint.setText(
                tr("端口 {port} 已被其他进程占用。\n", port=service.port)
                + tr("换一个端口即可启动，或到幽灵端口扫描器里查杀占用进程。")
            )
        else:
            hint.setText(tr("当前端口：{port}，修改后会写入项目配置。", port=service.port))
        root.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(12)
        label = QLabel(tr("新端口"), self)
        label.setProperty("role", "fieldLabel")
        label.setMinimumWidth(64)
        row.addWidget(label)
        self.input_port = NumberInput(
            self, palette=palette, minimum=1, maximum=65535, step=1, width=176
        )
        self.input_port.set_value(service.port)
        row.addWidget(self.input_port)
        row.addStretch(1)
        root.addLayout(row)

        self.chk_restart = QCheckBox(tr("保存后立即重启该服务"), self)
        self.chk_restart.setChecked(conflict)
        root.addWidget(self.chk_restart)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        btn_cancel = QPushButton(tr("取消"), self)
        btn_cancel.clicked.connect(self.reject)
        footer.addWidget(btn_cancel)
        footer.addStretch(1)
        btn_save = PushButton(tr("保存"), self, palette=palette, variant="accent")
        btn_save.clicked.connect(self._save)
        footer.addWidget(btn_save)
        root.addLayout(footer)

    # ------------------------------------------------------------------ #
    def _save(self) -> None:
        port = self.input_port.int_value()
        if not 1 <= port <= 65535:
            return
        self.result_port = port
        self.restart_after = self.chk_restart.isChecked()
        self.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._save()
            return
        super().keyPressEvent(event)
