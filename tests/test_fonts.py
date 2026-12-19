"""Unit tests: font bundle download & cache (offline friendly)."""

from __future__ import annotations

from pathlib import Path

import pytest

from portpulse.core.fonts import (
    FontDownloadError,
    _CSS_BLOCK,
    _GOOGLE_FILES,
    download_fonts,
    font_status,
)


def test_font_status_on_empty_directory(tmp_path: Path) -> None:
    status = font_status(tmp_path)
    assert status
    assert not any(status.values())


def test_cached_bundle_short_circuits_the_network(tmp_path: Path) -> None:
    """A complete cache must be usable without any network access."""
    names = list(_GOOGLE_FILES.values()) + ["NotoSansSC-wght.ttf"]
    for name in names:
        (tmp_path / name).write_bytes(b"0" * 4096)

    result = download_fonts(directory=tmp_path, proxy="http://127.0.0.1:1", timeout=1.0)
    assert result.complete
    assert set(result.reused) == set(names)
    assert result.downloaded == ()


def test_partial_cache_without_network_raises(tmp_path: Path) -> None:
    (tmp_path / "NotoSansSC-wght.ttf").write_bytes(b"0" * 4096)
    with pytest.raises(FontDownloadError):
        download_fonts(
            directory=tmp_path, proxy="http://127.0.0.1:1", timeout=1.0, force=True
        )


def test_tiny_payloads_are_rejected(tmp_path: Path) -> None:
    (tmp_path / "NotoSansSC-wght.ttf").write_bytes(b"tiny")
    assert font_status(tmp_path)["NotoSansSC-wght.ttf"] is True  # file exists...
    with pytest.raises(FontDownloadError):
        download_fonts(directory=tmp_path, proxy="http://127.0.0.1:1", timeout=1.0, force=True)


def test_css_parser_extracts_static_ttf_urls() -> None:
    css = """
@font-face {
  font-family: 'Noto Sans';
  font-style: normal;
  font-weight: 400;
  src: url(https://fonts.gstatic.com/s/notosans/v42/aaa.ttf) format('truetype');
}
@font-face {
  font-family: 'Roboto Mono';
  font-style: normal;
  font-weight: 500;
  src: url(https://fonts.gstatic.com/s/robotomono/v23/bbb.ttf) format('truetype');
}
"""
    found = {
        (m.group("family"), int(m.group("weight"))): m.group("url")
        for m in _CSS_BLOCK.finditer(css)
    }
    assert found[("Noto Sans", 400)] == "https://fonts.gstatic.com/s/notosans/v42/aaa.ttf"
    assert found[("Roboto Mono", 500)] == "https://fonts.gstatic.com/s/robotomono/v23/bbb.ttf"
    assert set(found) <= set(_GOOGLE_FILES) | {("Roboto Mono", 500)}
