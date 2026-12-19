"""GUI <-> engine bridge.

:class:`portpulse.core.process_engine.ProcessEngine` is intentionally blocking
(``start_service`` waits for the port, ``stop_service`` kills trees), so every
call is dispatched to a worker thread and reported back through Qt signals.
Engine events raised from background threads are marshalled onto the GUI thread
the same way.
"""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from portpulse.core.process_engine import EngineEvent, ProcessEngine, StopResult
from portpulse.errors import PortPulseError
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceRuntime

__all__ = ["Controller", "TaskSignals"]


class TaskSignals(QObject):
    """Signals of one background task."""

    done = Signal(str, str, str, object)     # op, project_id, service_id, result
    failed = Signal(str, str, str, str)      # op, project_id, service_id, message
    progress = Signal(str, str, str)         # op, project_id, service_id


class _Task(QRunnable):
    def __init__(
        self,
        signals: TaskSignals,
        op: str,
        project_id: str,
        service_id: str,
        fn: Callable[[], Any],
    ) -> None:
        super().__init__()
        self.signals = signals
        self.op = op
        self.project_id = project_id
        self.service_id = service_id
        self.fn = fn
        self.setAutoDelete(True)

    def run(self) -> None:  # pragma: no cover - executed in a worker thread
        self.signals.progress.emit(self.op, self.project_id, self.service_id)
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 - report every failure to the UI
            message = str(exc) or exc.__class__.__name__
            if not isinstance(exc, PortPulseError):
                traceback.print_exc()
            self.signals.failed.emit(self.op, self.project_id, self.service_id, message)
        else:
            self.signals.done.emit(self.op, self.project_id, self.service_id, result)


class Controller(QObject):
    """Owns the :class:`ProcessEngine` and exposes it to the widgets."""

    # engine -> UI (emitted from arbitrary threads, delivered on the GUI thread)
    event = Signal(object)                 # EngineEvent
    log_line = Signal(str, str, str, str)  # project_id, service_id, stream, text
    service_updated = Signal(str, str)     # project_id, service_id
    project_updated = Signal(str)          # project_id

    # task lifecycle
    task_done = Signal(str, str, str, object)
    task_failed = Signal(str, str, str, str)
    task_started = Signal(str, str, str)

    def __init__(self, engine: ProcessEngine, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(8)
        self._tasks: set[TaskSignals] = set()

        # hook the engine: events/logs from worker threads -> Qt signals
        self.engine.on_event = self._forward_event
        self.engine.on_log = self._forward_log

    # ------------------------------------------------------------------ #
    # engine hooks
    # ------------------------------------------------------------------ #
    def _forward_event(self, evt: EngineEvent) -> None:
        self.event.emit(evt)
        if evt.service_id:
            self.service_updated.emit(evt.project_id, evt.service_id)
        else:
            self.project_updated.emit(evt.project_id)

    def _forward_log(
        self,
        project_id: str,
        service_id: str,
        stream: str,
        text: str,
    ) -> None:
        self.log_line.emit(project_id, service_id, stream, text)

    # ------------------------------------------------------------------ #
    # task dispatch
    # ------------------------------------------------------------------ #
    def submit(
        self,
        op: str,
        fn: Callable[[], Any],
        *,
        project_id: str = "",
        service_id: str = "",
        on_done: Callable[[Any], None] | None = None,
        on_failed: Callable[[str], None] | None = None,
    ) -> None:
        """Run *fn* on a worker thread; optional callbacks run on the GUI thread."""
        signals = TaskSignals(self)
        self._tasks.add(signals)

        def _cleanup() -> None:
            self._tasks.discard(signals)

        def _done(op: str, pid: str, sid: str, result: Any) -> None:
            self.task_done.emit(op, pid, sid, result)
            if on_done is not None:
                on_done(result)
            _cleanup()

        def _failed(op: str, pid: str, sid: str, message: str) -> None:
            self.task_failed.emit(op, pid, sid, message)
            if on_failed is not None:
                on_failed(message)
            _cleanup()

        signals.done.connect(_done)
        signals.failed.connect(_failed)
        signals.progress.connect(self.task_started.emit)
        self.pool.start(_Task(signals, op, project_id, service_id, fn))

    # ------------------------------------------------------------------ #
    # convenience API (all non blocking)
    # ------------------------------------------------------------------ #
    def start_service(
        self,
        project_id: str,
        service_id: str,
        *,
        on_done: Callable[[ServiceRuntime], None] | None = None,
    ) -> None:
        self.submit(
            "start",
            lambda: self.engine.start_service(project_id, service_id),
            project_id=project_id,
            service_id=service_id,
            on_done=on_done,
        )

    def stop_service(
        self,
        project_id: str,
        service_id: str,
        *,
        on_done: Callable[[StopResult], None] | None = None,
    ) -> None:
        self.submit(
            "stop",
            lambda: self.engine.stop_service(project_id, service_id),
            project_id=project_id,
            service_id=service_id,
            on_done=on_done,
        )

    def restart_service(self, project_id: str, service_id: str) -> None:
        self.submit(
            "restart",
            lambda: self.engine.restart_service(project_id, service_id),
            project_id=project_id,
            service_id=service_id,
        )

    def force_kill(self, project_id: str, service_id: str) -> None:
        """Hard stop: tree kill + port backstop without waiting for state."""

        def _kill() -> StopResult:
            runtime = self.engine.runtime(project_id, service_id)
            killed = self.engine.kill_port(runtime.port)
            result = self.engine.stop_service(project_id, service_id)
            result.killed_pids = sorted(set(result.killed_pids) | set(killed))
            return result

        self.submit("kill", _kill, project_id=project_id, service_id=service_id)

    def start_all(self, project_id: str) -> None:
        self.submit(
            "start_all",
            lambda: self.engine.start_all(project_id),
            project_id=project_id,
        )

    def stop_all(self, project_id: str) -> None:
        self.submit(
            "stop_all",
            lambda: self.engine.stop_all(project_id),
            project_id=project_id,
        )

    def ghost_ports(self, start: int, end: int, on_done: Callable[[Any], None]) -> None:
        self.submit("scan", lambda: self.engine.ghost_ports(start, end), on_done=on_done)

    def kill_port(self, port: int, on_done: Callable[[Any], None] | None = None) -> None:
        self.submit("kill_port", lambda: self.engine.kill_port(port), on_done=on_done)

    # ------------------------------------------------------------------ #
    def refresh_projects(self) -> list[ProjectConfig]:
        return self.engine.load_projects(reload=True)

    def shutdown(self, *, stop_all: bool = False) -> None:
        self.engine.shutdown(stop_all=stop_all)
        # drain the worker pool: destroying QThreadPool with live tasks
        # (e.g. a font download) aborts the process on Windows.
        try:
            self.pool.clear()
            self.pool.waitForDone(8000)
        except RuntimeError:
            pass
