"""Well-known filesystem locations for PortPulse data.

Layout (everything is plain UTF-8 JSON, never a database)::

    ~/.portpulse/
        config/
            projects.json      project & service configuration
            settings.json      UI preferences
        runtime/
            runtime.json       global runtime registry (read by AI agents)
        fonts/                 downloaded UI fonts (Noto Sans / Roboto Mono)
        logs/                  reserved for future file logging

Set ``PORTPULSE_HOME`` to relocate the whole tree (used by tests).

Files written by older versions (flat ``~/.portpulse/*.json``) are migrated
into the new folders automatically, so nothing is lost on upgrade.
"""

from __future__ import annotations

from portpulse.i18n import tr

import os
import shutil
from pathlib import Path

from portpulse.errors import StorageError

__all__ = ["PortPulsePaths"]

ENV_HOME = "PORTPULSE_HOME"
PROJECTS_FILE = "projects.json"
REGISTRY_FILE = "runtime.json"
SETTINGS_FILE = "settings.json"

#: old flat location -> new location (relative to the home directory)
_LEGACY_MOVES: tuple[tuple[str, str], ...] = (
    (PROJECTS_FILE, f"config/{PROJECTS_FILE}"),
    (SETTINGS_FILE, f"config/{SETTINGS_FILE}"),
    (REGISTRY_FILE, f"runtime/{REGISTRY_FILE}"),
)


class PortPulsePaths:
    """Resolves (and creates) the JSON store locations."""

    def __init__(self, home: str | os.PathLike[str] | None = None) -> None:
        if home is None:
            env = os.environ.get(ENV_HOME)
            home = env if env else Path.home() / ".portpulse"
        self.home = Path(home).expanduser()

    # ------------------------------------------------------------------ #
    # directories
    # ------------------------------------------------------------------ #
    @property
    def config_dir(self) -> Path:
        return self.home / "config"

    @property
    def runtime_dir(self) -> Path:
        return self.home / "runtime"

    @property
    def fonts_dir(self) -> Path:
        return self.home / "fonts"

    @property
    def logs_dir(self) -> Path:
        return self.home / "logs"

    # ------------------------------------------------------------------ #
    # files
    # ------------------------------------------------------------------ #
    @property
    def projects_file(self) -> Path:
        return self.config_dir / PROJECTS_FILE

    @property
    def settings_file(self) -> Path:
        return self.config_dir / SETTINGS_FILE

    @property
    def registry_file(self) -> Path:
        return self.runtime_dir / REGISTRY_FILE

    def all_files(self) -> list[Path]:
        return [self.projects_file, self.settings_file, self.registry_file]

    # ------------------------------------------------------------------ #
    # lifecycle
    # ------------------------------------------------------------------ #
    def ensure_dirs(self) -> Path:
        for directory in (self.home, self.config_dir, self.runtime_dir, self.fonts_dir, self.logs_dir):
            try:
                directory.mkdir(parents=True, exist_ok=True)
            except OSError as exc:  # pragma: no cover - depends on host FS state
                raise StorageError(f"cannot create {directory}: {exc}") from exc
        return self.home

    def migrate_legacy(self) -> list[str]:
        """Move flat legacy files into the new folders. Returns moved paths."""
        moved: list[str] = []
        for old_name, new_rel in _LEGACY_MOVES:
            old = self.home / old_name
            new = self.home / new_rel
            if not old.is_file() or new.exists():
                continue
            try:
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(new))
                moved.append(str(new))
            except OSError:  # pragma: no cover - best effort migration
                continue
        return moved

    def bootstrap(self) -> Path:
        """Create the tree and migrate legacy files in one call."""
        self.ensure_dirs()
        self.migrate_legacy()
        return self.home

    def describe(self) -> dict[str, str]:
        """Human readable path map (shown in settings & about)."""
        return {
            tr("配置目录 config"): str(self.config_dir),
            tr("项目配置 projects"): str(self.projects_file),
            tr("运行时注册表 runtime"): str(self.registry_file),
            tr("界面字体 fonts"): str(self.fonts_dir),
            tr("日志目录 logs"): str(self.logs_dir),
        }
