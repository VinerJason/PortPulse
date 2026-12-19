"""About dialog: identity, highlights, author & links, compact environment.

Design notes:
* no wall of paths - folders live in Settings → 数据与目录, the about page only
  keeps a one line environment summary;
* author / repository / license are first class, with clickable links;
* ``Copy diagnostics`` still produces the full technical dump (paths included)
  for bug reports.
"""

from __future__ import annotations

import platform
import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from portpulse import APP_NAME, __version__
from portpulse.core.paths import PortPulsePaths
from portpulse.i18n import tr
from portpulse.ui.theme import Palette, alpha, card_shadow
from portpulse.ui.widgets.push_button import PushButton

__all__ = ["AboutDialog", "build_app_icon"]

# ---- project identity (public) ------------------------------------------- #
AUTHOR_NAME = "Vixent"
AUTHOR_GITHUB = "VinerJason"
AUTHOR_EMAIL = "vinerjason@qq.com"
REPO_URL = "https://github.com/VinerJason/PortPulse"
LICENSE_NAME = "MIT License"

_HIGHLIGHTS: tuple[tuple[str, str], ...] = (
    ("kill", "双重查杀"),
    ("pulse", "运行时快照"),
    ("import", "智能导入"),
    ("terminal", "中英双语"),
)


def build_app_icon(palette: Palette, size: int = 96) -> QIcon:
    """The PortPulse mark: a rounded stone tile with an amber pulse."""
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margin = size // 16
    rect = pixmap.rect().adjusted(margin, margin, -margin, -margin)
    painter.setBrush(QColor(palette.surface))
    painter.setPen(QColor(palette.border_strong))
    painter.drawRoundedRect(rect, size // 5, size // 5)

    beat = size // 3
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(palette.accent))
    painter.drawEllipse((size - beat) // 2, (size - beat) // 2, beat, beat)
    painter.end()
    return QIcon(pixmap)


def _environment_summary() -> str:
    import psutil
    import PySide6

    return (
        f"Python {platform.python_version()}  ·  "
        f"Qt {PySide6.__version__}  ·  "
        f"psutil {psutil.__version__}  ·  "
        f"{platform.system()} {platform.release()}"
    )


def _diagnostics() -> str:
    """Full technical dump (paths included) for bug reports."""
    lines = [f"{APP_NAME} {__version__}"]
    lines.append(_environment_summary())
    lines.append(f"Python: {sys.executable}")
    lines.append("")
    lines += [f"{k}: {v}" for k, v in PortPulsePaths().describe().items()]
    return "\n".join(lines)


class AboutDialog(QDialog):
    """Polished about card: who made it, what it does, where to get it."""

    def __init__(self, palette: Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self.setWindowTitle(tr("关于 {name}", name=APP_NAME))
        self.setMinimumWidth(560)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        card = QFrame(self)
        card.setObjectName("SectionPanel")
        card.setGraphicsEffect(card_shadow(card, palette, blur=36, offset=12))
        body = QVBoxLayout(card)
        body.setContentsMargins(30, 26, 30, 24)
        body.setSpacing(16)

        body.addLayout(self._identity(card))
        body.addWidget(self._divider(card))
        body.addLayout(self._highlights(card))
        body.addWidget(self._divider(card))
        body.addLayout(self._author(card))
        body.addWidget(self._divider(card))
        body.addLayout(self._environment(card))
        body.addLayout(self._actions(card))

        root.addWidget(card)

    # ================================================================== #
    # sections
    # ================================================================== #
    def _identity(self, parent: QWidget) -> QHBoxLayout:
        row = QHBoxLayout(parent)
        row.setSpacing(18)

        icon_label = QLabel(parent)
        icon_label.setPixmap(build_app_icon(self._palette, 84).pixmap(84, 84))
        row.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)

        titles = QVBoxLayout()
        titles.setSpacing(6)
        name_row = QHBoxLayout()
        name_row.setSpacing(12)
        name = QLabel(APP_NAME, parent)
        name.setObjectName("PageTitle")
        name_row.addWidget(name)
        badge = QLabel(f"v{__version__}", parent)
        badge.setObjectName("PortBadge")
        name_row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        name_row.addStretch(1)
        titles.addLayout(name_row)

        tagline = QLabel(
            tr("本地多项目进程与端口管理器\n为全栈开发者与 AI Coding Agent 而生"),
            parent,
        )
        tagline.setObjectName("PageSubtitle")
        titles.addWidget(tagline)
        row.addLayout(titles, 1)
        return row

    def _highlights(self, parent: QWidget) -> QHBoxLayout:
        row = QHBoxLayout(parent)
        row.setSpacing(8)
        for icon_name, text in _HIGHLIGHTS:
            chip = QLabel(tr(text), parent)
            chip.setObjectName("StatusChip")
            chip.setStyleSheet(
                f"background: {alpha(self._palette.accent, 0.12)};"
                f"color: {self._palette.accent};"
                f"border: 1px solid {alpha(self._palette.accent, 0.3)};"
                f"padding: 5px 12px; border-radius: 9px; font-size: 13px;"
            )
            row.addWidget(chip)
        row.addStretch(1)
        license_label = QLabel(f"{tr('开源协议')}: MIT", parent)
        license_label.setObjectName("HintLabel")
        row.addWidget(license_label, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _author(self, parent: QWidget) -> QVBoxLayout:
        column = QVBoxLayout(parent)
        column.setSpacing(8)

        heading = QLabel(tr("作者与项目"), parent)
        heading.setObjectName("NavSectionLabel")
        column.addWidget(heading)

        column.addWidget(self._link_row(parent, "pulse", tr("作者"),
                                        f"{AUTHOR_NAME}  ·  GitHub @{AUTHOR_GITHUB}",
                                        f"https://github.com/{AUTHOR_GITHUB}"))
        column.addWidget(self._link_row(parent, "terminal", tr("邮箱"),
                                        AUTHOR_EMAIL, f"mailto:{AUTHOR_EMAIL}"))
        column.addWidget(self._link_row(parent, "import", tr("源码仓库"),
                                        REPO_URL.replace("https://", ""), REPO_URL))
        return column

    def _link_row(self, parent: QWidget, icon_name: str, label: str,
                  value: str, url: str) -> QWidget:
        row = QWidget(parent)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        key = QLabel(label, row)
        key.setProperty("role", "fieldLabel")
        key.setMinimumWidth(92)
        key.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(key)

        link = QLabel(value, row)
        link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        link.setCursor(Qt.CursorShape.PointingHandCursor)
        link.setStyleSheet(
            f"color: {self._palette.accent}; text-decoration: underline;"
        )
        link.mousePressEvent = lambda _event, u=url: QDesktopServices.openUrl(QUrl(u))
        layout.addWidget(link, 1)
        return row

    def _environment(self, parent: QWidget) -> QVBoxLayout:
        column = QVBoxLayout(parent)
        column.setSpacing(6)
        heading = QLabel(tr("运行环境"), parent)
        heading.setObjectName("NavSectionLabel")
        column.addWidget(heading)
        summary = QLabel(_environment_summary(), parent)
        summary.setObjectName("PageSubtitle")
        summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(summary)
        return column

    def _actions(self, parent: QWidget) -> QHBoxLayout:
        row = QHBoxLayout(parent)
        row.setSpacing(10)

        btn_copy = QPushButton(tr("复制诊断信息"), parent)
        btn_copy.setProperty("variant", "accent")
        btn_copy.clicked.connect(self._copy_diagnostics)
        row.addWidget(btn_copy)

        btn_repo = PushButton(tr("访问 GitHub"), parent, palette=self._palette,
                              icon_name="external")
        btn_repo.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        row.addWidget(btn_repo)

        btn_dir = QPushButton(tr("打开配置目录"), parent)
        btn_dir.setProperty("variant", "ghost")
        btn_dir.clicked.connect(self._open_config_dir)
        row.addWidget(btn_dir)

        row.addStretch(1)
        btn_close = QPushButton(tr("关闭"), parent)
        btn_close.setProperty("variant", "ghost")
        btn_close.clicked.connect(self.accept)
        row.addWidget(btn_close)
        return row

    # ================================================================== #
    def _divider(self, parent: QWidget) -> QFrame:
        line = QFrame(parent)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setObjectName("Divider")
        return line

    def _copy_diagnostics(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(_diagnostics())

    def _open_config_dir(self) -> None:
        import os
        import subprocess

        directory = PortPulsePaths().ensure_dirs()
        try:
            if os.name == "nt":
                os.startfile(str(directory))  # noqa: S606
            else:  # pragma: no cover - non Windows
                subprocess.Popen(["xdg-open", str(directory)])
        except OSError:
            pass
