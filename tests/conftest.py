"""Shared pytest fixtures for the PortPulse test-suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from helpers import FIXTURES_DIR, fixture_command, free_port, wait_until  # noqa: E402,F401
from portpulse.core.process_engine import ProcessEngine  # noqa: E402
from portpulse.core.storage import ProjectStore, RuntimeRegistry  # noqa: E402
from portpulse.models.project import ProjectConfig  # noqa: E402
from portpulse.models.service import ServiceConfig  # noqa: E402


@pytest.fixture()
def portpulse_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "pp-home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PORTPULSE_HOME", str(home))
    return home


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / "demo_workspace"
    (root / "backend").mkdir(parents=True, exist_ok=True)
    (root / "frontend").mkdir(parents=True, exist_ok=True)
    return root


@pytest.fixture()
def project(workspace: Path) -> ProjectConfig:
    port = free_port()
    cfg = ProjectConfig(
        name="demo_workspace",
        root_dir=str(workspace),
        services=[
            ServiceConfig.from_dict(
                {
                    "name": "backend",
                    "type": "python",
                    "cwd": str(workspace / "backend"),
                    "command": fixture_command("--port", port, "--mode", "self"),
                    "port": port,
                }
            )
        ],
    )
    return cfg.validate()


def make_service(
    workspace: Path,
    *,
    name: str = "backend",
    port: int | None = None,
    mode: str = "self",
    crash: bool = False,
) -> ServiceConfig:
    """Build a service config bound to the ``hold_port.py`` fixture."""
    port = port or free_port()
    args: list[object] = ["--port", port, "--mode", mode]
    if crash:
        args.append("--crash")
    return ServiceConfig.from_dict(
        {
            "name": name,
            "type": "python",
            "cwd": str(workspace / name),
            "command": fixture_command(*args),
            "port": port,
        }
    )


@pytest.fixture()
def engine_factory(portpulse_home: Path, workspace: Path):
    created: list[ProcessEngine] = []

    def factory(project: ProjectConfig, **kwargs: object) -> ProcessEngine:
        store = ProjectStore(portpulse_home / "projects.json")
        store.save([project])
        registry = RuntimeRegistry(portpulse_home / "runtime.json")
        engine = ProcessEngine(store, registry, **kwargs)  # type: ignore[arg-type]
        created.append(engine)
        return engine

    yield factory
    for engine in created:
        try:
            engine.shutdown(stop_all=True)
        except Exception:  # pragma: no cover - cleanup must never fail the suite
            pass
