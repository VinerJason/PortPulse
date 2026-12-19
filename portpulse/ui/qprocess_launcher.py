"""``QProcess`` backend for :class:`portpulse.core.launcher.Launcher`.

Qt delivers ``QProcess`` signals only in the thread that owns the object *and*
runs an event loop, while the engine is called from worker threads. So the
launcher keeps a dedicated host thread:

* ``start()`` (any thread) posts a request to the host thread and waits on a
  semaphore for the created handle;
* the ``QProcess`` and its output signals live in the host thread, so
  ``readyRead*`` / ``finished`` are delivered normally;
* the engine callbacks therefore run in the host thread - safe, because
  :class:`~portpulse.core.process_engine.ProcessEngine` is lock protected.

Command construction mirrors :class:`SubprocessLauncher` (``cmd.exe /c`` on
Windows) so both backends behave identically.
"""

from __future__ import annotations

import atexit
import os
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import (
    QObject,
    QProcess,
    QProcessEnvironment,
    QThread,
    Qt,
    Signal,
    Slot,
)
from PySide6.QtWidgets import QApplication

from portpulse.core.launcher import (
    ChunkDecoder,
    ExitCallback,
    LaunchSpec,
    LaunchedProcess,
    Launcher,
    OutputCallback,
)
from portpulse.errors import LaunchError

__all__ = ["QProcessHandle", "QProcessLauncher"]


class QProcessHandle(LaunchedProcess):
    """Thread-safe :class:`LaunchedProcess` view over a ``QProcess``.

    ``poll()`` never touches the ``QProcess`` object itself (which lives in the
    host thread); the exit code is published through the ``finished`` signal.
    """

    def __init__(self, process: QProcess, host: QObject | None = None) -> None:
        self._process = process
        self._host = host
        self.pid = int(process.processId() or 0)
        self._lock = threading.Lock()
        self._exit_code: int | None = None
        self._finished = threading.Event()

    # ------------------------------------------------------------------ #
    def _publish_exit(self, code: int) -> None:
        with self._lock:
            self._exit_code = int(code)
        self._finished.set()

    def poll(self) -> int | None:
        with self._lock:
            return self._exit_code

    def wait(self, timeout: float | None = None) -> int:
        self._finished.wait(timeout=timeout)
        with self._lock:
            return int(self._exit_code if self._exit_code is not None else -1)

    def terminate(self) -> None:
        if self._host is not None:
            self._host.stopRequested.emit(self, True)

    def kill(self) -> None:
        if self._host is not None:
            self._host.stopRequested.emit(self, False)


class _StartBox:
    """Handshake payload between the calling thread and the host thread."""

    def __init__(self) -> None:
        self.handle: QProcessHandle | None = None
        self.error = ""
        self.semaphore = threading.Semaphore(0)


def _write_batch(command: str) -> Path:
    """Write the user command into a temporary ``.cmd`` file.

    ``cmd.exe`` applies its own quote stripping rules to ``/c "..."``, and Qt
    escapes embedded quotes when it builds argv - the two fight each other and
    any command with quoted paths breaks. Handing the command to ``cmd.exe`` as
    a batch file side steps both parsers: whatever the user can type in a
    console works verbatim (``npm run dev``, pipes, ``&&``, quoted paths).

    The file is written in the ANSI codepage cmd expects; commands containing
    characters outside it fall back to UTF-8 with ``chcp 65001``.
    """
    directory = Path(tempfile.gettempdir()) / "portpulse-cmd"
    directory.mkdir(parents=True, exist_ok=True)
    handle_fd, name = tempfile.mkstemp(prefix="svc-", suffix=".cmd", dir=str(directory))
    plain = f"@echo off\r\n{command}\r\n"
    try:
        payload = plain.encode("mbcs")  # type: ignore[attr-defined]
    except (UnicodeEncodeError, LookupError):
        payload = f"@echo off\r\nchcp 65001 >nul\r\n{command}\r\n".encode("utf-8")
    with os.fdopen(handle_fd, "wb") as fh:
        fh.write(payload)
        fh.flush()
    return Path(name)


def _delete_batch(path: str | None) -> None:
    if not path:
        return
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass


class _Host(QObject):
    """Lives in the process host thread; creates and owns ``QProcess`` objects."""

    startRequested = Signal(object, object, object, object)
    stopRequested = Signal(object, bool)  # handle, gentle

    def __init__(self) -> None:
        super().__init__()
        # queued: the receiver slot runs in the host thread even when the
        # request is emitted from a worker thread.
        self.startRequested.connect(self.start, Qt.ConnectionType.QueuedConnection)
        self.stopRequested.connect(self._stop, Qt.ConnectionType.QueuedConnection)

    @Slot(object, bool)
    def _stop(self, handle: "QProcessHandle", gentle: bool) -> None:
        try:
            process = handle.raw
            if process.state() != QProcess.ProcessState.NotRunning:
                process.terminate() if gentle else process.kill()
        except RuntimeError:  # underlying C++ object already gone
            pass

    @Slot(object, object, object, object)
    def start(
        self,
        spec: LaunchSpec,
        on_output: OutputCallback,
        on_exit: ExitCallback | None,
        box: _StartBox,
    ) -> None:
        try:
            process = QProcess()
            process.setWorkingDirectory(spec.cwd or os.getcwd())

            env = QProcessEnvironment.systemEnvironment()
            for key, value in (spec.env or {}).items():
                env.insert(str(key), str(value))
            process.setProcessEnvironment(env)

            batch_file: str | None = None
            if os.name == "nt":
                comspec = os.environ.get("COMSPEC") or os.path.join(
                    os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe"
                )
                batch_file = str(_write_batch(spec.command))
                process.setProgram(comspec)
                process.setArguments(["/d", "/c", batch_file])
            else:
                process.setProgram("/bin/sh")
                process.setArguments(["-c", spec.command])

            handle = QProcessHandle(process, self)
            bridge = _Bridge()
            bridge.output.connect(on_output)

            decoders = {"stdout": ChunkDecoder(), "stderr": ChunkDecoder()}

            def _drain(stream: str) -> None:
                raw = (
                    process.readAllStandardOutput()
                    if stream == "stdout"
                    else process.readAllStandardError()
                )
                text = decoders[stream].feed(bytes(raw))
                if text:
                    bridge.output.emit(stream, text)

            def _finished(exit_code: int, _status: QProcess.ExitStatus) -> None:
                for stream in ("stdout", "stderr"):
                    _drain(stream)
                    tail = decoders[stream].flush()
                    if tail:
                        bridge.output.emit(stream, tail)
                handle._publish_exit(int(exit_code))
                _delete_batch(batch_file)
                if on_exit is not None:
                    on_exit(int(exit_code))
                process.deleteLater()

            process.readyReadStandardOutput.connect(lambda: _drain("stdout"))
            process.readyReadStandardError.connect(lambda: _drain("stderr"))
            process.finished.connect(_finished)

            process.start(QProcess.OpenModeFlag.ReadOnly)
            if not process.waitForStarted(15_000):
                error = process.errorString()
                process.deleteLater()
                _delete_batch(batch_file)
                box.error = f"cannot start {spec.command!r} in {spec.cwd!r}: {error}"
            else:
                # processId() is only valid once the process has actually started -
                # a 0 pid would silently disable tree kills and the Job Object.
                pid = int(process.processId())
                if pid > 0:
                    handle.pid = pid
                box.handle = handle
        except Exception as exc:  # noqa: BLE001 - reported to the caller
            box.error = str(exc) or exc.__class__.__name__
        finally:
            box.semaphore.release()


class _Bridge(QObject):
    """Cross-thread signal fan-out for output chunks."""

    output = Signal(str, str)


class QProcessLauncher(Launcher):
    """Qt implementation of the launcher interface.

    Safe to call from any thread; output/exit callbacks are delivered in the
    internal host thread.
    """

    def __init__(self, parent: QObject | None = None) -> None:
        self._thread = QThread(parent)
        self._thread.setObjectName("portpulse-process-host")
        self._host = _Host()
        self._host.moveToThread(self._thread)
        self._thread.start()

        # Qt aborts the process if a QThread is destroyed while still running,
        # so the host thread must stop before the application goes away - even
        # on an abnormal exit (no app.exec() -> aboutToQuit never fires).
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)
        atexit.register(self.shutdown)

    # ------------------------------------------------------------------ #
    def start(
        self,
        spec: LaunchSpec,
        on_output: OutputCallback,
        on_exit: ExitCallback | None = None,
    ) -> LaunchedProcess:
        if not spec.command.strip():
            raise LaunchError("empty command")
        box = _StartBox()
        self._host.startRequested.emit(spec, on_output, on_exit, box)
        if not box.semaphore.acquire(timeout=30):
            raise LaunchError(f"timeout while starting {spec.command!r}")
        if box.handle is None:
            raise LaunchError(box.error or f"cannot start {spec.command!r}")
        return box.handle

    # ------------------------------------------------------------------ #
    def shutdown(self, *, timeout: int = 3000) -> None:
        """Stop the host thread (idempotent; also wired to aboutToQuit/atexit)."""
        try:
            atexit.unregister(self.shutdown)
        except Exception:  # noqa: BLE001 - unregister is best effort
            pass
        thread = getattr(self, "_thread", None)
        if thread is None:
            return
        self._thread = None
        thread.quit()
        thread.wait(timeout)
