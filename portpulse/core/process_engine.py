"""Process engine: start/stop services, double-kill cleanup, runtime snapshots.

Stop protocol (the reason PortPulse exists)
-------------------------------------------
1. **recursive tree termination** - ``psutil.Process(pid).children(recursive=True)``
   plus the root are ``terminate()``-d, and anything still alive after 1.5s is
   ``kill()``-ed;
2. **port backstop** - every process still ``LISTEN``-ing on the target port is
   force-killed (recursively) until the port is free, budget 2s;
3. **Windows Job Object** (ctypes) - closing the job reaps any descendant that
   the two steps above somehow missed (``npm run dev`` / ``uvicorn --reload``
   style orphan chains).

Snapshots
---------
On start success, manual stop and crash the engine writes both
``<root>/.dev-runtime.json`` and ``~/.portpulse/runtime.json`` immediately. A
background thread re-audits every 20s and only writes when status / pid /
uptime bucket / ``last_error`` actually changed.
"""

from __future__ import annotations

from portpulse.i18n import tr

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import psutil

from portpulse.core.gitignore import GitignoreCheck, GitignoreStatus, ensure_ignored
from portpulse.core.launcher import (
    LaunchedProcess,
    LaunchSpec,
    Launcher,
    SubprocessLauncher,
)
from portpulse.core.log_buffer import LogLine, LogRingBuffer, extract_last_error
from portpulse.core.port_utils import (
    Listener,
    find_listeners,
    scan_listening_ports,
    wait_for_port,
    wait_for_port_release,
)
from portpulse.core.snapshot import SnapshotWriter, build_project_snapshot
from portpulse.core.storage import ProjectStore, RuntimeRegistry
from portpulse.core.venv import VenvInfo, resolve_command
from portpulse.core.winjob import JobObject, new_job_object
from portpulse.errors import LaunchError, PortReleaseError, ValidationError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceRuntime, ServiceStatus
from portpulse.models.service import ServiceConfig

__all__ = ["EngineEvent", "ProcessEngine", "StopResult"]

#: hard limits from the specification
TREE_GRACE_SECONDS = 1.5
PORT_RELEASE_TIMEOUT = 2.0
AUDIT_INTERVAL = 20.0


@dataclass(frozen=True, slots=True)
class EngineEvent:
    """Notification pushed to the UI (may arrive on a background thread)."""

    kind: str  # started | stopping | stopped | error | crashed | snapshot | port_conflict | audit
    project_id: str = ""
    service_id: str = ""
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class StopResult:
    """Outcome of a stop operation."""

    runtime: ServiceRuntime
    killed_pids: list[int] = field(default_factory=list)
    port_released: bool = True

    @property
    def ok(self) -> bool:
        return self.port_released and self.runtime.status is ServiceStatus.STOPPED


@dataclass(slots=True)
class _ServiceState:
    project: ProjectConfig
    config: ServiceConfig
    runtime: ServiceRuntime
    logs: LogRingBuffer
    process: LaunchedProcess | None = None
    job: JobObject | None = None
    stopping: bool = False
    started_at: float | None = None
    venv: VenvInfo | None = None


class ProcessEngine:
    """Owns service processes, their logs and both runtime snapshot layers."""

    def __init__(
        self,
        store: ProjectStore | None = None,
        registry: RuntimeRegistry | None = None,
        *,
        launcher: Launcher | None = None,
        check_interval: float = AUDIT_INTERVAL,
        start_timeout: float = 30.0,
        gitignore_mode: str = "prompt",
        on_event: Callable[[EngineEvent], None] | None = None,
        on_log: Callable[[str, str, str, str], None] | None = None,
        log_maxlen: int = 2000,
    ) -> None:
        self.store = store or ProjectStore()
        self.registry = registry or RuntimeRegistry()
        self.launcher = launcher or SubprocessLauncher()
        self.check_interval = float(check_interval)
        self.start_timeout = float(start_timeout)
        self.gitignore_mode = gitignore_mode
        self.on_event = on_event
        self.on_log = on_log
        self.log_maxlen = log_maxlen

        self._lock = threading.RLock()
        self._states: dict[str, dict[str, _ServiceState]] = {}
        self._writers: dict[str, SnapshotWriter] = {}
        self._registered: set[str] = set()
        self._stop_event = threading.Event()
        self._watchdog: threading.Thread | None = None
        self._closing = False

    # ================================================================== #
    # project registration
    # ================================================================== #
    def load_projects(self, *, reload: bool = False) -> list[ProjectConfig]:
        projects = self.store.load(reload=reload)
        for project in projects:
            self.register_project(project)
        return projects

    def register_project(self, project: ProjectConfig) -> None:
        """Attach runtime state + snapshot writer for one workspace."""
        project.validate()
        with self._lock:
            bucket = self._states.setdefault(project.id, {})
            known = {svc.id for svc in project.services}
            for service_id in list(bucket):
                if service_id not in known:
                    bucket.pop(service_id, None)
            for svc in project.services:
                state = bucket.get(svc.id)
                if state is None:
                    bucket[svc.id] = _ServiceState(
                        project=project,
                        config=svc,
                        runtime=self._fresh_runtime(project, svc),
                        logs=LogRingBuffer(self.log_maxlen),
                    )
                else:
                    state.project = project
                    state.config = svc
                    state.runtime.name = svc.name
                    state.runtime.type = svc.type
                    state.runtime.port = svc.port
                    state.runtime.cwd = svc.cwd
                    state.runtime.entry = svc.command
            self._writers.setdefault(project.id, SnapshotWriter(project.runtime_file))
            self._registered.add(project.id)
        self._ensure_gitignore(project)
        self.write_snapshot(project.id)

    def unregister_project(self, project_id: str, *, remove_snapshot: bool = False) -> None:
        with self._lock:
            states = self._states.pop(project_id, {})
            self._writers.pop(project_id, None)
            self._registered.discard(project_id)
        project = self._state_project_from(states)
        for state in states.values():
            self._release_job(state, kill=False)
        if project is not None:
            self.registry.remove(project.root_path.as_posix())
            if remove_snapshot:
                try:
                    project.runtime_file.unlink(missing_ok=True)
                except OSError:
                    pass

    @staticmethod
    def _state_project_from(states: dict[str, _ServiceState]) -> ProjectConfig | None:
        for state in states.values():
            return state.project
        return None

    def project(self, project_id: str) -> ProjectConfig:
        return self.store.get(project_id)

    def snapshot_path(self, project_id: str) -> Path:
        return self.store.get(project_id).runtime_file

    # ================================================================== #
    # start
    # ================================================================== #
    def start_service(
        self,
        project_id: str,
        service_id: str,
        *,
        wait_timeout: float | None = None,
        wait_for_listening: bool = True,
    ) -> ServiceRuntime:
        """Start one service and wait until its port is LISTEN.

        ``wait_timeout`` is the *start* patience (how long we wait for the port
        to open) - it has nothing to do with the 20s background audit. Blocking
        by design: run it from a worker thread in the UI.
        """
        if wait_timeout is None:
            wait_timeout = self.start_timeout
        state = self._state(project_id, service_id)
        with self._lock:
            if state.runtime.status.is_active and state.process is not None:
                return state.runtime.copy_state()
            cfg = state.config
            cwd = Path(cfg.cwd).expanduser()
            if not cwd.is_dir():
                raise LaunchError(f"working directory does not exist: {cwd}")
            self._raise_if_port_busy(cfg)
            state.stopping = False
            state.runtime.status = ServiceStatus.STARTING
            state.runtime.pid = None
            state.runtime.root_pid = None
            state.runtime.started_at = None
            state.runtime.exit_code = None
            state.runtime.last_error = None
            state.logs.clear()
        self.write_snapshot(project_id)
        self._emit("starting", project_id, service_id, f"starting {cfg.name}")

        command, venv_env, venv = resolve_command(cfg.command, cwd)
        merged_env: dict[str, str] = {str(k): str(v) for k, v in (cfg.env or {}).items()}
        merged_env.update(venv_env)
        spec = LaunchSpec(command=command, cwd=str(cwd), env=merged_env or None)
        state.venv = venv
        with self._lock:
            state.logs.add_system(f"$ {command}")
            if venv is not None:
                state.logs.add_system(tr("# 使用项目虚拟环境: {root}", root=venv.root))
        try:
            handle = self.launcher.start(
                spec,
                on_output=lambda stream, text, s=state, p=project_id, sid=service_id: self._on_output(
                    s, p, sid, stream, text
                ),
                on_exit=lambda code, s=state, p=project_id, sid=service_id: self._on_exit(
                    s, p, sid, code
                ),
            )
        except LaunchError as exc:
            with self._lock:
                state.runtime.status = ServiceStatus.ERROR
                state.runtime.last_error = str(exc)
            self.write_snapshot(project_id)
            self._emit("error", project_id, service_id, str(exc))
            raise
        if not handle.pid or handle.pid <= 0:
            # a pid-less handle would silently disable tree kills and the job
            # object; refuse to run with a broken safety net.
            raise LaunchError(f"launcher returned no valid pid for {cfg.command!r}")

        job = new_job_object(f"portpulse-{project_id}-{service_id}", kill_on_close=True)
        if handle.pid and handle.pid > 0:
            job.assign_pid(handle.pid)
        with self._lock:
            state.process = handle
            state.job = job
            state.runtime.root_pid = handle.pid or None
            state.runtime.pid = handle.pid or None
            state.started_at = time.time()
            state.runtime.started_at = state.started_at

        listening = True
        if wait_for_listening:
            listening = wait_for_port(cfg.port, timeout=wait_timeout, require_pid=True)
        self._sync_runtime(state)
        if listening and state.runtime.status is ServiceStatus.RUNNING:
            self._emit("started", project_id, service_id, f"{cfg.name} listening on {cfg.port}")
        elif not listening:
            with self._lock:
                process = state.process
                still_alive = process is not None and process.poll() is None
                if still_alive and state.runtime.status.is_active:
                    # The process is alive - it may just be slow to boot
                    # (transpile, db handshake, ...). Stay in STARTING and leave
                    # a hint; the audit flips it to RUNNING the moment the port
                    # opens, or to ERROR when the process dies.
                    state.runtime.status = ServiceStatus.STARTING
                    hint = extract_last_error(state.logs.lines())
                    state.runtime.last_error = hint or tr(
                        "已等待 {seconds:.0f}s，端口 {port} 仍在等待监听（服务启动中）",
                        seconds=wait_timeout,
                        port=cfg.port,
                    )
                elif state.runtime.status.is_active:
                    state.runtime.status = ServiceStatus.ERROR
                    state.runtime.last_error = (
                        extract_last_error(state.logs.lines())
                        or tr("端口 {port} 未能监听，且进程已退出", port=cfg.port)
                    )
            self._emit(
                "starting" if state.runtime.status is ServiceStatus.STARTING else "error",
                project_id,
                service_id,
                tr("{name}: 端口 {port} 在 {seconds:.0f}s 内未监听",
                   name=cfg.name, port=cfg.port, seconds=wait_timeout),
            )
        self.write_snapshot(project_id)
        return state.runtime.copy_state()

    def start_all(
        self,
        project_id: str,
        *,
        wait_timeout: float = 20.0,
        stagger: float = 0.2,
    ) -> dict[str, ServiceRuntime]:
        """Start every service of a workspace, in declaration order."""
        project = self.store.get(project_id)
        results: dict[str, ServiceRuntime] = {}
        for index, svc in enumerate(project.services):
            if index and stagger > 0:
                time.sleep(stagger)
            try:
                results[svc.id] = self.start_service(
                    project.id, svc.id, wait_timeout=wait_timeout
                )
            except (LaunchError, ValidationError) as exc:
                self._emit("error", project.id, svc.id, str(exc))
                results[svc.id] = self._state(project.id, svc.id).runtime.copy_state()
        return results

    # ================================================================== #
    # stop (double kill + port backstop)
    # ================================================================== #
    def stop_service(
        self,
        project_id: str,
        service_id: str,
        *,
        graceful_timeout: float = TREE_GRACE_SECONDS,
        port_timeout: float = PORT_RELEASE_TIMEOUT,
        strict: bool = False,
    ) -> StopResult:
        """Stop one service and guarantee its port is released.

        ``strict=True`` raises :class:`PortReleaseError` when the port is still
        bound after the release budget.
        """
        state = self._state(project_id, service_id)
        with self._lock:
            cfg = state.config
            state.stopping = True
            state.runtime.status = ServiceStatus.STOPPING
            root_pid = state.runtime.root_pid
            listener_pid = state.runtime.pid
        self.write_snapshot(project_id)
        self._emit("stopping", project_id, service_id, f"stopping {cfg.name}")

        killed: list[int] = []
        killed.extend(self._terminate_tree(root_pid, graceful_timeout))
        if listener_pid and listener_pid != root_pid:
            killed.extend(self._terminate_tree(listener_pid, graceful_timeout))
        # second strike: whatever still holds the port (orphaned grandchildren)
        killed.extend(self._kill_port_holders(cfg.port, timeout=port_timeout))
        port_released = wait_for_port_release(cfg.port, timeout=0.3)

        with self._lock:
            state.stopping = False
            state.process = None
            state.runtime.pid = None
            state.runtime.root_pid = None
            state.runtime.started_at = None
            state.started_at = None
            if port_released:
                state.runtime.status = ServiceStatus.STOPPED
            else:
                state.runtime.status = ServiceStatus.ERROR
                state.runtime.last_error = (
                    f"port {cfg.port} is still bound after {port_timeout:.1f}s kill budget"
                )
            runtime = state.runtime.copy_state()
        self._release_job(state, kill=True)
        self.write_snapshot(project_id)
        self._emit(
            "stopped" if port_released else "error",
            project_id,
            service_id,
            f"{cfg.name} stopped ({len(set(killed))} process(es) killed)",
        )
        result = StopResult(runtime=runtime, killed_pids=sorted(set(killed)), port_released=port_released)
        if strict and not port_released:
            raise PortReleaseError(f"port {cfg.port} still occupied after killing PID(s) {result.killed_pids}")
        return result

    def stop_all(
        self,
        project_id: str,
        *,
        graceful_timeout: float = TREE_GRACE_SECONDS,
        port_timeout: float = PORT_RELEASE_TIMEOUT,
    ) -> dict[str, StopResult]:
        """Stop every service of a workspace (reverse declaration order)."""
        project = self.store.get(project_id)
        results: dict[str, StopResult] = {}
        for svc in reversed(project.services):
            results[svc.id] = self.stop_service(
                project.id, svc.id, graceful_timeout=graceful_timeout, port_timeout=port_timeout
            )
        return results

    def restart_service(
        self,
        project_id: str,
        service_id: str,
        *,
        wait_timeout: float = 20.0,
    ) -> ServiceRuntime:
        self.stop_service(project_id, service_id)
        return self.start_service(project_id, service_id, wait_timeout=wait_timeout)

    def kill_port(self, port: int, *, timeout: float = PORT_RELEASE_TIMEOUT) -> list[int]:
        """Force-kill whatever holds *port* (ghost port scanner action)."""
        killed = self._kill_port_holders(int(port), timeout=timeout)
        return sorted(set(killed))

    # ================================================================== #
    # process control internals
    # ================================================================== #
    def _terminate_tree(self, pid: int | None, grace: float) -> list[int]:
        """Step 1: recursive ``terminate`` then ``kill`` of the whole tree."""
        if not pid:
            return []
        try:
            root = psutil.Process(int(pid))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return []
        try:
            family = [root, *root.children(recursive=True)]
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            family = [root]
        killed: list[int] = []
        for proc in family:
            try:
                proc.terminate()
                killed.append(proc.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        _, alive = psutil.wait_procs(family, timeout=max(0.0, grace))
        for proc in alive:
            try:
                proc.kill()
                killed.append(proc.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        if alive:
            psutil.wait_procs(alive, timeout=0.5)
        return killed

    def _kill_port_holders(self, port: int, *, timeout: float = PORT_RELEASE_TIMEOUT) -> list[int]:
        """Step 2: kill every process still LISTEN-ing on *port* until it is free."""
        deadline = time.monotonic() + max(0.2, timeout)
        killed: list[int] = []
        while True:
            listeners = find_listeners(port)
            if not listeners:
                break
            for listener in listeners:
                if listener.pid:
                    killed.extend(self._terminate_tree(listener.pid, 0.3))
            if time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        return killed

    @staticmethod
    def _release_job(state: _ServiceState, *, kill: bool) -> None:
        job, state.job = state.job, None
        if job is None:
            return
        if kill:
            job.terminate_all()
        job.close()

    # ================================================================== #
    # output / crash handling
    # ================================================================== #
    def _on_output(
        self,
        state: _ServiceState,
        project_id: str,
        service_id: str,
        stream: str,
        text: str,
    ) -> None:
        state.logs.append(stream, text)
        if self.on_log is not None:
            try:
                self.on_log(project_id, service_id, stream, text)
            except Exception:  # pragma: no cover - UI callbacks must not break capture
                pass

    def _on_exit(self, state: _ServiceState, project_id: str, service_id: str, code: int) -> None:
        for stream in ("stdout", "stderr"):
            state.logs.flush_partial(stream)
        with self._lock:
            state.process = None
            state.runtime.exit_code = code
            state.runtime.pid = None
            state.runtime.root_pid = None
            state.runtime.started_at = None
            state.started_at = None
            if state.stopping:
                state.runtime.status = ServiceStatus.STOPPED
                kind = "stopped"
                message = f"{state.config.name} exited with code {code}"
            elif code == 0:
                state.runtime.status = ServiceStatus.STOPPED
                state.runtime.last_error = None
                kind = "stopped"
                message = f"{state.config.name} exited cleanly"
            else:
                state.runtime.status = ServiceStatus.ERROR
                state.runtime.last_error = (
                    extract_last_error(state.logs.lines()) or f"process exited with code {code}"
                )
                kind = "crashed"
                message = f"{state.config.name} crashed (exit code {code})"
        self._release_job(state, kill=False)
        self.write_snapshot(project_id)
        self._emit(kind, project_id, service_id, message)

    # ================================================================== #
    # runtime status / snapshots
    # ================================================================== #
    def _fresh_runtime(self, project: ProjectConfig, svc: ServiceConfig) -> ServiceRuntime:
        return ServiceRuntime(
            name=svc.name,
            type=svc.type,
            port=svc.port,
            cwd=svc.cwd,
            entry=svc.command,
            status=ServiceStatus.STOPPED,
        )

    def _sync_runtime(self, state: _ServiceState) -> None:
        """Recompute pid / status / last_error from the live system."""
        with self._lock:
            process = state.process
            if process is None:
                return
            alive = process.poll() is None
            listeners = find_listeners(state.config.port)
            listener_pid = next((item.pid for item in listeners if item.pid), None)
            if not alive:
                return
            if listener_pid:
                state.runtime.pid = listener_pid
            else:
                state.runtime.pid = state.runtime.root_pid
            if not state.stopping:
                state.runtime.status = (
                    ServiceStatus.RUNNING if listener_pid else ServiceStatus.STARTING
                )
            error = extract_last_error(state.logs.lines())
            if error and error != state.runtime.last_error:
                state.runtime.last_error = error

    def write_snapshot(self, project_id: str, *, force: bool = False) -> Path | None:
        """Write ``.dev-runtime.json`` + global registry (write-if-changed)."""
        with self._lock:
            if project_id not in self._states:
                return None
            project = self._state_project(project_id)
            states = self._states[project_id]
            runtimes = [
                states[svc.id].runtime for svc in project.services if svc.id in states
            ]
            writer = self._writers.setdefault(project_id, SnapshotWriter(project.runtime_file))
            payload = build_project_snapshot(project, runtimes)
        if force:
            writer.force_write(payload)
            written = True
        else:
            written = writer.write_if_changed(payload)
        if written or not self.registry.contains(project.root_path.as_posix()):
            self.registry.update(payload)
            self._emit("snapshot", project_id, "", f"snapshot written: {writer.path}")
        return writer.path if written else None

    def runtimes(self, project_id: str) -> list[ServiceRuntime]:
        with self._lock:
            states = self._states.get(project_id, {})
            return [states[key].runtime.copy_state() for key in sorted(states)]

    def runtime(self, project_id: str, service_id: str) -> ServiceRuntime:
        return self._state(project_id, service_id).runtime.copy_state()

    def logs(
        self,
        project_id: str,
        service_id: str,
        *,
        stream: str | None = None,
        contains: str | None = None,
    ) -> list[LogLine]:
        return self._state(project_id, service_id).logs.lines(stream=stream, contains=contains)

    def clear_logs(self, project_id: str, service_id: str) -> None:
        self._state(project_id, service_id).logs.clear()

    # ================================================================== #
    # ghost port scanner
    # ================================================================== #
    @staticmethod
    def ghost_ports(start: int = 3000, end: int = 9999) -> list[Listener]:
        return scan_listening_ports(start, end)

    # ================================================================== #
    # background audit (20s)
    # ================================================================== #
    def start_watchdog(self) -> None:
        if self._watchdog is not None and self._watchdog.is_alive():
            return
        self._stop_event.clear()
        self._watchdog = threading.Thread(
            target=self._watchdog_loop,
            name="portpulse-audit",
            daemon=True,
        )
        self._watchdog.start()

    def _watchdog_loop(self) -> None:
        while not self._stop_event.wait(self.check_interval):
            try:
                self.audit()
            except Exception:  # pragma: no cover - never kill the audit thread
                pass

    def audit(self) -> None:
        """One silent inspection round; writes only when something changed."""
        with self._lock:
            project_ids = list(self._states)
            states = [state for bucket in self._states.values() for state in bucket.values()]
        for state in states:
            self._sync_runtime(state)
        for project_id in project_ids:
            self.write_snapshot(project_id)

    # ================================================================== #
    # helpers
    # ================================================================== #
    def _ensure_gitignore(self, project: ProjectConfig) -> GitignoreCheck | None:
        root = project.root_path
        if not root.is_dir():
            return None
        check = ensure_ignored(root, mode=self.gitignore_mode)
        if check.status is GitignoreStatus.APPENDED:
            self._emit("audit", project.id, "", f"appended {project.runtime_file.name} to .gitignore")
        elif check.status is GitignoreStatus.NEEDS_CONFIRMATION:
            self._emit(
                "audit",
                project.id,
                "",
                f"{project.runtime_file.name} is not ignored in {root / '.gitignore'}",
            )
        return check

    def _raise_if_port_busy(self, cfg: ServiceConfig) -> None:
        listeners = find_listeners(cfg.port)
        if listeners:
            owner = ", ".join(
                f"PID {item.pid or '?'} ({item.name or 'unknown'})" for item in listeners[:3]
            )
            raise LaunchError(f"port {cfg.port} is already in use by {owner}")

    def _state(self, project_id: str, service_id: str) -> _ServiceState:
        with self._lock:
            bucket = self._states.get(project_id)
            if bucket is None:
                # auto-register on demand (keeps the API usable without load_projects)
                project = self.store.get(project_id)
                self.register_project(project)
                bucket = self._states[project.id]
                project_id = project.id
            state = bucket.get(service_id)
            if state is None:
                raise ValidationError(
                    f"unknown service id {service_id!r} in project {project_id!r}"
                )
            return state

    def _state_project(self, project_id: str) -> ProjectConfig:
        bucket = self._states.get(project_id) or {}
        for state in bucket.values():
            return state.project
        return self.store.get(project_id)

    def _emit(self, kind: str, project_id: str, service_id: str, message: str = "") -> None:
        if self.on_event is None:
            return
        try:
            self.on_event(
                EngineEvent(kind=kind, project_id=project_id, service_id=service_id, message=message)
            )
        except Exception:  # pragma: no cover - UI callbacks must not kill the engine
            pass

    # ================================================================== #
    # lifecycle
    # ================================================================== #
    def shutdown(self, *, stop_all: bool = False, timeout: float = 5.0) -> None:
        """Stop the watchdog and (optionally) every managed process."""
        self._closing = True
        self._stop_event.set()
        watchdog, self._watchdog = self._watchdog, None
        if watchdog is not None and watchdog.is_alive():
            watchdog.join(timeout=1.0)
        if stop_all:
            for project_id in list(self._states):
                for service_id in list(self._states.get(project_id, {})):
                    try:
                        self.stop_service(project_id, service_id, port_timeout=timeout)
                    except Exception:
                        pass
        with self._lock:
            states = [state for bucket in self._states.values() for state in bucket.values()]
        for state in states:
            self._release_job(state, kill=False)

    def __enter__(self) -> ProcessEngine:
        self.start_watchdog()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.shutdown()
