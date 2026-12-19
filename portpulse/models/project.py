"""Workspace / project configuration model.

A project is a workspace root (``root_dir``) that groups one or more runnable
services, e.g. ``demo_lab`` containing ``backend`` + ``frontend``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from portpulse.errors import ValidationError
from portpulse.models.runtime import local_iso
from portpulse.models.service import ServiceConfig, _as_str, new_id

__all__ = ["ProjectConfig", "RUNTIME_FILENAME"]

RUNTIME_FILENAME = ".dev-runtime.json"


def _utc_now_iso() -> str:
    return local_iso()


@dataclass(slots=True)
class ProjectConfig:
    """A workspace grouping several :class:`ServiceConfig` entries."""

    name: str
    root_dir: str
    services: list[ServiceConfig] = field(default_factory=list)
    id: str = field(default_factory=new_id)
    created_at: str = field(default_factory=_utc_now_iso)
    updated_at: str = field(default_factory=_utc_now_iso)

    # ------------------------------------------------------------------ #
    # validation
    # ------------------------------------------------------------------ #
    def validate(self) -> ProjectConfig:
        self.name = _as_str(self.name, "name")
        self.root_dir = _as_str(self.root_dir, "root_dir")
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValidationError("id must be a non-empty string")
        self.id = self.id.strip()

        if not isinstance(self.services, list):
            raise ValidationError(f"services must be a list, got {type(self.services).__name__}")
        seen_ids: set[str] = set()
        seen_names: set[str] = set()
        for svc in self.services:
            if not isinstance(svc, ServiceConfig):
                raise ValidationError(f"services entries must be ServiceConfig, got {type(svc).__name__}")
            svc.validate()
            if svc.id in seen_ids:
                raise ValidationError(f"duplicate service id: {svc.id}")
            if svc.name in seen_names:
                raise ValidationError(f"duplicate service name: {svc.name}")
            seen_ids.add(svc.id)
            seen_names.add(svc.name)
        return self

    def touch(self) -> None:
        self.updated_at = _utc_now_iso()

    # ------------------------------------------------------------------ #
    # serialisation
    # ------------------------------------------------------------------ #
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ProjectConfig:
        if not isinstance(data, Mapping):
            raise ValidationError(f"project entry must be an object, got {type(data).__name__}")
        unknown = set(data) - _FIELDS
        if unknown:
            raise ValidationError(f"unknown project field(s): {', '.join(sorted(unknown))}")
        raw_services = data.get("services") or []
        if not isinstance(raw_services, Iterable) or isinstance(raw_services, (str, bytes)):
            raise ValidationError("services must be a list of objects")
        now = _utc_now_iso()
        cfg = cls(
            id=str(data.get("id") or new_id()),
            name=data.get("name", ""),
            root_dir=data.get("root_dir", ""),
            services=[ServiceConfig.from_dict(item) for item in raw_services],
            created_at=str(data.get("created_at") or now),
            updated_at=str(data.get("updated_at") or now),
        )
        return cfg.validate()

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "id": self.id,
            "name": self.name,
            "root_dir": self.root_dir,
            "services": [svc.to_dict() for svc in self.services],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    # ------------------------------------------------------------------ #
    # convenience
    # ------------------------------------------------------------------ #
    @property
    def root_path(self) -> Path:
        return Path(self.root_dir).expanduser()

    @property
    def runtime_file(self) -> Path:
        """Path of the project level ``.dev-runtime.json`` snapshot."""
        return self.root_path / RUNTIME_FILENAME

    def service(self, service_id: str) -> ServiceConfig:
        for svc in self.services:
            if svc.id == service_id:
                return svc
        raise ValidationError(f"unknown service id: {service_id!r} in project {self.name!r}")

    def service_ids(self) -> list[str]:
        return [svc.id for svc in self.services]


_FIELDS = frozenset({"id", "name", "root_dir", "services", "created_at", "updated_at"})
