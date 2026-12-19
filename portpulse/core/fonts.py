"""Download & cache the UI fonts (no Qt dependency here).

Font bundle: **Noto Sans** (latin) + **Noto Sans SC** (chinese) for UI text and
**Roboto Mono** for logs/commands. Files land in ``~/.portpulse/fonts`` and are
registered by :mod:`portpulse.ui.font_loader`.

Latin fonts are fetched from the Google Fonts CSS API (which serves static TTF
when asked with a non browser user agent); the CJK face comes from the
google/fonts repository as a single variable font. All downloads honour an
optional HTTP proxy (e.g. ``http://127.0.0.1:7890``).
"""

from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from portpulse.core.paths import PortPulsePaths
from portpulse.errors import PortPulseError
from portpulse.i18n import tr

__all__ = [
    "FontFiles",
    "FontDownloadError",
    "DEFAULT_PROXY",
    "download_fonts",
    "font_status",
]

#: local proxy commonly used for outbound traffic on this machine
DEFAULT_PROXY = "http://127.0.0.1:7890"

_GOOGLE_CSS = "https://fonts.googleapis.com/css?family=Noto+Sans:400,500,700|Roboto+Mono:400,500"
_CJK_URL = "https://github.com/google/fonts/raw/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf"

#: (family, weight) -> stable file name
_GOOGLE_FILES: dict[tuple[str, int], str] = {
    ("Noto Sans", 400): "NotoSans-Regular.ttf",
    ("Noto Sans", 500): "NotoSans-Medium.ttf",
    ("Noto Sans", 700): "NotoSans-Bold.ttf",
    ("Roboto Mono", 400): "RobotoMono-Regular.ttf",
    ("Roboto Mono", 500): "RobotoMono-Medium.ttf",
}
_CJK_FILE = "NotoSansSC-wght.ttf"

_CSS_BLOCK = re.compile(
    r"font-family:\s*'(?P<family>[^']+)';\s*"
    r"font-style:\s*\w+;\s*"
    r"font-weight:\s*(?P<weight>\d+);"
    r".*?src:\s*url\((?P<url>[^)]+)\)\s*format\('truetype'\)",
    re.DOTALL,
)


class FontDownloadError(PortPulseError):
    """Raised when the font bundle cannot be prepared."""


@dataclass(frozen=True, slots=True)
class FontFiles:
    """Result of :func:`download_fonts`."""

    directory: Path
    files: tuple[Path, ...]
    downloaded: tuple[str, ...]
    reused: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return bool(self.files)


# --------------------------------------------------------------------------- #
# http helpers
# --------------------------------------------------------------------------- #
def _opener(proxy: str | None, timeout: float) -> urllib.request.OpenerDirector:
    handlers: list[urllib.request.BaseHandler] = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))  # honour system defaults
    opener = urllib.request.build_opener(*handlers)
    opener.addheaders = [("User-Agent", "PortPulse/font-fetch")]
    return opener


def _fetch(opener: urllib.request.OpenerDirector, url: str, timeout: float) -> bytes:
    with opener.open(url, timeout=timeout) as response:
        return response.read()


def _google_font_sources(
    opener: urllib.request.OpenerDirector, timeout: float
) -> dict[tuple[str, int], str]:
    css = _fetch(opener, _GOOGLE_CSS, timeout).decode("utf-8", "replace")
    sources: dict[tuple[str, int], str] = {}
    for match in _CSS_BLOCK.finditer(css):
        family = match.group("family")
        weight = int(match.group("weight"))
        key = (family, weight)
        if key in _GOOGLE_FILES:
            sources[key] = match.group("url")
    missing = set(_GOOGLE_FILES) - set(sources)
    if missing:
        raise FontDownloadError(f"Google Fonts CSS did not return: {sorted(missing)}")
    return sources


# --------------------------------------------------------------------------- #
# public api
# --------------------------------------------------------------------------- #
def download_fonts(
    *,
    directory: Path | None = None,
    proxy: str | None = DEFAULT_PROXY,
    timeout: float = 60.0,
    progress: Callable[[str], None] | None = None,
    force: bool = False,
) -> FontFiles:
    """Make sure every font file exists locally; returns the file list.

    Existing files are reused unless ``force=True``. A network failure is fatal
    only when the bundle is incomplete - a cached bundle always works offline.
    """
    target = Path(directory) if directory is not None else PortPulsePaths().fonts_dir
    target.mkdir(parents=True, exist_ok=True)

    expected = list(_GOOGLE_FILES.values()) + [_CJK_FILE]
    if not force:
        cached = [
            name
            for name in expected
            if (target / name).is_file() and (target / name).stat().st_size > 1024
        ]
        if len(cached) == len(expected):
            # fully cached: never touch the network on start-up
            return FontFiles(
                directory=target,
                files=tuple(target / name for name in expected),
                downloaded=(),
                reused=tuple(expected),
            )

    wanted: dict[str, str] = {}
    errors: list[str] = []
    opener = _opener(proxy, timeout)
    try:
        sources = _google_font_sources(opener, timeout)
        for key, filename in _GOOGLE_FILES.items():
            wanted[filename] = sources[key]
    except Exception as exc:  # noqa: BLE001 - fall back to whatever is cached
        errors.append(f"google fonts: {exc}")
    wanted.setdefault(_CJK_FILE, _CJK_URL)

    downloaded: list[str] = []
    reused: list[str] = []
    files: list[Path] = []
    for filename, url in wanted.items():
        path = target / filename
        if path.is_file() and path.stat().st_size > 1024 and not force:
            files.append(path)
            reused.append(filename)
            continue
        if progress is not None:
            progress(tr("下载 {name}…", name=filename))
        try:
            payload = _fetch(opener, url, timeout)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{filename}: {exc}")
            continue
        if len(payload) < 1024:
            errors.append(f"{filename}: payload too small")
            continue
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(payload)
        tmp.replace(path)
        files.append(path)
        downloaded.append(filename)

    if not files:
        raise FontDownloadError(
            "no font could be prepared: " + "; ".join(errors) if errors else "no fonts available"
        )
    return FontFiles(
        directory=target,
        files=tuple(sorted(files)),
        downloaded=tuple(downloaded),
        reused=tuple(sorted(reused)),
    )


def font_status(directory: Path | None = None) -> dict[str, bool]:
    """Which expected files are already cached (used by the settings page)."""
    target = Path(directory) if directory is not None else PortPulsePaths().fonts_dir
    expected = list(_GOOGLE_FILES.values()) + [_CJK_FILE]
    return {name: (target / name).is_file() for name in expected}
