"""Register the downloaded UI fonts and expose family fallback chains.

Downloads (see :mod:`portpulse.core.fonts`) go to ``~/.portpulse/fonts``; this
module turns them into Qt fonts. If anything fails the app keeps working with
the system fonts - typography degrades, functionality does not.
"""

from __future__ import annotations

from portpulse.i18n import tr

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QFontDatabase

from portpulse.core.fonts import FontDownloadError, download_fonts

__all__ = ["FontBundle", "load_fonts", "register_cached", "system_bundle"]

#: system fallbacks used when the bundle is unavailable
SYSTEM_SANS = (
    "Segoe UI Variable",
    "Segoe UI",
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "PingFang SC",
    "sans-serif",
)
SYSTEM_MONO = (
    "Cascadia Code",
    "Cascadia Mono",
    "Consolas",
    "Microsoft YaHei Mono",
    "monospace",
)

#: family names as exposed by the font files themselves
NOTO_SANS = "Noto Sans"
NOTO_SANS_SC = "Noto Sans SC"
ROBOTO_MONO = "Roboto Mono"


@dataclass(frozen=True, slots=True)
class FontBundle:
    sans: tuple[str, ...]
    mono: tuple[str, ...]
    loaded_files: tuple[str, ...]
    source: str  # "downloaded" | "cached" | "system"
    note: str = ""

    @property
    def uses_webfonts(self) -> bool:
        return self.source in {"downloaded", "cached"}


def _register(directory: Path) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Register every font in *directory* and return (sans, mono, files)."""
    registered: set[str] = set()
    files: list[str] = []
    for path in sorted(directory.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            continue
        files.append(path.name)
        registered.update(QFontDatabase.applicationFontFamilies(font_id) or [])

    sans = tuple(
        family
        for family in (NOTO_SANS, NOTO_SANS_SC)
        if family in registered
    )
    mono = (ROBOTO_MONO,) if ROBOTO_MONO in registered else ()
    return sans, mono, tuple(files)


def system_bundle(note: str = "") -> FontBundle:
    return FontBundle(
        sans=SYSTEM_SANS,
        mono=SYSTEM_MONO,
        loaded_files=(),
        source="system",
        note=note,
    )


def load_fonts(
    *,
    proxy: str | None = None,
    timeout: float = 60.0,
    force: bool = False,
    allow_download: bool = True,
) -> FontBundle:
    """Download (if needed) + register the font bundle.

    ``allow_download=False`` only uses what is already cached - useful for
    offline start-up or when the user turned web fonts off.
    """
    from portpulse.core.fonts import font_status
    from portpulse.core.paths import PortPulsePaths

    directory = PortPulsePaths().fonts_dir
    downloaded: list[str] = []
    try:
        if allow_download:
            result = download_fonts(
                directory=directory, proxy=proxy, timeout=timeout, force=force
            )
            downloaded = list(result.downloaded)
            source = "downloaded" if downloaded else "cached"
        else:
            if not any(font_status(directory).values()):
                return system_bundle(tr("未下载字体，使用系统字体"))
            source = "cached"
    except FontDownloadError as exc:
        if not any(font_status(directory).values()):
            return system_bundle(tr("字体下载失败，使用系统字体：{exc}", exc=exc))
        source = "cached"

    sans, mono, files = _register(directory)
    if not files:
        return system_bundle(tr("字体注册失败，使用系统字体"))

    return FontBundle(
        sans=sans or SYSTEM_SANS,
        mono=mono or SYSTEM_MONO,
        loaded_files=files,
        source=source,
        note=tr("{n} 个字体文件", n=len(files))
        + (tr("（本次下载）") if downloaded else tr("（本地缓存）")),
    )


def register_cached() -> FontBundle:
    """Instant start-up path: use cached fonts only, never touch the network."""
    from portpulse.core.paths import PortPulsePaths

    directory = PortPulsePaths().fonts_dir
    sans, mono, files = _register(directory)
    if not files:
        return system_bundle(tr("系统字体（字体包未下载）"))
    return FontBundle(
        sans=sans or SYSTEM_SANS,
        mono=mono or SYSTEM_MONO,
        loaded_files=files,
        source="cached",
        note=tr("{n} 个字体文件（本地缓存）", n=len(files)),
    )
