"""Unit tests: AI-agent runtime snapshots + .dev-runtime.json writer."""

from __future__ import annotations

import json
from pathlib import Path

from portpulse.core.gitignore import (
    GitignoreStatus,
    append_ignore_rule,
    check_gitignore,
    ensure_ignored,
    is_ignored,
)
from portpulse.core.snapshot import SnapshotWriter, build_project_snapshot
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import (
    SNAPSHOT_PROJECT_KEYS,
    SNAPSHOT_SERVICE_KEYS,
    ServiceRuntime,
    ServiceStatus,
)


def _project(root: Path) -> ProjectConfig:
    return ProjectConfig.from_dict(
        {
            "name": "demo_lab",
            "root_dir": str(root),
            "services": [
                {
                    "name": "backend",
                    "type": "fastapi",
                    "cwd": str(root / "backend"),
                    "command": "uvicorn app.main:app --port 8001",
                    "port": 8001,
                }
            ],
        }
    )


def _runtime(**overrides: object) -> ServiceRuntime:
    runtime = ServiceRuntime(
        name="backend",
        type="fastapi",
        port=8001,
        cwd="C:/ws/backend",
        entry="uvicorn app.main:app --port 8001",
    )
    for key, value in overrides.items():
        setattr(runtime, key, value)
    return runtime


def test_snapshot_matches_documented_schema(tmp_path: Path) -> None:
    project = _project(tmp_path / "ws")
    runtime = _runtime(status=ServiceStatus.RUNNING, pid=18420, started_at=1_700_000_000.0)
    payload = build_project_snapshot(project, [runtime], now=1_700_000_060.0)

    assert tuple(payload) == SNAPSHOT_PROJECT_KEYS
    assert tuple(payload["services"][0]) == SNAPSHOT_SERVICE_KEYS
    assert payload["workspace"] == "demo_lab"
    assert payload["root_dir"] == (tmp_path / "ws").as_posix()
    service = payload["services"][0]
    assert service == {
        "name": "backend",
        "type": "fastapi",
        "status": "running",
        "port": 8001,
        "url": "http://127.0.0.1:8001",
        "cwd": "C:/ws/backend",
        "entry": "uvicorn app.main:app --port 8001",
        "pid": 18420,
        "last_error": None,
        "uptime": "1-5m",
    }


def test_snapshot_writer_skips_heartbeat(tmp_path: Path) -> None:
    path = tmp_path / ".dev-runtime.json"
    writer = SnapshotWriter(path)
    project = _project(tmp_path / "ws")
    runtime = _runtime(status=ServiceStatus.RUNNING, pid=1)

    first = build_project_snapshot(project, [runtime], now=1_000.0)
    assert writer.write_if_changed(first) is True
    mtime = path.stat().st_mtime_ns

    heartbeat = build_project_snapshot(project, [runtime], now=1_020.0)  # 20s later
    assert heartbeat["updated_at"] != first["updated_at"]
    assert writer.write_if_changed(heartbeat) is False
    assert path.stat().st_mtime_ns == mtime


def test_snapshot_writer_triggers_on_each_documented_change(tmp_path: Path) -> None:
    path = tmp_path / ".dev-runtime.json"
    writer = SnapshotWriter(path)
    project = _project(tmp_path / "ws")
    runtime = _runtime(status=ServiceStatus.RUNNING, pid=1, started_at=1_000.0)

    assert writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_000.0))

    # 1. status change
    runtime.status = ServiceStatus.STOPPED
    assert writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_000.0))
    # 2. pid change
    runtime.status = ServiceStatus.RUNNING
    runtime.pid = 2
    assert writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_000.0))
    # 3. uptime bucket change (same bucket -> silent, new bucket -> write)
    assert not writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_010.0))
    assert writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_400.0))
    # 4. last_error change
    runtime.last_error = "ValueError: boom"
    assert writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_410.0))
    # no change -> no write
    assert not writer.write_if_changed(build_project_snapshot(project, [runtime], now=1_420.0))


def test_snapshot_writer_seeds_signature_from_disk(tmp_path: Path) -> None:
    path = tmp_path / ".dev-runtime.json"
    project = _project(tmp_path / "ws")
    runtime = _runtime(status=ServiceStatus.RUNNING, pid=7)
    payload = build_project_snapshot(project, [runtime], now=500.0)
    SnapshotWriter(path).write_if_changed(payload)

    cold = SnapshotWriter(path)  # new session, same content
    again = build_project_snapshot(project, [runtime], now=520.0)
    assert cold.write_if_changed(again) is False
    assert cold.write_if_changed(again) is False


def test_snapshot_paths_use_forward_slashes(tmp_path: Path) -> None:
    """JSON escapes backslashes; agent-facing paths stay slash-normalised."""
    project = _project(tmp_path / "ws")
    runtime = _runtime(cwd="C:/Users/<user>/Projects\\backend")
    payload = build_project_snapshot(project, [runtime], now=1_700_000_060.0)
    assert payload["services"][0]["cwd"] == "C:/Users/<user>/Projects/backend"
    assert "\\" not in (tmp_path / "ws").as_posix()
    assert payload["root_dir"] == (tmp_path / "ws").as_posix()


def test_snapshot_file_is_valid_utf8_json(tmp_path: Path) -> None:
    path = tmp_path / ".dev-runtime.json"
    project = _project(tmp_path / "ws")
    runtime = _runtime(name="backend", cwd="C:/项目/backend")
    writer = SnapshotWriter(path)
    writer.force_write(build_project_snapshot(project, [runtime], now=1.0))
    text = path.read_text(encoding="utf-8")
    assert "项目" in text
    assert json.loads(text)["services"][0]["cwd"] == "C:/项目/backend"


# --------------------------------------------------------------------------- #
# .gitignore guard
# --------------------------------------------------------------------------- #
def test_gitignore_no_file(tmp_path: Path) -> None:
    assert check_gitignore(tmp_path).status is GitignoreStatus.NO_GITIGNORE


def test_gitignore_missing_rule(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("node_modules/\n*.log\n", encoding="utf-8")
    check = check_gitignore(tmp_path)
    assert check.status is GitignoreStatus.NEEDS_CONFIRMATION
    assert check.needs_action
    assert ensure_ignored(tmp_path, mode="prompt").status is GitignoreStatus.NEEDS_CONFIRMATION
    assert ensure_ignored(tmp_path, mode="off").status is GitignoreStatus.DISABLED


def test_gitignore_existing_rules(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("# comment\n.dev-runtime.json\n", encoding="utf-8")
    assert check_gitignore(tmp_path).status is GitignoreStatus.ALREADY_IGNORED

    (tmp_path / ".gitignore").write_text("**/.dev-runtime.json\n", encoding="utf-8")
    assert is_ignored(tmp_path / ".gitignore") is True

    (tmp_path / ".gitignore").write_text("*.json\n", encoding="utf-8")
    assert is_ignored(tmp_path / ".gitignore") is True

    (tmp_path / ".gitignore").write_text("build/\n", encoding="utf-8")
    assert is_ignored(tmp_path / ".gitignore") is False


def test_gitignore_append(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("node_modules/", encoding="utf-8")  # no trailing NL
    assert append_ignore_rule(tmp_path) is True
    text = (tmp_path / ".gitignore").read_text(encoding="utf-8")
    assert text.endswith("# PortPulse\n.dev-runtime.json\n")
    assert check_gitignore(tmp_path).status is GitignoreStatus.ALREADY_IGNORED
    assert append_ignore_rule(tmp_path) is True  # idempotent
    assert text.count(".dev-runtime.json") == 1

    assert ensure_ignored(tmp_path, mode="append").status is GitignoreStatus.ALREADY_IGNORED


def test_gitignore_append_mode_creates_rule(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    assert ensure_ignored(tmp_path, mode="append").status is GitignoreStatus.APPENDED
    assert is_ignored(tmp_path / ".gitignore") is True


def test_gitignore_append_without_file_is_noop(tmp_path: Path) -> None:
    assert append_ignore_rule(tmp_path) is False
    assert not (tmp_path / ".gitignore").exists()
