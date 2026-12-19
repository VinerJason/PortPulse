"""Unit tests: project store + global runtime registry (pure JSON)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from portpulse.core.storage import ProjectStore, RuntimeRegistry
from portpulse.errors import CorruptJsonError, ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceRuntime, ServiceStatus


def _project(name: str = "demo_lab", port: int = 8001) -> ProjectConfig:
    return ProjectConfig.from_dict(
        {
            "name": name,
            "root_dir": f"C:/ws/{name}",
            "services": [
                {
                    "name": "backend",
                    "type": "fastapi",
                    "cwd": f"C:/ws/{name}/backend",
                    "command": "uvicorn app.main:app --port 8001",
                    "port": port,
                }
            ],
        }
    )


def test_store_creates_empty_then_persists(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.json")
    assert store.load() == []
    project = _project()
    store.add(project)
    assert store.load()[0].name == "demo_lab"

    raw = json.loads((tmp_path / "projects.json").read_text(encoding="utf-8"))
    assert raw["version"] == 1
    assert raw["projects"][0]["services"][0]["type"] == "fastapi"

    reloaded = ProjectStore(tmp_path / "projects.json")
    assert reloaded.load()[0].to_dict() == project.to_dict()


def test_store_update_and_remove(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.json")
    project = _project()
    store.add(project)
    project.name = "renamed"
    store.update(project)
    assert store.get(project.id).name == "renamed"
    assert store.remove(project.id) is True
    assert store.load() == []
    assert store.remove("missing") is False


def test_store_rejects_duplicates_and_unknown(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects.json")
    project = _project()
    store.add(project)
    with pytest.raises(ValidationError, match="duplicate project id"):
        store.add(project)
    with pytest.raises(ValidationError, match="unknown project"):
        store.get("nope")


def test_store_import_export(tmp_path: Path) -> None:
    source = ProjectStore(tmp_path / "src.json")
    source.add(_project("alpha", 8001))
    export_path = source.export_to(tmp_path / "export.json")
    assert export_path.exists()

    target = ProjectStore(tmp_path / "dst.json")
    target.add(_project("beta", 8002))
    merged = target.import_from(export_path, mode="merge")
    assert sorted(p.name for p in merged) == ["alpha", "beta"]

    replaced = target.import_from(export_path, mode="replace")
    assert [p.name for p in replaced] == ["alpha"]

    with pytest.raises(ValueError):
        target.import_from(export_path, mode="nope")


def test_store_corrupt_file_is_backed_up(tmp_path: Path) -> None:
    path = tmp_path / "projects.json"
    path.write_text("{ broken", encoding="utf-8")
    store = ProjectStore(path)
    with pytest.raises(CorruptJsonError):
        store.load()

    path.write_text('{"version": 1, "projects": [{"name": "x"}]}', encoding="utf-8")
    with pytest.raises(ValidationError):
        store.load()
    assert list(tmp_path.glob("projects.json.corrupt-*"))


def test_store_rejects_future_schema(tmp_path: Path) -> None:
    path = tmp_path / "projects.json"
    path.write_text('{"version": 99, "projects": []}', encoding="utf-8")
    with pytest.raises(CorruptJsonError, match="unsupported version"):
        ProjectStore(path).load()


def _snapshot(workspace: str = "demo_lab", status: str = "running") -> dict:
    runtime = ServiceRuntime(
        name="backend",
        type="fastapi",
        port=8001,
        cwd=f"C:/ws/{workspace}/backend",
        entry="uvicorn app.main:app --port 8001",
        status=ServiceStatus(status),
        pid=18420 if status == "running" else None,
    )
    payload = {
        "updated_at": "2026-12-19T12:00:00+08:00",
        "workspace": workspace,
        "root_dir": f"C:/ws/{workspace}",
        "services": [runtime.snapshot(now=1_700_000_000.0)],
    }
    return payload


def test_registry_aggregates_projects(tmp_path: Path) -> None:
    registry = RuntimeRegistry(tmp_path / "runtime.json")
    assert registry.load()["projects"] == []
    assert registry.update(_snapshot("alpha")) is True
    assert registry.update(_snapshot("beta")) is True

    data = json.loads((tmp_path / "runtime.json").read_text(encoding="utf-8"))
    assert len(data["projects"]) == 2
    assert {item["workspace"] for item in data["projects"]} == {"alpha", "beta"}

    fresh = RuntimeRegistry(tmp_path / "runtime.json")
    assert fresh.contains("C:/ws/alpha") is True
    assert fresh.contains("C:/ws/other") is False
    assert sorted(p["workspace"] for p in fresh.project_snapshots()) == ["alpha", "beta"]


def test_registry_write_if_changed(tmp_path: Path) -> None:
    registry = RuntimeRegistry(tmp_path / "runtime.json")
    snap = _snapshot()
    assert registry.update(snap) is True
    mtime = (tmp_path / "runtime.json").stat().st_mtime_ns

    # identical content (including the heartbeat timestamp) -> no I/O
    assert registry.update(snap) is False
    assert (tmp_path / "runtime.json").stat().st_mtime_ns == mtime

    # a real change (pid) is written
    snap3 = json.loads(json.dumps(snap))
    snap3["services"][0]["pid"] = 999
    assert registry.update(snap3) is True


def test_registry_remove_and_prune(tmp_path: Path) -> None:
    registry = RuntimeRegistry(tmp_path / "runtime.json")
    registry.update(_snapshot("alpha"))
    registry.update(_snapshot("beta"))
    assert registry.remove("C:/ws/alpha") is True
    assert registry.remove("C:/ws/alpha") is False

    stale = registry.prune_missing({"C:/ws/beta"})
    assert stale == []
    registry.update(_snapshot("gamma"))
    assert registry.prune_missing({"C:/ws/beta"}) == ["C:/ws/gamma"]
    assert [p["workspace"] for p in registry.load()["projects"]] == ["beta"]
