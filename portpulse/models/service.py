"""Service configuration model.

Field contract (kept stable, this is the on-disk shape of ``projects.json``):

* ``id``                 stable identifier (uuid4 hex, 12 chars by default)
* ``name``               display name, e.g. ``backend``
* ``type``               one of :data:`SERVICE_TYPES`
* ``cwd``                working directory of the service
* ``command``            launch command, e.g. ``npm run dev``
* ``env``                optional extra environment variables
* ``port``               TCP port the service is expected to listen on
* ``health_url``         optional health check URL
* ``auto_open_browser``   open the service URL after a successful start
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping

from portpulse.errors import ValidationError

__all__ = ["SERVICE_TYPES", "ServiceConfig", "new_id"]

SERVICE_TYPES: tuple[str, ...] = ("fastapi", "nextjs", "python", "node", "custom")

_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
_NAME_RE = re.compile(r"^\S.*\S$|^\S$", re.DOTALL)


def new_id() -> str:
    """Return a short, filesystem/json friendly unique id."""
    return uuid.uuid4().hex[:12]


def _as_str(value: Any, field_name: str, *, allow_empty: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string, got {type(value).__name__}")
    text = value.strip()
    if not text and not allow_empty:
        raise ValidationError(f"{field_name} must not be empty")
    return text


@dataclass(slots=True)
class ServiceConfig:
    """One runnable sub-service inside a workspace/project."""

    name: str
    command: str
    cwd: str
    port: int
    id: str = field(default_factory=new_id)
    type: str = "custom"
    env: dict[str, str] = field(default_factory=dict)
    health_url: str | None = None
    auto_open_browser: bool = False

    # ------------------------------------------------------------------ #
    # validation
    # ------------------------------------------------------------------ #
    def validate(self) -> ServiceConfig:
        """Validate in place and return ``self`` for chaining."""
        self.name = _as_str(self.name, "name")
        if not _NAME_RE.match(self.name):
            raise ValidationError(f"name must not contain leading/trailing whitespace: {self.name!r}")
        self.command = _as_str(self.command, "command")
        self.cwd = _as_str(self.cwd, "cwd")

        if not isinstance(self.id, str) or not _ID_RE.match(self.id):
            raise ValidationError(f"id must match {_ID_RE.pattern}, got {self.id!r}")

        if isinstance(self.port, bool) or not isinstance(self.port, int):
            raise ValidationError(f"port must be an int, got {type(self.port).__name__}")
        if not 1 <= self.port <= 65535:
            raise ValidationError(f"port must be within 1..65535, got {self.port}")

        if not isinstance(self.type, str):
            raise ValidationError(f"type must be a string, got {type(self.type).__name__}")
        self.type = self.type.strip().lower() or "custom"
        if self.type not in SERVICE_TYPES:
            # Unknown type is normalised rather than rejected, so configs stay importable.
            self.type = "custom"

        if not isinstance(self.env, dict):
            raise ValidationError(f"env must be a dict, got {type(self.env).__name__}")
        self.env = {str(k): "" if v is None else str(v) for k, v in self.env.items()}

        if self.health_url is not None:
            self.health_url = _as_str(self.health_url, "health_url")
            if not re.match(r"^https?://", self.health_url, re.IGNORECASE):
                raise ValidationError(f"health_url must start with http:// or https://, got {self.health_url!r}")

        if not isinstance(self.auto_open_browser, bool):
            raise ValidationError(
                f"auto_open_browser must be a bool, got {type(self.auto_open_browser).__name__}"
            )
        return self

    # ------------------------------------------------------------------ #
    # serialisation
    # ------------------------------------------------------------------ #
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ServiceConfig:
        if not isinstance(data, Mapping):
            raise ValidationError(f"service entry must be an object, got {type(data).__name__}")
        unknown = set(data) - _FIELDS
        if unknown:
            raise ValidationError(f"unknown service field(s): {', '.join(sorted(unknown))}")
        cfg = cls(
            id=str(data.get("id") or new_id()),
            name=data.get("name", ""),
            type=data.get("type", "custom"),
            cwd=data.get("cwd", ""),
            command=data.get("command", ""),
            env=dict(data.get("env") or {}),
            port=data.get("port", 0),
            health_url=data.get("health_url"),
            auto_open_browser=bool(data.get("auto_open_browser", False)),
        )
        return cfg.validate()

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "cwd": self.cwd,
            "command": self.command,
            "env": dict(self.env),
            "port": self.port,
            "health_url": self.health_url,
            "auto_open_browser": self.auto_open_browser,
        }

    # ------------------------------------------------------------------ #
    # convenience
    # ------------------------------------------------------------------ #
    @property
    def url(self) -> str:
        """Loopback URL of the service (the port is the source of truth)."""
        return f"http://127.0.0.1:{self.port}"


_FIELDS = frozenset(
    {"id", "name", "type", "cwd", "command", "env", "port", "health_url", "auto_open_browser"}
)
