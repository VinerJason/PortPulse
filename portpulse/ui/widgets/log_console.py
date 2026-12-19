"""Real-time log terminal: service tabs, filter, autoscroll, copy, collapse.

The terminal is tabbed (one tab per service + "全部") so switching services is
one click - closer to a code editor than a dropdown.
"""

from __future__ import annotations

from portpulse.i18n import tr

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QTabBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from portpulse.core.log_buffer import LogLine
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.push_button import PushButton
from portpulse.ui.widgets.switch import SwitchButton

__all__ = ["LogConsole"]


class LogConsole(QWidget):
    """Collapsible bottom panel showing captured service output."""

    filterChanged = Signal(str)
    clearRequested = Signal(str)  # service id ("" = all)
    serviceSelected = Signal(str)  # service id ("" = all)
    copyRequested = Signal(str)  # copied plain text
    copied = Signal(int)  # number of lines copied

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._items: list[tuple[str, LogLine]] = []
        self._names: dict[str, str] = {}
        self._visible_service = ""
        self._filter = ""
        self._autoscroll = True
        self._max_visible = 1500
        self._collapsed = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # ---- toolbar ----------------------------------------------------
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.lbl_title = QLabel(tr("实时日志"), self)
        self.lbl_title.setObjectName("NavSectionLabel")
        self.lbl_title.setStyleSheet("padding: 0px;")
        bar.addWidget(self.lbl_title, 0, Qt.AlignmentFlag.AlignVCenter)

        self.tabs = QTabBar(self)
        self.tabs.setObjectName("LogTabBar")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        bar.addWidget(self.tabs, 1)

        self.filter_edit = QLineEdit(self)
        self.filter_edit.setObjectName("LogFilter")
        self.filter_edit.setPlaceholderText(tr("过滤…"))
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.setMaximumWidth(220)
        self.filter_edit.textChanged.connect(self._on_filter_changed)
        bar.addWidget(self.filter_edit)

        self.switch_autoscroll = SwitchButton(self, palette=palette, width=44, height=24)
        self.switch_autoscroll.setChecked(True)
        self.switch_autoscroll.setToolTip(tr("自动滚动到最新输出"))
        self.switch_autoscroll.toggled.connect(self._on_autoscroll_toggled)
        bar.addWidget(self.switch_autoscroll, 0, Qt.AlignmentFlag.AlignVCenter)

        self.btn_copy = PushButton("", self, palette=palette, variant="ghost", small=True, icon_name="copy")
        self.btn_copy.setToolTip(tr("复制当前日志到剪贴板"))
        self.btn_copy.clicked.connect(self._on_copy)
        bar.addWidget(self.btn_copy)

        self.btn_clear = PushButton("", self, palette=palette, variant="ghost", small=True, icon_name="trash")
        self.btn_clear.setToolTip(tr("清空当前日志"))
        self.btn_clear.clicked.connect(self._on_clear)
        bar.addWidget(self.btn_clear)

        self.btn_collapse = PushButton("", self, palette=palette, variant="ghost", small=True, icon_name="chevron_up")
        self.btn_collapse.setToolTip(tr("收起日志面板"))
        self.btn_collapse.clicked.connect(self.toggle_collapsed)
        bar.addWidget(self.btn_collapse)
        root.addLayout(bar)

        # ---- console ----------------------------------------------------
        self.console = QTextEdit(self)
        self.console.setObjectName("LogConsole")
        self.console.setReadOnly(True)
        self.console.document().setMaximumBlockCount(4000)
        self.console.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.console.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.console.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        root.addWidget(self.console, 1)

    # ------------------------------------------------------------------ #
    # data
    # ------------------------------------------------------------------ #
    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        for button in self.findChildren(PushButton):
            button.set_palette(palette)
        self.switch_autoscroll.set_palette(palette)
        self.render(self._items)

    def set_services(self, services: list[tuple[str, str]]) -> None:
        """``[(service_id, display_name), ...]``; keeps the current selection."""
        self._names = dict(services)
        wanted = [("", tr("全部"))] + list(services)
        current = self._visible_service

        self.tabs.blockSignals(True)
        existing = [self.tabs.tabData(i) for i in range(self.tabs.count())]
        if existing != [sid for sid, _ in wanted]:
            while self.tabs.count():
                self.tabs.removeTab(0)
            for service_id, name in wanted:
                self.tabs.addTab(name)
                self.tabs.setTabData(self.tabs.count() - 1, service_id)
        index = next(
            (i for i in range(self.tabs.count()) if self.tabs.tabData(i) == current), 0
        )
        self.tabs.setCurrentIndex(index)
        self._visible_service = self.tabs.tabData(index) or ""
        self.tabs.blockSignals(False)

    def set_lines(self, items: list[tuple[str, LogLine]]) -> None:
        self._items = list(items)
        self.render(self._items)

    def append_line(self, line: LogLine, service_id: str) -> None:
        self._items.append((service_id, line))
        if not self._matches(service_id, line):
            return
        self.console.append(self._to_html(service_id, line))
        if self._autoscroll:
            self._scroll_to_end()

    def clear_view(self) -> None:
        self._items.clear()
        self.console.clear()

    def focus_service(self, service_id: str) -> None:
        for index in range(self.tabs.count()):
            if self.tabs.tabData(index) == service_id:
                self.tabs.setCurrentIndex(index)
                return

    # ------------------------------------------------------------------ #
    # collapse
    # ------------------------------------------------------------------ #
    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self._collapsed)

    @property
    def collapsed(self) -> bool:
        return self._collapsed

    def is_collapsed(self) -> bool:
        return self._collapsed

    def set_collapsed(self, collapsed: bool) -> None:
        """Collapse to a single slim bar, or show the whole panel again.

        Regression note: an earlier build wired the button to
        ``set_collapsed(True)`` unconditionally - one click and the log panel
        was gone with no way back. It now toggles and labels itself so the way
        back is obvious.
        """
        self._collapsed = bool(collapsed)
        for widget in (
            self.tabs,
            self.filter_edit,
            self.switch_autoscroll,
            self.btn_copy,
            self.btn_clear,
            self.console,
        ):
            widget.setVisible(not self._collapsed)
        # the icon shows what a click does: unfold down / pack up
        self.btn_collapse.set_icon_name("chevron_down" if self._collapsed else "chevron_up")
        self.btn_collapse.setToolTip(tr("展开日志面板") if self._collapsed else tr("收起日志面板"))
        self.lbl_title.setText(tr("实时日志（已收起，点击展开）") if self._collapsed else tr("实时日志"))
        if not self._collapsed:
            self.render(self._items)

    # ------------------------------------------------------------------ #
    # rendering
    # ------------------------------------------------------------------ #
    def render(self, items: list[tuple[str, LogLine]]) -> None:
        visible = [item for item in items if self._matches(item[0], item[1])][-self._max_visible:]
        html = "".join(self._to_html(sid, line) + "<br>" for sid, line in visible)
        self.console.setHtml(html)
        if self._autoscroll:
            self._scroll_to_end()

    def _matches(self, service_id: str, line: LogLine) -> bool:
        if self._visible_service and service_id and service_id != self._visible_service:
            return False
        if self._filter and self._filter.lower() not in line.text.lower():
            return False
        return True

    def _to_html(self, service_id: str, line: LogLine) -> str:
        palette = self._palette
        colour = {
            "stderr": palette.log_stderr,
            "system": palette.log_system,
        }.get(line.stream, palette.log_text)
        italic = "font-style: italic;" if line.stream == "system" else ""
        prefix = ""
        if not self._visible_service:
            name = self._names.get(service_id, "")
            if name:
                prefix = f'<span style="color: {palette.text_faint};">[{escape(name)}]</span> '
        text = escape(line.text) or " "
        return f'{prefix}<span style="color: {colour};{italic}">{text}</span>'

    def visible_text(self) -> str:
        """Plain text of the current view (tab + filter applied)."""
        lines: list[str] = []
        for service_id, line in self._items:
            if not self._matches(service_id, line):
                continue
            if not self._visible_service and self._names.get(service_id):
                lines.append(f"[{self._names[service_id]}] {line.text}")
            else:
                lines.append(line.text)
        return "\n".join(lines)

    def _scroll_to_end(self) -> None:
        cursor = self.console.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.console.setTextCursor(cursor)

    # ------------------------------------------------------------------ #
    # slots
    # ------------------------------------------------------------------ #
    def _on_tab_changed(self, index: int) -> None:
        if index < 0:
            return
        self._visible_service = self.tabs.tabData(index) or ""
        self.serviceSelected.emit(self._visible_service)
        self.render(self._items)

    def _on_filter_changed(self, text: str) -> None:
        self._filter = text.strip()
        self.filterChanged.emit(self._filter)
        self.render(self._items)

    def _on_autoscroll_toggled(self, checked: bool) -> None:
        self._autoscroll = checked
        if checked:
            self._scroll_to_end()

    def _on_copy(self) -> None:
        """Copy the currently visible log text to the clipboard."""
        text = self.visible_text()
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.copyRequested.emit(text)
        self.copied.emit(len(text.splitlines()) if text else 0)

    def _on_clear(self) -> None:
        self.clear_view()
        self.clearRequested.emit(self._visible_service)
