"""JSON storage: project registry (``~/.portpulse/projects.json``) and the
global runtime registry (``~/.portpulse/runtime.json``).

No database is used anywhere; every store is a UTF-8 JSON file written
atomically via :mod:`portpulse.core.atomic_io`.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Iterable, Mapping

from portpulse.core.atomic_io import atomic_write_json, read_json
from portpulse.core.paths import PortPulsePaths
from portpulse.core.snapshot import SnapshotWriter
from portpulse.errors import CorruptJsonError, StorageError, ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ProjectRuntimeSnapshot

__all__ = ["ProjectStore", "RuntimeRegistry", "SCHEMA_VERSION", "validate_registry_payload"]

SCHEMA_VERSION = 1


def validate_registry_payload(payload: Mapping[str, Any]) -> None:
    """Structural check for ``~/.portpulse/runtime.json``."""
    if not isinstance(payload, Mapping):
        raise ValidationError("registry payload must be an object")
    if "updated_at" not in payload or "projects" not in payload:
        raise ValidationError("registry payload must contain 'updated_at' and 'projects'")
    projects = payload["projects"]
    if not isinstance(projects, list):
        raise ValidationError("registry 'projects' must be a list")
    for item in projects:
        ProjectRuntimeSnapshot.validate_payload(item)


def _backup_corrupt(path: Path) -> Path:
    """Move a corrupt JSON file aside instead of silently destroying user data."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        path.replace(backup)
    except OSError:
        backup = path
    return backup


class ProjectStore:
    """Loads/saves the global project configuration list."""

    def __init__(self, path: str | Path | None = None) -> None:
        paths = PortPulsePaths()
        self.path = Path(path) if path is not None else paths.projects_file
        self._projects: list[ProjectConfig] | None = None

    # ------------------------------------------------------------------ #
    # loading / saving
    # ------------------------------------------------------------------ #
    def load(self, *, reload: bool = False) -> list[ProjectConfig]:
        if self._projects is not None and not reload:
            return self._projects
        data = read_json(self.path, default=None)
        if data is None:
            self._projects = []
            return self._projects
        if not isinstance(data, Mapping):
            raise CorruptJsonError(f"{self.path} must contain a JSON object")
        version = data.get("version", SCHEMA_VERSION)
        if version != SCHEMA_VERSION:
            raise CorruptJsonError(f"{self.path} has unsupported version {version!r}")
        raw_projects = data.get("projects", [])
        if not isinstance(raw_projects, list):
            raise CorruptJsonError(f"{self.path}: 'projects' must be a list")
        try:
            self._projects = [ProjectConfig.from_dict(item) for item in raw_projects]
        except ValidationError:
            _backup_corrupt(self.path)
            raise
        return self._projects

    def save(self, projects: Iterable[ProjectConfig] | None = None) -> Path:
        if projects is not None:
            self._projects = list(projects)
        if self._projects is None:
            self._projects = []
        for project in self._projects:
            project.validate()
        payload = {
            "version": SCHEMA_VERSION,
            "projects": [project.to_dict() for project in self._projects],
        }
        path = atomic_write_json(self.path, payload, indent=2, sort_keys=False)
        return path

    # ------------------------------------------------------------------ #
    # mutations
    # ------------------------------------------------------------------ #
    @property
    def projects(self) -> list[ProjectConfig]:
        return self.load()

    def get(self, project_id: str) -> ProjectConfig:
        for project in self.load():
            if project.id == project_id or project.name == project_id:
                return project
        raise ValidationError(f"unknown project: {project_id!r}")

    def add(self, project: ProjectConfig) -> ProjectConfig:
        project.validate()
        projects = self.load()
        if any(p.id == project.id for p in projects):
            raise ValidationError(f"duplicate project id: {project.id}")
        projects.append(project)
        self.save(projects)
        return project

    def update(self, project: ProjectConfig) -> ProjectConfig:
        project.validate()
        project.touch()
        projects = self.load()
        for index, existing in enumerate(projects):
            if existing.id == project.id:
                projects[index] = project
                self.save(projects)
                return project
        raise ValidationError(f"unknown project id: {project.id}")

    def remove(self, project_id: str) -> bool:
        projects = self.load()
        kept = [p for p in projects if p.id != project_id and p.name != project_id]
        if len(kept) == len(projects):
            return False
        self.save(kept)
        return True

    # ------------------------------------------------------------------ #
    # import / export
    # ------------------------------------------------------------------ #
    def export_to(self, dest: str | Path) -> Path:
        payload = {
            "version": SCHEMA_VERSION,
            "projects": [p.to_dict() for p in self.load()],
        }
        return atomic_write_json(dest, payload, indent=2)

    def import_from(self, src: str | Path, *, mode: str = "merge") -> list[ProjectConfig]:
        """Import projects from another ``projects.json``.

        ``mode="merge"`` keeps local projects and replaces same-id entries,
        ``mode="replace"`` drops the local list first.
        """
        if mode not in {"merge", "replace"}:
            raise ValueError(f"unknown import mode: {mode!r}")
        data = read_json(src, default=None)
        if not isinstance(data, Mapping):
            raise CorruptJsonError(f"{src} does not contain a JSON object")
        raw_projects = data.get("projects", [])
        if not isinstance(raw_projects, list):
            raise CorruptJsonError(f"{src}: 'projects' must be a list")
        incoming = [ProjectConfig.from_dict(item) for item in raw_projects]

        if mode == "replace":
            merged = incoming
        else:
            merged = list(self.load())
            by_id = {p.id: i for i, p in enumerate(merged)}
            for project in incoming:
                if project.id in by_id:
                    merged[by_id[project.id]] = project
                else:
                    merged.append(project)
        self.save(merged)
        return merged


class RuntimeRegistry:
    """Global registry aggregating every project snapshot (``~/.portpulse/runtime.json``).

    Shape::

        {
          "updated_at": "...",
          "projects": [ <project snapshot, including its own updated_at> ]
        }
    """

    def __init__(self, path: str | Path | None = None) -> None:
        paths = PortPulsePaths()
        self.path = Path(path) if path is not None else paths.registry_file
        self._writer = SnapshotWriter(self.path, validator=validate_registry_payload)
        self._projects: dict[str, dict[str, Any]] = {}
        self._loaded = False

    # ------------------------------------------------------------------ #
    def load(self) -> dict[str, Any]:
        if not self._loaded:
            data = read_json(self.path, default=None)
            if isinstance(data, Mapping):
                for item in data.get("projects", []):
                    if isinstance(item, Mapping) and item.get("root_dir"):
                        self._projects[str(item["root_dir"])] = dict(item)
            self._loaded = True
        return {
            "updated_at": self._payload().get("updated_at") or "",
            "projects": list(self._projects.values()),
        }

    def _payload(self) -> dict[str, Any]:
        from portpulse.models.runtime import local_iso

        return {
            "updated_at": local_iso(),
            "projects": [self._projects[key] for key in sorted(self._projects)],
        }

    def update(self, project_snapshot: Mapping[str, Any]) -> bool:
        """Register/refresh one project snapshot. Returns ``True`` when written."""
        ProjectRuntimeSnapshot.validate_payload(project_snapshot)
        key = str(project_snapshot["root_dir"])
        self._projects[key] = dict(project_snapshot)
        self._loaded = True
        return self._writer.write_if_changed(self._payload())

    def remove(self, root_dir: str | Path) -> bool:
        key = Path(root_dir).as_posix()
        if key not in self._projects:
            key = str(root_dir)
        if key not in self._projects:
            return False
        del self._projects[key]
        self._writer.write_if_changed(self._payload())
        return True

    def contains(self, root_dir: str | Path) -> bool:
        """Whether a workspace is already registered (avoids duplicate writes)."""
        self.load()
        return Path(root_dir).as_posix() in self._projects or str(root_dir) in self._projects

    def clear(self) -> None:
        self._projects.clear()
        self._loaded = True
        self._writer.write_if_changed(self._payload())

    def project_snapshots(self) -> list[dict[str, Any]]:
        return [self._projects[key] for key in sorted(self._projects)]

    def prune_missing(self, known_root_dirs: Iterable[str]) -> list[str]:
        """Drop registry entries whose workspace no longer exists."""
        known = {Path(p).as_posix() for p in known_root_dirs}
        stale = [k for k in self._projects if k not in known and Path(k).as_posix() not in known]
        for key in stale:
            del self._projects[key]
        if stale:
            self._writer.write_if_changed(self._payload())
        return stale


def load_registry_payload(path: str | Path) -> dict[str, Any] | None:
    """Read the raw registry file (helper used by the UI and by tests)."""
    try:
        data = read_json(path, default=None)
    except StorageError:
        return None
    return data if isinstance(data, Mapping) else None
