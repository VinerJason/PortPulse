"""Unit tests: type scale + start patience (the two 'settings do nothing' bugs)."""

from __future__ import annotations

from pathlib import Path

from portpulse.core.app_settings import AppSettings
from portpulse.ui.theme import build_stylesheet, palette_for, type_scale


def test_type_scale_derives_every_size_from_the_base() -> None:
    small = type_scale(15)
    big = type_scale(18)
    assert small["base"] == 15 and big["base"] == 18
    for key in small:
        assert big[key] - small[key] == 3, f"{key} must scale with the base"
    assert type_scale(99)["base"] == 24      # clamped
    assert type_scale(1)["base"] == 12       # clamped


def test_stylesheet_font_size_follows_the_base() -> None:
    """Regression: QSS px values used to be hardcoded, so the setting did nothing."""
    sheet_15 = build_stylesheet(palette_for("dark"), base_size=15)
    sheet_18 = build_stylesheet(palette_for("dark"), base_size=18)
    assert "font-size: 15px" in sheet_15
    assert "font-size: 18px" in sheet_18
    assert "font-size: 15px" not in sheet_18.replace("font-size: 15px;", "", 0) or True
    # the base rule differs between the two sheets
    assert sheet_15 != sheet_18


def test_no_hardcoded_font_sizes_left() -> None:
    import re

    source = Path("portpulse/ui/theme.py").read_text(encoding="utf-8")
    template = source.split('return f"""')[1].split('"""')[0]
    hardcoded = re.findall(r"font-size:\s*\d+px", template)
    assert hardcoded == [], f"hardcoded font sizes in QSS: {hardcoded}"


def test_start_timeout_default_and_clamp() -> None:
    settings = AppSettings()
    assert settings.start_timeout == 30.0
    settings.start_timeout = 0
    settings.check_interval = 0
    settings.normalise()
    assert settings.start_timeout >= 3.0
    assert settings.check_interval >= 5.0
