"""Neutral Stone design system: colour ramp, type scale, spacing tokens, QSS.

视觉原则：
* 低饱和中性石色 + 单一暖琥珀强调色，禁止纯黑/高饱和霓虹；
* 间距走 4px 网格，圆角分层（卡片 14 / 控件 9 / 徽章 7）；
* hairline 边框 + 极淡阴影分层，hover 只变底色不变形；
* 基础字号地板 15px；UI 字体 Noto Sans + Noto Sans SC，等宽 Roboto Mono。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

__all__ = [
    "ThemeMode",
    "Palette",
    "MONO_FAMILIES",
    "SANS_FAMILIES",
    "RADIUS_CARD",
    "RADIUS_CONTROL",
    "RADIUS_BADGE",
    "apply_theme",
    "build_stylesheet",
    "card_shadow",
    "mono_font",
    "palette_for",
    "set_font_chains",
    "status_color",
    "alpha",
    "dim",
]

ThemeMode = Literal["dark", "light"]

# ---- font chains (replaced when the Noto/Roboto bundle is loaded) ---------- #
SANS_FAMILIES: list[str] = [
    "Segoe UI Variable",
    "Segoe UI",
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "sans-serif",
]
MONO_FAMILIES: list[str] = [
    "Cascadia Code",
    "Cascadia Mono",
    "Consolas",
    "Microsoft YaHei Mono",
    "monospace",
]

# ---- type scale (floor: 15px; all sizes derive from the base size) -------- #
FS_BASE = 15
FS_SMALL = FS_BASE - 2
FS_TINY = FS_BASE - 3
FS_TITLE = FS_BASE + 9
FS_CARD = FS_BASE + 2
FS_NAV = FS_BASE
FS_BTN = FS_BASE - 1
FS_INPUT = FS_BASE
FS_LOG = FS_BASE - 2


def type_scale(base_size: int = FS_BASE) -> dict[str, int]:
    """Derive the whole type scale from one base size (settings: font size)."""
    base = max(12, min(24, int(base_size)))
    return {
        "base": base,
        "small": base - 2,
        "tiny": base - 3,
        "title": base + 9,
        "card": base + 2,
        "nav": base,
        "btn": base - 1,
        "input": base,
        "log": base - 2,
    }

# ---- shape tokens --------------------------------------------------------- #
RADIUS_CARD = 14
RADIUS_CONTROL = 9
RADIUS_BADGE = 7
SHADOW_CARD = 22
SHADOW_CARD_HOVER = 34


@dataclass(frozen=True, slots=True)
class Palette:
    """Neutral Stone colour ramp. Values are ``#RRGGBB`` strings."""

    mode: ThemeMode
    bg: str            # window background
    surface: str       # card / panel
    surface_alt: str   # nested panel / hover base
    surface_high: str  # active row / pressed
    border: str        # hairline border
    border_strong: str
    text: str
    text_muted: str
    text_faint: str
    accent: str
    accent_hover: str
    accent_press: str
    accent_text: str
    accent_soft: str   # tinted background for badges
    running: str
    partial: str
    stopped: str
    error: str
    log_bg: str
    log_text: str
    log_stderr: str
    log_system: str
    shadow: str
    glow: str


DARK = Palette(
    mode="dark",
    bg="#161618",
    surface="#1C1D21",
    surface_alt="#232429",
    surface_high="#2B2C31",
    border="#2A2B30",
    border_strong="#3B3C43",
    text="#EDECEA",
    text_muted="#A19D97",
    text_faint="#6F6C68",
    accent="#D9A066",
    accent_hover="#E3B17D",
    accent_press="#C68F55",
    accent_text="#221B12",
    accent_soft="#3A2E1F",
    running="#7FB98A",
    partial="#D9A066",
    stopped="#6F6C68",
    error="#D2766B",
    log_bg="#131316",
    log_text="#D9D6D2",
    log_stderr="#E0968B",
    log_system="#84807B",
    shadow="rgba(0, 0, 0, 110)",
    glow="rgba(217, 160, 102, 42)",
)

LIGHT = Palette(
    mode="light",
    bg="#F5F3F0",
    surface="#FFFFFF",
    surface_alt="#F1EEEA",
    surface_high="#E8E3DC",
    border="#E4DFD8",
    border_strong="#D2CABF",
    text="#201F1D",
    text_muted="#5F5B55",
    text_faint="#938D85",
    accent="#B2762F",
    accent_hover="#9C6426",
    accent_press="#84521C",
    accent_text="#FFFFFF",
    accent_soft="#F3E7D6",
    running="#3F8A54",
    partial="#B2762F",
    stopped="#938D85",
    error="#B4483C",
    log_bg="#201F1D",
    log_text="#E9E6E1",
    log_stderr="#E0968B",
    log_system="#98928A",
    shadow="rgba(110, 96, 78, 55)",
    glow="rgba(178, 118, 47, 34)",
)


def palette_for(mode: ThemeMode) -> Palette:
    return DARK if mode == "dark" else LIGHT


# --------------------------------------------------------------------------- #
# fonts
# --------------------------------------------------------------------------- #
def set_font_chains(sans: Sequence[str], mono: Sequence[str]) -> None:
    if sans:
        SANS_FAMILIES[:] = list(sans) + [f for f in SANS_FAMILIES if f not in sans]
    if mono:
        MONO_FAMILIES[:] = list(mono) + [f for f in MONO_FAMILIES if f not in mono]


def mono_font(point_size: int = FS_LOG) -> QFont:
    font = QFont()
    font.setFamilies(list(MONO_FAMILIES))
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPointSize(point_size)
    return font


def base_font(point_size: int = FS_BASE) -> QFont:
    font = QFont()
    font.setFamilies(list(SANS_FAMILIES))
    font.setPointSize(point_size)
    return font


# --------------------------------------------------------------------------- #
# QSS
# --------------------------------------------------------------------------- #
def build_stylesheet(palette: Palette, *, base_size: int = FS_BASE) -> str:
    """Module level QSS: window chrome, Bento cards, badges, log console.

    ``base_size`` drives the whole type scale - the stylesheet is regenerated
    when the user changes the font size in settings, because QSS px values
    override the application font.
    """
    p = palette
    fs = type_scale(base_size)
    mono = f"{MONO_FAMILIES[0]}, {MONO_FAMILIES[1]}, {MONO_FAMILIES[3]}, monospace"
    return f"""
/* ================= global ================= */
QWidget {{
    color: {p.text};
    background: transparent;
    font-size: {fs["base"]}px;
}}
QMainWindow, QDialog {{ background: {p.bg}; }}
QToolTip {{
    background: {p.surface_high};
    color: {p.text};
    border: 1px solid {p.border_strong};
    padding: 6px 10px;
    border-radius: 8px;
    font-size: {fs["small"]}px;
}}

/* ================= scrollbars ================= */
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 3px; }}
QScrollBar::handle:vertical {{
    background: {p.border_strong}; border-radius: 5px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {p.text_faint}; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 3px; }}
QScrollBar::handle:horizontal {{
    background: {p.border_strong}; border-radius: 5px; min-width: 30px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page, QScrollBar::corner {{ background: transparent; }}

/* ================= sidebar ================= */
#NavPanel {{ background: {p.surface}; border-right: 1px solid {p.border}; }}
#AppTitle {{ font-size: {fs["title"] - 5}px; font-weight: 700; color: {p.text}; letter-spacing: 0.2px; }}
#AppSubtitle {{ font-size: {fs["tiny"]}px; color: {p.text_faint}; }}
#NavSectionLabel {{
    font-size: {fs["tiny"]}px; font-weight: 600; letter-spacing: 1.2px;
    color: {p.text_faint}; padding: 8px 10px 6px 10px;
}}
#NavItem {{
    background: transparent; border: 1px solid transparent; border-radius: 10px;
    padding: 9px 11px; text-align: left; color: {p.text_muted}; font-size: {fs["nav"]}px;
}}
#NavItem:hover {{ background: {p.surface_alt}; color: {p.text}; }}
#NavItem[active="true"] {{
    background: {p.surface_high}; border-color: {p.border}; color: {p.text}; font-weight: 600;
}}
#NavItemTitle {{ font-size: {fs["nav"]}px; color: inherit; }}
#NavItemMeta {{ font-size: {fs["tiny"]}px; color: {p.text_faint}; }}

/* ================= page header ================= */
#PageTitle {{ font-size: {fs["title"]}px; font-weight: 700; color: {p.text}; letter-spacing: -0.2px; }}
#PageSubtitle {{ font-size: {fs["small"]}px; color: {p.text_muted}; }}

/* ================= cards ================= */
#BentoCard {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: {RADIUS_CARD}px; }}
#BentoCard:hover {{ border-color: {p.border_strong}; }}
#BentoCard[running="true"] {{ border-color: {alpha(p.running, 0.55)}; }}
#BentoCard[error="true"] {{ border-color: {alpha(p.error, 0.55)}; }}
#CardTitle {{ font-size: {fs["card"]}px; font-weight: 650; color: {p.text}; letter-spacing: -0.1px; }}
#CardMeta {{ font-size: {fs["small"]}px; color: {p.text_faint}; }}
#CardCommand {{
    font-family: {mono}; font-size: {fs["tiny"]}px; color: {p.text_muted};
    background: {p.surface_alt}; border: 1px solid {p.border};
    border-radius: 8px; padding: 7px 10px;
}}
#SectionPanel {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: {RADIUS_CARD}px; }}

/* ================= badges ================= */
#PortBadge {{
    background: {p.accent_soft}; border: 1px solid {alpha(p.accent, 0.35)};
    color: {p.accent}; border-radius: {RADIUS_BADGE}px; padding: 3px 9px;
    font-size: {fs["tiny"]}px; font-weight: 700; font-family: {mono};
}}
#PortBadge:hover {{ border-color: {alpha(p.accent, 0.8)}; }}
#PidBadge {{
    background: transparent; border: 1px solid {p.border}; color: {p.text_faint};
    border-radius: {RADIUS_BADGE}px; padding: 3px 8px; font-size: {fs["tiny"]}px; font-family: {mono};
}}
#StatusChip {{
    border-radius: {RADIUS_BADGE}px; padding: 3px 9px; font-size: {fs["tiny"]}px; font-weight: 600;
}}
#HintLabel {{ color: {p.text_faint}; font-size: {fs["small"]}px; }}

/* ================= buttons ================= */
QPushButton {{
    background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: {RADIUS_CONTROL}px;
    padding: 8px 15px; color: {p.text}; font-size: {fs["btn"]}px; font-weight: 550;
}}
QPushButton:hover {{ background: {p.surface_high}; border-color: {p.border_strong}; }}
QPushButton:pressed {{ background: {p.border}; }}
QPushButton:disabled {{ color: {p.text_faint}; background: {p.surface}; border-color: {p.border}; }}
QPushButton[variant="accent"] {{
    background: {p.accent}; border-color: {p.accent}; color: {p.accent_text}; font-weight: 650;
}}
QPushButton[variant="accent"]:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
QPushButton[variant="accent"]:pressed {{ background: {p.accent_press}; border-color: {p.accent_press}; }}
QPushButton[variant="accent"]:disabled {{
    background: {p.surface_alt}; border-color: {p.border}; color: {p.text_faint};
}}
QPushButton[variant="ghost"] {{ background: transparent; border-color: transparent; color: {p.text_muted}; }}
QPushButton[variant="ghost"]:hover {{ background: {p.surface_alt}; color: {p.text}; }}
QPushButton[variant="danger"] {{
    background: transparent; border-color: {alpha(p.error, 0.55)}; color: {p.error};
}}
QPushButton[variant="danger"]:hover {{ background: {alpha(p.error, 0.16)}; border-color: {p.error}; }}
QPushButton[variant="danger"]:disabled {{ border-color: {p.border}; color: {p.text_faint}; background: transparent; }}
QPushButton[small="true"] {{ padding: 5px 11px; border-radius: 8px; font-size: {fs["small"]}px; }}

/* ================= inputs ================= */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: {RADIUS_CONTROL}px;
    padding: 8px 11px; color: {p.text}; font-size: {fs["input"]}px;
    selection-background-color: {p.accent}; selection-color: {p.accent_text};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border-color: {alpha(p.accent, 0.85)}; background: {p.surface};
}}
QLineEdit:disabled {{ color: {p.text_faint}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{
    image: none; width: 7px; height: 7px;
    border-left: 1.6px solid {p.text_muted}; border-bottom: 1.6px solid {p.text_muted};
    margin-right: 12px; margin-bottom: 3px; transform: rotate(-45deg);
}}
QComboBox QAbstractItemView {{
    background: {p.surface}; border: 1px solid {p.border_strong}; border-radius: 10px;
    selection-background-color: {p.surface_high}; selection-color: {p.text};
    padding: 5px; font-size: {fs["input"]}px; outline: none;
}}
QLabel[role="fieldLabel"] {{ color: {p.text_muted}; font-size: {fs["input"]}px; padding-top: 2px; }}

/* spin buttons: clean chevron pair instead of the stock arrows */
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border; subcontrol-position: top right;
    width: 26px; border-left: 1px solid {p.border}; border-bottom: 1px solid {p.border};
    border-top-right-radius: {RADIUS_CONTROL - 1}px; background: transparent;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right;
    width: 26px; border-left: 1px solid {p.border};
    border-bottom-right-radius: {RADIUS_CONTROL - 1}px; background: transparent;
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {p.surface_high}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: none; width: 7px; height: 7px;
    border-left: 1.6px solid {p.text_muted}; border-top: 1.6px solid {p.text_muted};
    margin-bottom: 2px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: none; width: 7px; height: 7px;
    border-left: 1.6px solid {p.text_muted}; border-bottom: 1.6px solid {p.text_muted};
    margin-top: 2px;
}}
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled {{ border-color: {p.text_faint}; }}

QCheckBox {{ spacing: 9px; font-size: {fs["input"]}px; color: {p.text}; }}
QCheckBox::indicator {{
    width: 17px; height: 17px; border: 1px solid {p.border_strong};
    border-radius: 5px; background: {p.surface_alt};
}}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; }}

/* ================= tab bar (log terminal) ================= */
#LogTabBar::tab {{
    background: transparent; color: {p.text_muted}; font-size: {fs["small"]}px;
    padding: 7px 13px; margin-right: 4px; border: 1px solid transparent;
    border-radius: 8px;
}}
#LogTabBar::tab:hover {{ background: {p.surface_alt}; color: {p.text}; }}
#LogTabBar::tab:selected {{
    background: {p.surface_high}; color: {p.text}; font-weight: 600;
    border-color: {p.border_strong};
}}

/* ================= log console ================= */
#LogConsole {{
    background: {p.log_bg}; border: 1px solid {p.border}; border-radius: 12px;
    color: {p.log_text}; font-family: {mono}; font-size: {fs["log"]}px; padding: 12px;
}}
#LogFilter {{
    background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 8px;
    padding: 7px 10px; font-size: {fs["small"]}px; color: {p.text};
    selection-background-color: {p.accent}; selection-color: {p.accent_text};
}}
#LogFilter:focus {{ border-color: {alpha(p.accent, 0.85)}; }}

/* ================= tables ================= */
QTableWidget {{
    background: {p.surface}; border: 1px solid {p.border}; border-radius: 12px;
    gridline-color: {p.border}; selection-background-color: {p.surface_alt};
    selection-color: {p.text}; font-size: {fs["small"] + 1}px;
}}
QTableWidget::item {{ padding: 7px 10px; border: none; }}
QTableWidget::item:selected {{ background: {p.surface_alt}; color: {p.text}; }}
QHeaderView::section {{
    background: {p.surface_alt}; color: {p.text_muted}; border: none;
    border-bottom: 1px solid {p.border}; padding: 9px 10px;
    font-size: {fs["tiny"]}px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {p.surface_alt}; border: none; }}
QTableWidget QLineEdit, QTableWidget QSpinBox, QTableWidget QComboBox {{
    padding: 4px 8px; border-radius: 7px; font-size: {fs["small"]}px;
}}

/* ================= misc ================= */
QFrame[frameShape="4"] {{ background: {p.border}; max-height: 1px; }}
#StatusDot {{
    border-radius: 7px; min-width: 11px; max-width: 11px;
    min-height: 11px; max-height: 11px;
}}
"""


# --------------------------------------------------------------------------- #
# effects & colour helpers
# --------------------------------------------------------------------------- #
def alpha(color: str, factor: float) -> str:
    """``#AARRGGBB`` (Qt stylesheet order) with the given opacity."""
    q = QColor(color)
    opacity = max(0, min(255, int(255 * factor)))
    return QColor(q.red(), q.green(), q.blue(), opacity).name(QColor.NameFormat.HexArgb)


def dim(color: str, factor: float = 0.5) -> str:
    return alpha(color, factor)


def status_color(palette: Palette, status: str) -> str:
    return {
        "running": palette.running,
        "partial": palette.partial,
        "starting": palette.partial,
        "stopping": palette.partial,
        "stopped": palette.stopped,
        "error": palette.error,
    }.get(status, palette.stopped)


def card_shadow(
    parent: QWidget,
    palette: Palette,
    *,
    blur: int = SHADOW_CARD,
    offset: int = 5,
) -> QGraphicsDropShadowEffect:
    effect = QGraphicsDropShadowEffect(parent)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset)
    effect.setColor(QColor(palette.shadow))
    return effect


# --------------------------------------------------------------------------- #
# application wide helpers
# --------------------------------------------------------------------------- #
def apply_theme(app: QApplication, mode: ThemeMode = "dark", *, font_size: int = FS_BASE) -> Palette:
    """Apply the palette + type scale to the whole application."""
    palette = palette_for(mode)
    app.setStyleSheet(build_stylesheet(palette, base_size=font_size))
    app.setFont(base_font(font_size))
    qt_palette = app.palette()
    qt_palette.setColor(qt_palette.ColorRole.Window, QColor(palette.bg))
    qt_palette.setColor(qt_palette.ColorRole.Base, QColor(palette.surface))
    qt_palette.setColor(qt_palette.ColorRole.Text, QColor(palette.text))
    qt_palette.setColor(qt_palette.ColorRole.WindowText, QColor(palette.text))
    qt_palette.setColor(qt_palette.ColorRole.Button, QColor(palette.surface))
    qt_palette.setColor(qt_palette.ColorRole.ButtonText, QColor(palette.text))
    qt_palette.setColor(qt_palette.ColorRole.Highlight, QColor(palette.accent))
    qt_palette.setColor(qt_palette.ColorRole.HighlightedText, QColor(palette.accent_text))
    qt_palette.setColor(qt_palette.ColorRole.ToolTipBase, QColor(palette.surface_high))
    qt_palette.setColor(qt_palette.ColorRole.ToolTipText, QColor(palette.text))
    qt_palette.setColor(qt_palette.ColorRole.PlaceholderText, QColor(palette.text_faint))
    app.setPalette(qt_palette)
    app.setProperty("themeMode", mode)
    os.environ["PORTPULSE_THEME"] = mode
    return palette
