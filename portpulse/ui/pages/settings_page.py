"""Global settings: appearance, behaviour, scanner, data locations, about."""

from __future__ import annotations

from portpulse.i18n import set_language, tr

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from portpulse.core.app_settings import FONT_SIZES, LOG_LINE_CHOICES, AppSettings
from portpulse.core.autostart import is_enabled as autostart_enabled
from portpulse.core.paths import PortPulsePaths
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.number_input import NumberInput
from portpulse.ui.widgets.push_button import PushButton
from portpulse.ui.widgets.switch import SwitchButton

__all__ = ["SettingsPage"]


class SettingsPage(QWidget):
    """Preferences editor writing straight into :class:`AppSettings`."""

    changed = Signal()
    themeChanged = Signal(str)
    languageChanged = Signal(str)
    fontSizeChanged = Signal(int)
    fontsChanged = Signal()
    fontDownloadRequested = Signal()
    importRequested = Signal()
    exportRequested = Signal()
    aboutRequested = Signal()
    forceQuitRequested = Signal()

    def __init__(
        self,
        settings: AppSettings,
        palette: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self._palette = palette
        self._font_status = tr("系统字体")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 20)
        outer.setSpacing(14)

        title = QLabel(tr("全局设置"), self)
        title.setObjectName("PageTitle")
        outer.addWidget(title)
        subtitle = QLabel(tr("外观、行为、端口扫描与数据目录"), self)
        subtitle.setObjectName("PageSubtitle")
        outer.addWidget(subtitle)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget(scroll)
        stack = QVBoxLayout(container)
        stack.setContentsMargins(0, 0, 8, 0)
        stack.setSpacing(18)

        stack.addWidget(self._build_appearance())
        stack.addWidget(self._build_behaviour())
        stack.addWidget(self._build_scanner())
        stack.addWidget(self._build_data())
        stack.addWidget(self._build_about())
        stack.addStretch(1)

        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

    # ================================================================== #
    # sections
    # ================================================================== #
    def _panel(self, heading: str) -> tuple[QFrame, QFormLayout]:
        panel = QFrame(self)
        panel.setObjectName("SectionPanel")
        layout = QFormLayout(panel)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setHorizontalSpacing(24)
        layout.setVerticalSpacing(14)
        layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        header = QLabel(heading, panel)
        header.setObjectName("NavSectionLabel")
        header.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addRow(header)
        return panel, layout

    def _label(self, text: str) -> QLabel:
        label = QLabel(text, self)
        label.setProperty("role", "fieldLabel")
        label.setMinimumWidth(132)
        return label

    def _save(self) -> None:
        self.settings.normalise()
        self.settings.save()
        self.changed.emit()

    # ------------------------------------------------------------------ #
    def _build_appearance(self) -> QFrame:
        panel, form = self._panel(tr("外 观"))

        self.combo_theme = QComboBox(panel)
        self.combo_theme.addItem(tr("深色（默认 · 护眼）"), "dark")
        self.combo_theme.addItem(tr("浅色"), "light")
        self.combo_theme.setCurrentIndex(0 if self.settings.theme == "dark" else 1)
        self.combo_theme.currentIndexChanged.connect(self._on_theme)
        form.addRow(self._label(tr("主题")), self.combo_theme)

        self.combo_language = QComboBox(panel)
        self.combo_language.addItem("中文", "zh")
        self.combo_language.addItem("English", "en")
        self.combo_language.setCurrentIndex(0 if self.settings.language == "zh" else 1)
        self.combo_language.currentIndexChanged.connect(self._on_language)
        form.addRow(self._label(tr("界面语言")), self.combo_language)

        self.combo_font_size = QComboBox(panel)
        for size in FONT_SIZES:
            self.combo_font_size.addItem(f"{size} px", size)
        self.combo_font_size.setCurrentIndex(max(0, FONT_SIZES.index(self.settings.font_size)))
        self.combo_font_size.currentIndexChanged.connect(self._on_font_size)
        form.addRow(self._label(tr("基础字号")), self.combo_font_size)

        font_row = QWidget(panel)
        font_layout = QHBoxLayout(font_row)
        font_layout.setContentsMargins(0, 0, 0, 0)
        font_layout.setSpacing(10)
        self.lbl_font_status = QLabel(self._font_status, font_row)
        self.lbl_font_status.setObjectName("HintLabel")
        font_layout.addWidget(self.lbl_font_status, 1)
        btn_download = PushButton(
            tr("下载 / 更新字体"), font_row, palette=self._palette, small=True
        )
        btn_download.clicked.connect(self.fontDownloadRequested.emit)
        font_layout.addWidget(btn_download)
        form.addRow(self._label(tr("界面字体")), font_row)

        self.switch_webfonts = SwitchButton(panel, palette=self._palette)
        self.switch_webfonts.setChecked(self.settings.use_webfonts)
        self.switch_webfonts.toggled.connect(self._on_webfonts)
        form.addRow(self._label(tr("使用网络字体")), self.switch_webfonts)

        # proxy: just a port by default, full URL behind "advanced"
        proxy_row = QWidget(panel)
        proxy_layout = QHBoxLayout(proxy_row)
        proxy_layout.setContentsMargins(0, 0, 0, 0)
        proxy_layout.setSpacing(10)
        self.input_proxy_port = NumberInput(
            proxy_row, palette=self._palette, minimum=1, maximum=65535, width=150
        )
        self.input_proxy_port.set_value(self._proxy_port())
        self.input_proxy_port.valueChanged.connect(self._on_proxy_port)
        proxy_layout.addWidget(self.input_proxy_port)
        self.btn_proxy_advanced = PushButton(
            tr("高级…"), proxy_row, palette=self._palette, variant="ghost", small=True
        )
        self.btn_proxy_advanced.setToolTip(tr("配置完整代理地址（socks5://、带账号密码等）"))
        self.btn_proxy_advanced.clicked.connect(self._toggle_proxy_advanced)
        proxy_layout.addWidget(self.btn_proxy_advanced)
        proxy_layout.addStretch(1)
        form.addRow(self._label(tr("下载代理端口")), proxy_row)

        self.edit_proxy = QLineEdit(panel)
        self.edit_proxy.setText(self.settings.font_proxy)
        self.edit_proxy.setPlaceholderText(tr("例如 http://127.0.0.1:7890 或 socks5://user:pass@host:port"))
        self.edit_proxy.editingFinished.connect(self._on_proxy)
        self.edit_proxy.setVisible(False)
        form.addRow(self._label(tr("完整代理地址")), self.edit_proxy)
        return panel

    def _build_behaviour(self) -> QFrame:
        panel, form = self._panel(tr("行 为"))

        self.switch_tray = SwitchButton(panel, palette=self._palette)
        self.switch_tray.setChecked(self.settings.close_to_tray)
        self.switch_tray.toggled.connect(self._on_tray)
        form.addRow(self._label(tr("关闭到托盘")), self.switch_tray)

        self.switch_autostart = SwitchButton(panel, palette=self._palette)
        self.switch_autostart.setChecked(autostart_enabled())
        self.switch_autostart.toggled.connect(self._on_autostart)
        form.addRow(self._label(tr("开机自动启动")), self.switch_autostart)

        self.input_interval = NumberInput(
            panel, palette=self._palette, minimum=5, maximum=600, step=5,
            suffix=tr(" 秒"), width=180,
        )
        self.input_interval.set_value(self.settings.check_interval)
        self.input_interval.valueChanged.connect(self._on_interval)
        form.addRow(self._label(tr("运行巡检间隔")), self.input_interval)

        self.input_start_timeout = NumberInput(
            panel, palette=self._palette, minimum=3, maximum=600, step=5,
            suffix=tr(" 秒"), width=180,
        )
        self.input_start_timeout.set_value(self.settings.start_timeout)
        self.input_start_timeout.valueChanged.connect(self._on_start_timeout)
        form.addRow(self._label(tr("启动等待超时")), self.input_start_timeout)
        hint = QLabel(tr("启动服务时等待端口监听的时间；与巡检间隔无关，超时只是提示「启动中」，不会误判报错。"), panel)
        hint.setObjectName("HintLabel")
        hint.setWordWrap(True)
        form.addRow("", hint)

        self.combo_gitignore = QComboBox(panel)
        self.combo_gitignore.addItem(tr("自动追加到 .gitignore"), "append")
        self.combo_gitignore.addItem(tr("每次询问"), "prompt")
        self.combo_gitignore.addItem(tr("不处理"), "off")
        index = self.combo_gitignore.findData(self.settings.gitignore_mode)
        self.combo_gitignore.setCurrentIndex(index if index >= 0 else 1)
        self.combo_gitignore.currentIndexChanged.connect(self._on_gitignore)
        form.addRow(self._label(".dev-runtime.json"), self.combo_gitignore)

        self.combo_log_lines = QComboBox(panel)
        for value in LOG_LINE_CHOICES:
            self.combo_log_lines.addItem(tr("{value} 行", value=value), value)
        self.combo_log_lines.setCurrentIndex(
            max(0, LOG_LINE_CHOICES.index(self.settings.log_lines))
        )
        self.combo_log_lines.currentIndexChanged.connect(self._on_log_lines)
        form.addRow(self._label(tr("日志保留行数")), self.combo_log_lines)
        return panel

    def _build_scanner(self) -> QFrame:
        panel, form = self._panel(tr("端 口 扫 描"))

        row = QWidget(panel)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.input_scan_start = NumberInput(
            row, palette=self._palette, minimum=1, maximum=65535, width=140
        )
        self.input_scan_start.set_value(self.settings.port_scan_start)
        layout.addWidget(self.input_scan_start)
        layout.addWidget(QLabel("—", row))
        self.input_scan_end = NumberInput(
            row, palette=self._palette, minimum=1, maximum=65535, width=140
        )
        self.input_scan_end.set_value(self.settings.port_scan_end)
        layout.addWidget(self.input_scan_end)
        layout.addStretch(1)
        self.input_scan_start.valueChanged.connect(self._on_scan_range)
        self.input_scan_end.valueChanged.connect(self._on_scan_range)
        form.addRow(self._label(tr("扫描范围")), row)

        hint = QLabel(tr("幽灵端口扫描器会列出该范围内处于 LISTEN 状态的进程。"), panel)
        hint.setObjectName("HintLabel")
        form.addRow("", hint)
        return panel

    def _build_data(self) -> QFrame:
        panel, form = self._panel(tr("数 据 与 目 录"))

        paths = PortPulsePaths()
        for label, path in (
            (tr("配置目录"), paths.config_dir),
            (tr("项目配置"), paths.projects_file),
            (tr("运行时注册表"), paths.registry_file),
            (tr("界面字体"), paths.fonts_dir),
        ):
            form.addRow(self._label(label), self._path_row(panel, str(path)))

        row = QWidget(panel)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        btn_import = PushButton(tr("导入项目配置…"), row, palette=self._palette, small=True)
        btn_import.clicked.connect(self.importRequested.emit)
        layout.addWidget(btn_import)
        btn_export = PushButton(tr("导出项目配置…"), row, palette=self._palette, small=True)
        btn_export.clicked.connect(self.exportRequested.emit)
        layout.addWidget(btn_export)
        layout.addStretch(1)
        form.addRow(self._label(tr("项目配置")), row)
        return panel

    def _build_about(self) -> QFrame:
        panel, form = self._panel(tr("关 于"))
        row = QWidget(panel)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        btn_about = PushButton(tr("打开关于…"), row, palette=self._palette, variant="accent", small=True)
        btn_about.clicked.connect(self.aboutRequested.emit)
        layout.addWidget(btn_about)
        layout.addStretch(1)
        form.addRow(self._label("PortPulse"), row)

        # force quit: the escape hatch when the window/tray misbehaves
        quit_row = QWidget(panel)
        quit_layout = QHBoxLayout(quit_row)
        quit_layout.setContentsMargins(0, 0, 0, 0)
        quit_layout.setSpacing(10)
        btn_force = PushButton(
            tr("强行退出 PortPulse"), quit_row, palette=self._palette, variant="danger",
            icon_name="kill",
        )
        btn_force.setToolTip(tr("停止全部服务后立即结束进程（用于界面无响应时）"))
        btn_force.clicked.connect(self.forceQuitRequested.emit)
        quit_layout.addWidget(btn_force)
        quit_layout.addStretch(1)
        form.addRow(tr("紧急出口"), quit_row)
        return panel

    # ------------------------------------------------------------------ #
    def _path_row(self, parent: QWidget, path: str) -> QWidget:
        row = QWidget(parent)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        text = QLabel(path, row)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setObjectName("HintLabel")
        layout.addWidget(text, 1)
        btn = PushButton(tr("打开"), row, palette=self._palette, variant="ghost", small=True)
        btn.clicked.connect(lambda _=False, p=path: self._open_path(p))
        layout.addWidget(btn)
        return row

    @staticmethod
    def _open_path(path: str) -> None:
        import os
        import subprocess

        target = Path(path)
        target = target if target.exists() else target.parent
        try:
            if os.name == "nt":
                os.startfile(str(target))  # noqa: S606
            else:  # pragma: no cover - non Windows
                subprocess.Popen(["xdg-open", str(target)])
        except OSError:
            pass

    # ================================================================== #
    # handlers
    # ================================================================== #
    def _on_theme(self) -> None:
        self.settings.theme = self.combo_theme.currentData()
        self._save()
        self.themeChanged.emit(self.settings.theme)

    def _on_language(self) -> None:
        lang = self.combo_language.currentData()
        self.settings.language = lang
        self._save()
        set_language(lang)
        self.languageChanged.emit(lang)

    def _on_font_size(self) -> None:
        self.settings.font_size = int(self.combo_font_size.currentData())
        self._save()
        self.fontSizeChanged.emit(self.settings.font_size)

    def _on_webfonts(self, checked: bool) -> None:
        self.settings.use_webfonts = bool(checked)
        self._save()
        self.fontsChanged.emit()

    # ---- proxy -------------------------------------------------------- #
    def _proxy_port(self) -> int:
        import re

        match = re.search(r":(\d{1,5})/?$", self.settings.font_proxy.strip())
        return int(match.group(1)) if match else 7890

    def _on_proxy_port(self, value: float) -> None:
        port = int(value)
        self.settings.font_proxy = f"http://127.0.0.1:{port}"
        self.edit_proxy.setText(self.settings.font_proxy)
        self._save()

    def _toggle_proxy_advanced(self) -> None:
        visible = not self.edit_proxy.isVisible()
        self.edit_proxy.setVisible(visible)
        self.btn_proxy_advanced.setText(tr("收起高级") if visible else tr("高级…"))
        if visible:
            self.edit_proxy.setFocus()

    def _on_proxy(self) -> None:
        text = self.edit_proxy.text().strip()
        if text:
            self.settings.font_proxy = text
            self.input_proxy_port.set_value(self._proxy_port())
        self._save()

    def _on_start_timeout(self, value: float) -> None:
        self.settings.start_timeout = float(value)
        self._save()

    def _on_tray(self, checked: bool) -> None:
        self.settings.close_to_tray = bool(checked)
        self._save()

    def _on_autostart(self, checked: bool) -> None:
        from portpulse.core import autostart

        ok = autostart.set_enabled(bool(checked))
        self.settings.autostart = ok
        self._save()
        if ok != checked:
            self.switch_autostart.blockSignals(True)
            self.switch_autostart.setChecked(ok)
            self.switch_autostart.blockSignals(False)

    def _on_interval(self, value: float) -> None:
        self.settings.check_interval = float(value)
        self._save()

    def _on_gitignore(self) -> None:
        self.settings.gitignore_mode = self.combo_gitignore.currentData()
        self._save()

    def _on_log_lines(self) -> None:
        self.settings.log_lines = int(self.combo_log_lines.currentData())
        self._save()

    def _on_scan_range(self) -> None:
        self.settings.port_scan_start = self.input_scan_start.int_value()
        self.settings.port_scan_end = self.input_scan_end.int_value()
        self._save()

    # ------------------------------------------------------------------ #
    def set_font_status(self, text: str) -> None:
        self._font_status = text
        self.lbl_font_status.setText(text)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        for widget in self.findChildren(SwitchButton):
            widget.set_palette(palette)
        for widget in self.findChildren(PushButton):
            widget.set_palette(palette)
        for widget in self.findChildren(NumberInput):
            widget.set_palette(palette)
