"""AI-agent runtime snapshot builder and change-aware writer.

Two snapshot layers exist:

1. **project level** - ``<root_dir>/.dev-runtime.json`` (next to the code)
2. **global registry** - ``~/.portpulse/runtime.json`` (all registered projects)

Both are written atomically and only when something an agent would care about
actually changed: status, pid, uptime bucket, ``last_error`` - or a config edit.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from portpulse.core.atomic_io import atomic_write_json, read_json
from portpulse.errors import StorageError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ProjectRuntimeSnapshot, ServiceRuntime

__all__ = ["SnapshotWriter", "build_project_snapshot", "snapshot_from_runtime"]


def build_project_snapshot(
    project: ProjectConfig,
    runtimes: Iterable[ServiceRuntime],
    *,
    now: float | None = None,
) -> dict[str, Any]:
    """Build the compact project snapshot payload (see models.runtime docstring)."""
    snap = ProjectRuntimeSnapshot(
        workspace=project.name,
        root_dir=project.root_path.as_posix(),
        services=list(runtimes),
    )
    payload = snap.to_dict(now=now)
    ProjectRuntimeSnapshot.validate_payload(payload)
    return payload


def snapshot_from_runtime(
    workspace: str,
    root_dir: str,
    runtimes: Iterable[ServiceRuntime],
    *,
    now: float | None = None,
) -> dict[str, Any]:
    snap = ProjectRuntimeSnapshot(
        workspace=workspace,
        root_dir=Path(root_dir).as_posix(),
        services=list(runtimes),
    )
    return snap.to_dict(now=now)


class SnapshotWriter:
    """Writes a JSON snapshot only when its meaningful content changed.

    The cached signature covers every payload key except ``updated_at``, so the
    four documented triggers (status / pid / uptime bucket / last_error) and any
    config edit produce a write, while a no-op 20s heartbeat produces none.

    ``validator`` customises the structural check (the global registry uses its
    own payload shape).
    """

    def __init__(
        self,
        path: str | Path,
        *,
        indent: int | None = 2,
        validator: Callable[[Mapping[str, Any]], None] | None = None,
    ) -> None:
        self.path = Path(path)
        self.indent = indent
        self._validate = validator or ProjectRuntimeSnapshot.validate_payload
        self._signature: str | None = None
        self._seeded = False

    # ------------------------------------------------------------------ #
    @property
    def signature(self) -> str | None:
        return self._signature

    def _seed(self) -> None:
        """Load the signature of an existing file once (cold start)."""
        if self._seeded:
            return
        self._seeded = True
        try:
            existing = read_json(self.path, default=None)
        except StorageError:
            existing = None
        if isinstance(existing, Mapping):
            self._signature = ProjectRuntimeSnapshot.content_signature(existing)

    def write_if_changed(self, payload: Mapping[str, Any]) -> bool:
        """Write *payload* when changed. Returns ``True`` when a write happened."""
        self._validate(payload)
        self._seed()
        signature = ProjectRuntimeSnapshot.content_signature(payload)
        if signature == self._signature:
            return False
        self.force_write(payload, signature=signature)
        return True

    def force_write(self, payload: Mapping[str, Any], *, signature: str | None = None) -> Path:
        """Always write (used after start/stop/crash where freshness matters)."""
        self._validate(payload)
        path = atomic_write_json(self.path, dict(payload), indent=self.indent)
        self._signature = signature or ProjectRuntimeSnapshot.content_signature(payload)
        self._seeded = True
        return path

    def invalidate(self) -> None:
        """Forget the cached signature (e.g. after an external file change)."""
        self._signature = None
        self._seeded = False


def write_project_snapshot(
    project: ProjectConfig,
    runtimes: Iterable[ServiceRuntime],
    *,
    writer: SnapshotWriter | None = None,
    now: float | None = None,
) -> bool:
    """Convenience: build + write-if-changed ``<root>/.dev-runtime.json``."""
    payload = build_project_snapshot(project, runtimes, now=now or time.time())
    writer = writer or SnapshotWriter(project.runtime_file)
    return writer.write_if_changed(payload)
