"""Bento service card: status, badges, command, diagnosis and quick actions.

Layout notes:
* the action row is pinned to the bottom so buttons line up across the grid
  (rows are equal height, see :class:`FlowLayout`);
* the port badge is clickable - one click opens the quick port editor, which
  is the fastest way out of a port conflict;
* failures are translated by :mod:`portpulse.core.diagnose` and, when there is
  a copyable fix, a one click copy button appears.
"""

from __future__ import annotations

from portpulse.i18n import tr

from PySide6.QtCore import QPropertyAnimation, QEasingCurve, QRectF, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from portpulse.core.diagnose import Diagnosis, diagnose
from portpulse.models.runtime import ServiceRuntime, ServiceStatus
from portpulse.ui.icons import paint_icon
from portpulse.ui.theme import (
    SHADOW_CARD,
    SHADOW_CARD_HOVER,
    Palette,
    alpha,
    card_shadow,
    status_color,
)
from portpulse.ui.widgets.push_button import PushButton
from portpulse.ui.widgets.status_dot import StatusDot, status_label

__all__ = ["ServiceCard"]


class ServiceCard(QFrame):
    """One service inside the Bento grid."""

    startRequested = Signal(str)
    stopRequested = Signal(str)
    restartRequested = Signal(str)
    killRequested = Signal(str)
    openBrowserRequested = Signal(str)
    showLogsRequested = Signal(str)
    portEditRequested = Signal(str)
    copyTextRequested = Signal(str)

    def __init__(
        self,
        service_id: str,
        runtime: ServiceRuntime,
        palette: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service_id = service_id
        self._palette = palette
        self.setObjectName("BentoCard")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
        self.setMinimumWidth(320)
        self.setMaximumWidth(520)

        self._shadow: QGraphicsDropShadowEffect = card_shadow(self, palette)
        self.setGraphicsEffect(self._shadow)
        self._shadow_anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._shadow_anim.setDuration(160)
        self._shadow_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(11)

        # ---- status row -------------------------------------------------
        head = QHBoxLayout()
        head.setSpacing(10)
        self.dot = StatusDot(palette, self)
        head.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self.status_chip = QLabel(self)
        self.status_chip.setObjectName("StatusChip")
        head.addWidget(self.status_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addStretch(1)
        self.pid_badge = QLabel(self)
        self.pid_badge.setObjectName("PidBadge")
        self.pid_badge.setToolTip(tr("监听端口的进程 PID"))
        head.addWidget(self.pid_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.port_badge = QLabel(self)
        self.port_badge.setObjectName("PortBadge")
        self.port_badge.setToolTip(tr("点击修改端口"))
        self.port_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.port_badge.mousePressEvent = self._on_port_clicked  # type: ignore[method-assign]
        head.addWidget(self.port_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(head)

        # ---- identity ---------------------------------------------------
        self.title = QLabel(self)
        self.title.setObjectName("CardTitle")
        root.addWidget(self.title)

        self.path_label = QLabel(self)
        self.path_label.setObjectName("CardMeta")
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.path_label)

        self.command_label = QLabel(self)
        self.command_label.setObjectName("CardCommand")
        self.command_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.command_label)

        # ---- diagnosis --------------------------------------------------
        self.error_label = QLabel(self)
        self.error_label.setObjectName("CardMeta")
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)
        root.addWidget(self.error_label)

        self.btn_fix = PushButton("", self, palette=palette, variant="ghost", small=True, icon_name="copy")
        self.btn_fix.setVisible(False)
        self.btn_fix.clicked.connect(self._copy_fix)
        root.addWidget(self.btn_fix, 0, Qt.AlignmentFlag.AlignLeft)

        # ---- actions (pinned to the bottom) ------------------------------
        root.addStretch(1)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.btn_primary = PushButton("", self, palette=palette, variant="accent", icon_name="play")
        self.btn_primary.clicked.connect(self._on_primary)
        actions.addWidget(self.btn_primary)

        self.btn_restart = PushButton(
            tr("重启"), self, palette=palette, icon_name="restart"
        )
        self.btn_restart.clicked.connect(lambda: self.restartRequested.emit(self.service_id))
        actions.addWidget(self.btn_restart)

        self.btn_kill = PushButton(tr("强杀"), self, palette=palette, variant="danger", icon_name="kill")
        self.btn_kill.setToolTip(tr("递归终结进程树并反查端口补刀"))
        self.btn_kill.clicked.connect(lambda: self.killRequested.emit(self.service_id))
        actions.addWidget(self.btn_kill)

        actions.addStretch(1)

        self.btn_browser = PushButton(
            "", self, palette=palette, variant="ghost", small=True, icon_name="browser"
        )
        self.btn_browser.setToolTip(tr("在浏览器中打开服务地址"))
        self.btn_browser.clicked.connect(lambda: self.openBrowserRequested.emit(self.service_id))
        actions.addWidget(self.btn_browser)

        self.btn_logs = PushButton(
            "", self, palette=palette, variant="ghost", small=True, icon_name="logs"
        )
        self.btn_logs.setToolTip(tr("查看日志"))
        self.btn_logs.clicked.connect(lambda: self.showLogsRequested.emit(self.service_id))
        actions.addWidget(self.btn_logs)
        root.addLayout(actions)

        self._diagnosis: Diagnosis | None = None
        self.set_runtime(runtime)

    # ------------------------------------------------------------------ #
    def _on_primary(self) -> None:
        if self._is_active:
            self.stopRequested.emit(self.service_id)
        else:
            self.startRequested.emit(self.service_id)

    def _on_port_clicked(self, _event) -> None:
        self.portEditRequested.emit(self.service_id)

    def _copy_fix(self) -> None:
        if self._diagnosis is not None and self._diagnosis.fix_command:
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(self._diagnosis.fix_command)
            self.copyTextRequested.emit(self._diagnosis.fix_command)

    @property
    def _is_active(self) -> bool:
        return self._runtime.status.is_active

    # ------------------------------------------------------------------ #
    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_shadow(SHADOW_CARD_HOVER)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_shadow(SHADOW_CARD)
        super().leaveEvent(event)

    # ------------------------------------------------------------------ #
    def _animate_shadow(self, radius: int) -> None:
        self._shadow_anim.stop()
        self._shadow_anim.setStartValue(self._shadow.blurRadius())
        self._shadow_anim.setEndValue(radius)
        self._shadow_anim.start()

    # ------------------------------------------------------------------ #
    def set_runtime(self, runtime: ServiceRuntime) -> None:
        self._runtime = runtime
        status = runtime.status.value
        palette = self._palette

        self.dot.set_status(status)
        self.status_chip.setText(status_label(status))
        chip = status_color(palette, status)
        self.status_chip.setStyleSheet(
            f"background: {alpha(chip, 0.14)};"
            f"color: {chip};"
            f"border: 1px solid {alpha(chip, 0.42)};"
        )
        self.port_badge.setText(f"PORT {runtime.port}")
        if runtime.pid:
            self.pid_badge.setText(f"PID {runtime.pid}")
            self.pid_badge.setVisible(True)
        else:
            self.pid_badge.setVisible(False)

        self.title.setText(runtime.name)
        self.path_label.setText(_elide_middle(runtime.cwd, 52))
        self.path_label.setToolTip(runtime.cwd)
        self.command_label.setText(_elide_middle(f"$ {runtime.entry}", 58))
        self.command_label.setToolTip(runtime.entry)

        active = runtime.status.is_active
        self.btn_primary.setText(tr("停止") if active else tr("启动"))
        self.btn_primary.set_icon_name("stop" if active else "play")
        self.btn_primary.setEnabled(runtime.status is not ServiceStatus.STOPPING)
        self.btn_restart.setEnabled(active)
        self.btn_kill.setEnabled(active)
        self.btn_browser.setEnabled(active)

        self._update_diagnosis(runtime)

        self.setProperty("running", "true" if runtime.status is ServiceStatus.RUNNING else "false")
        self.setProperty("error", "true" if runtime.status is ServiceStatus.ERROR else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._relayout()

    def _relayout(self) -> None:
        """Diagnosis rows appear/disappear - force the flow grid to re-measure."""
        self.updateGeometry()
        parent = self.parent()
        layout = parent.layout() if parent is not None else None
        if layout is not None:
            layout.invalidate()
            layout.activate()

    def _update_diagnosis(self, runtime: ServiceRuntime) -> None:
        palette = self._palette
        failed = bool(runtime.last_error) or runtime.status is ServiceStatus.ERROR
        self._diagnosis = None
        self.btn_fix.setVisible(False)
        if not failed:
            self.error_label.setVisible(False)
            return

        diagnosis = diagnose(runtime.last_error or "", command=runtime.entry)
        self._diagnosis = diagnosis
        summary = diagnosis.summary if diagnosis else (runtime.last_error or tr("服务异常"))
        detail = diagnosis.detail if diagnosis else ""
        text = f"⚠ {summary}" + (f"\n{detail}" if detail else "")
        self.error_label.setText(text)
        self.error_label.setStyleSheet(f"color: {palette.error};")
        self.error_label.setVisible(True)

        if diagnosis is not None and diagnosis.has_fix:
            self.btn_fix.setText(tr("复制 {command}", command=diagnosis.fix_command))
            self.btn_fix.set_icon_name("copy")
            self.btn_fix.setVisible(True)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.dot.set_palette(palette)
        for button in self.findChildren(PushButton):
            button.set_palette(palette)
        self.set_runtime(self._runtime)

    def sizeHint(self) -> QSize:  # noqa: N802
        base = super().sizeHint()
        return QSize(340, base.height())

    @property
    def runtime(self) -> ServiceRuntime:
        return self._runtime

    @property
    def diagnosis(self) -> Diagnosis | None:
        return self._diagnosis


def _elide_middle(text: str, max_chars: int) -> str:
    text = str(text)
    if len(text) <= max_chars:
        return text
    keep = max_chars - 3
    head = keep // 2
    tail = keep - head
    return f"{text[:head]}...{text[-tail:]}"
