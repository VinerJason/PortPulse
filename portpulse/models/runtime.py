"""Runtime state models and the exported AI-agent snapshot shape.

The exported project snapshot is intentionally compact (it is read by AI coding
agents, so every token counts)::

    {
      "updated_at": "2026-12-19T12:00:00+08:00",
      "workspace": "demo_lab",
      "root_dir": "C:/Users/<user>/Projects/demo_lab",
      "services": [
        {
          "name": "backend",
          "type": "fastapi",
          "status": "running",
          "port": 8001,
          "url": "http://127.0.0.1:8001",
          "cwd": ".../backend",
          "entry": "uvicorn app.main:app --port 8001",
          "pid": 18420,
          "last_error": null,
          "uptime": "5-30m"
        }
      ]
    }

``uptime`` is a coarse bucket on purpose: the snapshot is only rewritten when
status / pid / uptime bucket / last_error (or the config itself) change, so a
long running service does not cause disk churn every 20 seconds.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Mapping

from portpulse.errors import ValidationError

__all__ = [
    "ProjectRuntimeSnapshot",
    "ServiceRuntime",
    "ServiceStatus",
    "SNAPSHOT_SERVICE_KEYS",
    "SNAPSHOT_PROJECT_KEYS",
    "json_path",
    "local_iso",
    "uptime_bucket",
]

SNAPSHOT_PROJECT_KEYS: tuple[str, ...] = ("updated_at", "workspace", "root_dir", "services")
SNAPSHOT_SERVICE_KEYS: tuple[str, ...] = (
    "name",
    "type",
    "status",
    "port",
    "url",
    "cwd",
    "entry",
    "pid",
    "last_error",
    "uptime",
)


class ServiceStatus(str, Enum):
    """Lifecycle state of a single service."""

    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"

    @property
    def is_active(self) -> bool:
        return self in (ServiceStatus.STARTING, ServiceStatus.RUNNING, ServiceStatus.STOPPING)


#: uptime bucket boundaries in seconds -> label
_UPTIME_BUCKETS: tuple[tuple[float, str], ...] = (
    (60, "0-1m"),
    (300, "1-5m"),
    (1800, "5-30m"),
    (7200, "30m-2h"),
    (28800, "2-8h"),
)


def json_path(path: str) -> str:
    """Normalise a filesystem path for JSON output (forward slashes).

    JSON escapes every backslash, so ``C:\\Users\\x`` would double the token
    cost of every path in the agent-facing snapshot.
    """
    return str(path).replace("\\", "/")


def uptime_bucket(started_at: float | None, now: float | None = None) -> str | None:
    """Return the coarse uptime bucket for a process, or ``None`` when stopped.

    Buckets only change at coarse boundaries, which is exactly what the
    write-if-changed snapshot policy needs.
    """
    if started_at is None:
        return None
    if now is None:
        now = time.time()
    elapsed = max(0.0, float(now) - float(started_at))
    for limit, label in _UPTIME_BUCKETS:
        if elapsed < limit:
            return label
    return "8h+"


@dataclass(slots=True)
class ServiceRuntime:
    """Mutable runtime state of one service."""

    name: str
    type: str
    port: int
    cwd: str
    entry: str
    status: ServiceStatus = ServiceStatus.STOPPED
    pid: int | None = None
    last_error: str | None = None
    started_at: float | None = None
    exit_code: int | None = None
    root_pid: int | None = None  # process actually launched by the engine (may differ from pid)

    # ------------------------------------------------------------------ #
    def snapshot(self, now: float | None = None) -> dict[str, Any]:
        """Return the compact, agent-facing dict for this service."""
        if now is None:
            now = time.time()
        return {
            "name": self.name,
            "type": self.type,
            "status": self.status.value,
            "port": self.port,
            "url": f"http://127.0.0.1:{self.port}",
            "cwd": json_path(self.cwd),
            "entry": self.entry,
            "pid": self.pid,
            "last_error": self.last_error,
            "uptime": uptime_bucket(self.started_at if self.status.is_active else None, now),
        }

    def copy_state(self) -> ServiceRuntime:
        return ServiceRuntime(
            name=self.name,
            type=self.type,
            port=self.port,
            cwd=self.cwd,
            entry=self.entry,
            status=self.status,
            pid=self.pid,
            last_error=self.last_error,
            started_at=self.started_at,
            exit_code=self.exit_code,
            root_pid=self.root_pid,
        )


def local_iso(now: float | None = None) -> str:
    """Local ISO-8601 timestamp with UTC offset, e.g. ``2026-12-19T12:00:00+08:00``.

    Uses the UTC epoch conversion because Windows refuses ``astimezone()`` on
    naive datetimes that predate the epoch.
    """
    from datetime import datetime, timezone

    if now is None:
        return datetime.now().astimezone().isoformat(timespec="seconds")
    return (
        datetime.fromtimestamp(float(now), tz=timezone.utc)
        .astimezone()
        .isoformat(timespec="seconds")
    )


@dataclass(slots=True)
class ProjectRuntimeSnapshot:
    """A whole workspace snapshot, ready to be serialised."""

    workspace: str
    root_dir: str
    services: list[ServiceRuntime] = field(default_factory=list)
    updated_at: str = ""

    def to_dict(self, now: float | None = None) -> dict[str, Any]:
        if now is None:
            now = time.time()
        if not self.updated_at:
            self.updated_at = local_iso(now)
        return {
            "updated_at": self.updated_at,
            "workspace": self.workspace,
            "root_dir": self.root_dir,
            "services": [svc.snapshot(now) for svc in self.services],
        }

    @staticmethod
    def content_signature(payload: Mapping[str, Any]) -> str:
        """Signature of everything except ``updated_at``.

        Rewrites only happen when status / pid / uptime bucket / last_error (or
        any other content field) changes; the timestamp alone never triggers I/O.
        """
        import hashlib
        import json

        body = {k: v for k, v in payload.items() if k != "updated_at"}
        blob = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha1(blob.encode("utf-8")).hexdigest()

    @classmethod
    def validate_payload(cls, payload: Mapping[str, Any]) -> None:
        """Light structural check used by the registry and by tests."""
        missing = set(SNAPSHOT_PROJECT_KEYS) - set(payload)
        if missing:
            raise ValidationError(f"snapshot missing key(s): {', '.join(sorted(missing))}")
        services = payload.get("services")
        if not isinstance(services, list):
            raise ValidationError("snapshot services must be a list")
        for item in services:
            if not isinstance(item, Mapping):
                raise ValidationError("snapshot service entries must be objects")
            missing_keys = set(SNAPSHOT_SERVICE_KEYS) - set(item)
            if missing_keys:
                raise ValidationError(
                    f"snapshot service missing key(s): {', '.join(sorted(missing_keys))}"
                )


def snapshot_payloads(payload: Mapping[str, Any]) -> Iterable[Any]:
    """Yield every nested service payload of a project snapshot."""
    for item in payload.get("services", []):
        yield item
