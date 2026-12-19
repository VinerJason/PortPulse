"""Unit tests: data models + validation."""

from __future__ import annotations

import pytest

from portpulse.errors import ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceStatus, uptime_bucket
from portpulse.models.service import SERVICE_TYPES, ServiceConfig


def test_service_round_trip() -> None:
    cfg = ServiceConfig.from_dict(
        {
            "id": "abc123",
            "name": "backend",
            "type": "fastapi",
            "cwd": "C:/proj/backend",
            "command": "uvicorn app.main:app --port 8001",
            "env": {"DEBUG": "1"},
            "port": 8001,
            "health_url": "http://127.0.0.1:8001/health",
            "auto_open_browser": True,
        }
    )
    assert cfg.validate() is cfg
    assert cfg.url == "http://127.0.0.1:8001"
    assert set(cfg.to_dict()) == {
        "id",
        "name",
        "type",
        "cwd",
        "command",
        "env",
        "port",
        "health_url",
        "auto_open_browser",
    }
    assert ServiceConfig.from_dict(cfg.to_dict()).to_dict() == cfg.to_dict()


def test_service_defaults_and_normalisation() -> None:
    cfg = ServiceConfig.from_dict(
        {"name": "web", "command": "npm run dev", "cwd": "C:/proj/web", "port": 3000}
    )
    assert cfg.type == "custom"  # unknown -> custom
    assert cfg.env == {}
    assert cfg.auto_open_browser is False
    assert cfg.health_url is None
    assert len(cfg.id) == 12

    strict = ServiceConfig.from_dict(
        {"name": "api", "type": "NEXTJS", "command": "x", "cwd": "y", "port": 1, "env": {"A": 2}}
    )
    assert strict.type == "nextjs"
    assert strict.env == {"A": "2"}
    assert all(kind in SERVICE_TYPES for kind in ("fastapi", "nextjs", "python", "node", "custom"))


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "command": "x", "cwd": "y", "port": 1},
        {"name": "a", "command": "  ", "cwd": "y", "port": 1},
        {"name": "a", "command": "x", "cwd": "", "port": 1},
        {"name": "a", "command": "x", "cwd": "y", "port": 0},
        {"name": "a", "command": "x", "cwd": "y", "port": 70000},
        {"name": "a", "command": "x", "cwd": "y", "port": "80"},
        {"name": "a", "command": "x", "cwd": "y", "port": 80, "health_url": "ftp://x"},
    ],
)
def test_service_validation_errors(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ServiceConfig.from_dict(payload)


def test_service_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="unknown service field"):
        ServiceConfig.from_dict({"name": "a", "command": "x", "cwd": "y", "port": 80, "oops": 1})


def test_project_round_trip_and_lookup() -> None:
    project = ProjectConfig.from_dict(
        {
            "id": "ws1",
            "name": "demo_lab",
            "root_dir": "C:/Users/<user>/Projects/demo_lab",
            "services": [
                {"name": "backend", "type": "fastapi", "cwd": "a", "command": "b", "port": 8001},
                {"name": "frontend", "type": "nextjs", "cwd": "c", "command": "d", "port": 3000},
            ],
        }
    )
    assert [s.name for s in project.services] == ["backend", "frontend"]
    assert project.service(project.services[0].id).name == "backend"
    assert project.runtime_file.name == ".dev-runtime.json"
    again = ProjectConfig.from_dict(project.to_dict())
    assert again.to_dict() == project.to_dict()
    with pytest.raises(ValidationError):
        project.service("nope")


def test_project_rejects_duplicate_services() -> None:
    with pytest.raises(ValidationError, match="duplicate service name"):
        ProjectConfig.from_dict(
            {
                "name": "ws",
                "root_dir": "C:/ws",
                "services": [
                    {"name": "api", "command": "a", "cwd": "x", "port": 1},
                    {"name": "api", "command": "b", "cwd": "y", "port": 2},
                ],
            }
        )


def test_uptime_buckets() -> None:
    assert uptime_bucket(None) is None
    now = 1_000_000.0
    assert uptime_bucket(now - 5, now) == "0-1m"
    assert uptime_bucket(now - 59, now) == "0-1m"
    assert uptime_bucket(now - 60, now) == "1-5m"
    assert uptime_bucket(now - 300, now) == "5-30m"
    assert uptime_bucket(now - 1800, now) == "30m-2h"
    assert uptime_bucket(now - 7200, now) == "2-8h"
    assert uptime_bucket(now - 90000, now) == "8h+"


def test_service_status_flags() -> None:
    assert ServiceStatus.RUNNING.is_active
    assert ServiceStatus.STARTING.is_active
    assert not ServiceStatus.STOPPED.is_active
    assert ServiceStatus.ERROR.value == "error"
