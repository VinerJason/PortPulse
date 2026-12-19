"""App level preferences (pure JSON, no database)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from portpulse.core.atomic_io import atomic_write_json, read_json
from portpulse.core.paths import PortPulsePaths

__all__ = ["AppSettings", "FONT_SIZES", "LOG_LINE_CHOICES"]


FONT_SIZES: tuple[int, ...] = (15, 16, 17, 18)
LOG_LINE_CHOICES: tuple[int, ...] = (500, 1000, 2000, 5000)


@dataclass(slots=True)
class AppSettings:
    """Persisted UI preferences (``~/.portpulse/config/settings.json``)."""

    # appearance
    theme: str = "dark"
    language: str = "zh"              # zh | en (applied at startup)
    font_size: int = 15
    use_webfonts: bool = True
    font_proxy: str = "http://127.0.0.1:7890"
    # behaviour
    close_to_tray: bool = True
    autostart: bool = False
    check_interval: float = 20.0
    start_timeout: float = 30.0       # seconds to wait for the port to open
    gitignore_mode: str = "prompt"    # append | prompt | off
    log_lines: int = 2000
    # scanner
    port_scan_start: int = 3000
    port_scan_end: int = 9999
    # window
    window_width: int = 1360
    window_height: int = 880
    extra: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ #
    @classmethod
    def load(cls, path: str | Path | None = None) -> AppSettings:
        paths = PortPulsePaths()
        target = Path(path) if path is not None else paths.settings_file
        data = read_json(target, default=None)
        if not isinstance(data, dict):
            return cls()
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        kwargs = {k: v for k, v in data.items() if k in known and k != "extra"}
        settings = cls(**kwargs)
        settings.extra = dict(data.get("extra") or {})
        settings.normalise()
        return settings

    def normalise(self) -> AppSettings:
        if self.theme not in {"dark", "light"}:
            self.theme = "dark"
        if self.language not in {"zh", "en"}:
            self.language = "zh"
        if self.font_size not in FONT_SIZES:
            self.font_size = 15
        if self.gitignore_mode not in {"append", "prompt", "off"}:
            self.gitignore_mode = "prompt"
        if self.log_lines not in LOG_LINE_CHOICES:
            self.log_lines = 2000
        self.check_interval = max(5.0, float(self.check_interval or 20.0))
        self.start_timeout = max(3.0, float(self.start_timeout or 30.0))
        self.port_scan_start = max(1, min(65535, int(self.port_scan_start)))
        self.port_scan_end = max(self.port_scan_start, min(65535, int(self.port_scan_end)))
        return self

    def save(self, path: str | Path | None = None) -> Path:
        paths = PortPulsePaths()
        target = Path(path) if path is not None else paths.settings_file
        return atomic_write_json(target, asdict(self), indent=2)

    def fonts_dir(self) -> Path:
        return PortPulsePaths().fonts_dir
