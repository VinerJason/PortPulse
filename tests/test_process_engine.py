"""Integration tests: ProcessEngine start/stop, double-kill and snapshots.

These run real processes: every test guarantees its processes are reaped.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

import psutil
import pytest

from helpers import FIXTURES_DIR, fixture_command, free_port, wait_until
from portpulse.core.atomic_io import read_json
from portpulse.core.port_utils import find_listeners
from portpulse.errors import LaunchError, ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceStatus
from portpulse.models.service import ServiceConfig

pytestmark = pytest.mark.slow


def _snapshot(path: Path) -> dict:
    """Read a snapshot with the store's retrying reader (Windows share races)."""
    return read_json(path)


def _service_snapshot(path: Path, index: int = 0) -> dict:
    return _snapshot(path)["services"][index]


def _registry_service_snapshot(path: Path, index: int = 0) -> dict:
    return _snapshot(path)["projects"][0]["services"][index]


# --------------------------------------------------------------------------- #
# single service lifecycle
# --------------------------------------------------------------------------- #
def test_start_and_stop_single_service(engine_factory, project) -> None:
    engine = engine_factory(project)
    service = project.services[0]

    runtime = engine.start_service(project.id, service.id, wait_timeout=20)
    assert runtime.status is ServiceStatus.RUNNING
    assert runtime.pid is not None and psutil.pid_exists(runtime.pid)
    assert runtime.root_pid is not None
    assert find_listeners(service.port)

    snap_path = project.runtime_file
    assert snap_path.exists()
    payload = _snapshot(snap_path)
    assert payload["workspace"] == "demo_workspace"
    assert payload["root_dir"] == project.root_path.as_posix()
    service_payload = payload["services"][0]
    assert service_payload["status"] == "running"
    assert service_payload["port"] == service.port
    assert service_payload["url"] == f"http://127.0.0.1:{service.port}"
    assert service_payload["entry"] == service.command
    assert service_payload["pid"] == runtime.pid
    assert service_payload["last_error"] is None
    assert service_payload["uptime"] == "0-1m"

    registry = _snapshot(engine.registry.path)
    assert registry["projects"][0]["workspace"] == "demo_workspace"
    assert registry["projects"][0]["services"][0]["name"] == "backend"
    assert engine.registry.contains(project.root_path.as_posix())

    result = engine.stop_service(project.id, service.id, strict=True)
    assert result.ok
    assert result.port_released
    assert result.killed_pids
    assert result.runtime.status is ServiceStatus.STOPPED
    assert result.runtime.pid is None
    assert find_listeners(service.port) == []

    stopped = _service_snapshot(snap_path)
    assert stopped["status"] == "stopped"
    assert stopped["pid"] is None
    assert stopped["uptime"] is None
    assert _registry_service_snapshot(engine.registry.path)["status"] == "stopped"


def test_start_all_and_stop_all(engine_factory, workspace) -> None:
    backend_port = free_port()
    frontend_port = free_port()
    project = ProjectConfig(
        name="demo_workspace",
        root_dir=str(workspace),
        services=[
            ServiceConfig.from_dict(
                {
                    "name": "backend",
                    "type": "python",
                    "cwd": str(workspace / "backend"),
                    "command": fixture_command("--port", backend_port, "--mode", "self"),
                    "port": backend_port,
                }
            ),
            ServiceConfig.from_dict(
                {
                    "name": "frontend",
                    "type": "nextjs",
                    "cwd": str(workspace / "frontend"),
                    "command": fixture_command("--port", frontend_port, "--mode", "self"),
                    "port": frontend_port,
                }
            ),
        ],
    )
    engine = engine_factory(project)

    started = engine.start_all(project.id, wait_timeout=20)
    assert {r.status for r in started.values()} == {ServiceStatus.RUNNING}
    assert find_listeners(backend_port) and find_listeners(frontend_port)
    payload = _snapshot(project.runtime_file)
    assert [s["name"] for s in payload["services"]] == ["backend", "frontend"]

    stopped = engine.stop_all(project.id)
    assert all(item.ok for item in stopped.values())
    assert find_listeners(backend_port) == []
    assert find_listeners(frontend_port) == []
    payload = _snapshot(project.runtime_file)
    assert {s["status"] for s in payload["services"]} == {"stopped"}


def test_restart_service(engine_factory, project) -> None:
    engine = engine_factory(project)
    service = project.services[0]
    first = engine.start_service(project.id, service.id)
    first_pid = first.pid
    second = engine.restart_service(project.id, service.id)
    assert second.status is ServiceStatus.RUNNING
    assert second.pid != first_pid or not psutil.pid_exists(first_pid)
    engine.stop_service(project.id, service.id)


# --------------------------------------------------------------------------- #
# double kill: tree + port backstop
# --------------------------------------------------------------------------- #
def test_stop_kills_process_tree(engine_factory, project) -> None:
    """``npm run dev`` style: a wrapper spawns the real port owner."""
    service = project.services[0]
    service.command = fixture_command("--port", service.port, "--mode", "child")
    engine = engine_factory(project)

    runtime = engine.start_service(project.id, service.id, wait_timeout=20)
    assert runtime.status is ServiceStatus.RUNNING

    logs = "\n".join(line.text for line in engine.logs(project.id, service.id))
    match = re.search(r"child=(\d+)", logs)
    assert match, f"child pid not reported in logs: {logs}"
    child_pid = int(match.group(1))
    assert psutil.pid_exists(child_pid)

    result = engine.stop_service(project.id, service.id, strict=True)
    assert result.ok
    assert not psutil.pid_exists(child_pid), "child process survived the stop"
    assert find_listeners(service.port) == []


def test_port_backstop_kills_foreign_holder(engine_factory, project) -> None:
    """Orphan case: the port owner is not part of our tracked tree."""
    engine = engine_factory(project)
    port = free_port()
    script = FIXTURES_DIR / "hold_port.py"
    proc = subprocess.Popen([sys.executable, str(script), "--port", str(port), "--mode", "self"])
    try:
        assert wait_until(lambda: bool(find_listeners(port)), timeout=15), "fixture never bound"
        killed = engine.kill_port(port)
        assert killed, "no pid was killed for the occupied port"
        assert wait_until(lambda: find_listeners(port) == [], timeout=3), "port not released"
        assert wait_until(lambda: not psutil.pid_exists(proc.pid), timeout=3), "process survived"
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)


def test_orphan_service_leaves_no_residue(engine_factory, project) -> None:
    """A wrapper that dies right after spawning must leave no port holder."""
    service = project.services[0]
    service.command = fixture_command("--port", service.port, "--mode", "orphan")
    engine = engine_factory(project)

    engine.start_service(project.id, service.id, wait_timeout=4)
    assert wait_until(lambda: find_listeners(service.port) == [], timeout=8), (
        "orphaned child still holds the port"
    )
    runtime = engine.runtime(project.id, service.id)
    assert runtime.status in (ServiceStatus.STOPPED, ServiceStatus.ERROR)


# --------------------------------------------------------------------------- #
# crash handling
# --------------------------------------------------------------------------- #
def test_slow_start_stays_starting_and_recovers(engine_factory, project) -> None:
    """Regression: a slow boot used to be mis-reported as ERROR.

    The 20s 'did not enter LISTEN' message was the *start patience*, not the
    audit interval - and timing out must not mean 'crashed'.
    """
    service = project.services[0]
    service.command = fixture_command("--port", service.port, "--mode", "self", "--delay", "3")
    engine = engine_factory(project)
    engine.start_timeout = 1.5  # deliberately impatient

    runtime = engine.start_service(project.id, service.id)
    assert runtime.status is ServiceStatus.STARTING, "slow boot must stay 'starting'"
    assert runtime.last_error is not None and "仍在等待监听" in runtime.last_error

    # the audit flips it to running once the port actually opens
    def _audited_running() -> bool:
        engine.audit()  # the watchdog does this every 20s in the app
        return engine.runtime(project.id, service.id).status is ServiceStatus.RUNNING

    assert wait_until(_audited_running, timeout=15)
    result = engine.stop_service(project.id, service.id)
    assert result.ok


def test_crash_is_recorded_in_last_error(engine_factory, project) -> None:
    service = project.services[0]
    service.command = fixture_command("--port", service.port, "--crash")
    engine = engine_factory(project)

    runtime = engine.start_service(project.id, service.id, wait_timeout=3)
    assert runtime.status is ServiceStatus.ERROR
    assert runtime.last_error is not None
    assert "RuntimeError: boom: simulated crash" in runtime.last_error

    payload = _service_snapshot(project.runtime_file)
    assert payload["status"] == "error"
    assert "boom: simulated crash" in payload["last_error"]
    assert _registry_service_snapshot(engine.registry.path)["status"] == "error"


# --------------------------------------------------------------------------- #
# guards
# --------------------------------------------------------------------------- #
def test_start_rejects_busy_port(engine_factory, project) -> None:
    service = project.services[0]
    engine = engine_factory(project)
    script = FIXTURES_DIR / "hold_port.py"
    proc = subprocess.Popen([sys.executable, str(script), "--port", str(service.port), "--mode", "self"])
    try:
        assert wait_until(lambda: bool(find_listeners(service.port)), timeout=15)
        with pytest.raises(LaunchError, match="already in use"):
            engine.start_service(project.id, service.id, wait_timeout=2)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)


def test_start_rejects_missing_workdir(engine_factory, project) -> None:
    service = project.services[0]
    service.cwd = str(Path(service.cwd) / "does-not-exist")
    engine = engine_factory(project)
    with pytest.raises(LaunchError, match="working directory"):
        engine.start_service(project.id, service.id, wait_timeout=2)


def test_unknown_project_or_service_is_reported(engine_factory, project) -> None:
    engine = engine_factory(project)
    with pytest.raises(ValidationError):
        engine.runtime("nope", project.services[0].id)
    with pytest.raises(ValidationError):
        engine.runtime(project.id, "nope")


# --------------------------------------------------------------------------- #
# logs
# --------------------------------------------------------------------------- #
def test_logs_filter_and_clear(engine_factory, project) -> None:
    engine = engine_factory(project)
    service = project.services[0]
    engine.start_service(project.id, service.id, wait_timeout=20)

    lines = engine.logs(project.id, service.id)
    assert any("READY" in line.text for line in lines)
    assert any(line.stream == "system" for line in lines)
    assert engine.logs(project.id, service.id, contains="READY")
    assert engine.logs(project.id, service.id, contains="no-such-keyword") == []

    engine.clear_logs(project.id, service.id)
    assert engine.logs(project.id, service.id) == []
    engine.stop_service(project.id, service.id)


# --------------------------------------------------------------------------- #
# snapshots & audit
# --------------------------------------------------------------------------- #
def test_audit_is_silent_until_something_changes(engine_factory, project) -> None:
    engine = engine_factory(project, check_interval=3600)
    service = project.services[0]
    engine.start_service(project.id, service.id, wait_timeout=20)

    snap_path = project.runtime_file
    registry_path = engine.registry.path
    snap_mtime = snap_path.stat().st_mtime_ns
    reg_mtime = registry_path.stat().st_mtime_ns

    for _ in range(3):
        engine.audit()
    assert snap_path.stat().st_mtime_ns == snap_mtime, "audit rewrote an unchanged snapshot"
    assert registry_path.stat().st_mtime_ns == reg_mtime, "audit rewrote an unchanged registry"

    # a real change (port owner dies) must trigger a write
    engine.kill_port(service.port)
    assert wait_until(lambda: engine.runtime(project.id, service.id).status is not ServiceStatus.RUNNING, timeout=10)
    engine.audit()
    assert snap_path.stat().st_mtime_ns != snap_mtime
    engine.stop_service(project.id, service.id)


def test_watchdog_does_not_churn_disk(engine_factory, project) -> None:
    engine = engine_factory(project, check_interval=0.2)
    service = project.services[0]
    engine.start_service(project.id, service.id, wait_timeout=20)
    engine.start_watchdog()

    snap_path = project.runtime_file
    mtime = snap_path.stat().st_mtime_ns
    time.sleep(1.2)
    assert snap_path.stat().st_mtime_ns == mtime, "watchdog wrote without any change"
    engine.stop_service(project.id, service.id)


def test_ghost_port_scanner_sees_our_service(engine_factory, project) -> None:
    engine = engine_factory(project)
    service = project.services[0]
    engine.start_service(project.id, service.id, wait_timeout=20)
    try:
        found = [item for item in engine.ghost_ports(service.port, service.port) if item.port == service.port]
        assert found
        assert found[0].pid is not None
    finally:
        engine.stop_service(project.id, service.id)


def test_unregister_project_removes_registry_entry(engine_factory, project) -> None:
    engine = engine_factory(project)
    engine.start_service(project.id, project.services[0].id, wait_timeout=20)
    engine.stop_service(project.id, project.services[0].id)
    assert engine.registry.contains(project.root_path.as_posix())
    engine.unregister_project(project.id, remove_snapshot=True)
    assert not engine.registry.contains(project.root_path.as_posix())
    assert not project.runtime_file.exists()
