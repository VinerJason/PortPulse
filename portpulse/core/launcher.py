"""Process launching abstraction.

The core engine must run headless (unit tests, future CLI) while the desktop UI
wants ``QProcess`` signals, so launching is expressed as a tiny interface:

* :class:`SubprocessLauncher` - ``subprocess.Popen`` + reader threads (default)
* ``portpulse.ui.qprocess_launcher.QProcessLauncher`` - Qt implementation (Phase 2)

Both emit decoded text chunks (not bytes) through ``on_output(stream, text)``;
chunk -> line assembly lives in :class:`portpulse.core.log_buffer.LogRingBuffer`.
"""

from __future__ import annotations

import os
import subprocess
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from portpulse.errors import LaunchError

__all__ = [
    "ChunkDecoder",
    "LaunchSpec",
    "LaunchedProcess",
    "Launcher",
    "SubprocessLauncher",
    "SubprocessProcessHandle",
]

OutputCallback = Callable[[str, str], None]  # (stream, decoded_text)
ExitCallback = Callable[[int], None]

#: encodings tried in order; Windows consoles usually emit GBK/cp936 while
#: Python/Node tooling emits UTF-8, and a single service can mix both.
_FALLBACK_ENCODINGS: tuple[str, ...] = ("utf-8", "gbk", "cp1252")


@dataclass(frozen=True, slots=True)
class LaunchSpec:
    """Everything needed to start one service process."""

    command: str
    cwd: str
    env: Mapping[str, str] | None = None
    shell: bool = True
    extra_creationflags: int = 0

    def build_env(self) -> dict[str, str]:
        merged = dict(os.environ)
        if self.env:
            merged.update({str(k): str(v) for k, v in self.env.items()})
        return merged


class ChunkDecoder:
    """Decodes mixed UTF-8 / GBK byte chunks without ever raising.

    Multibyte characters split across pipe reads are held back and completed by
    the next chunk.
    """

    __slots__ = ("_pending",)

    def __init__(self) -> None:
        self._pending = b""

    def feed(self, chunk: bytes) -> str:
        if not chunk:
            return ""
        data = self._pending + chunk
        self._pending = b""
        for encoding in _FALLBACK_ENCODINGS:
            result = self._try(data, encoding)
            if result is not None:
                text, pending = result
                self._pending = pending
                return text
        return data.decode("utf-8", errors="replace")

    def flush(self) -> str:
        if not self._pending:
            return ""
        data, self._pending = self._pending, b""
        return data.decode("utf-8", errors="replace")

    @staticmethod
    def _try(data: bytes, encoding: str) -> tuple[str, bytes] | None:
        try:
            return data.decode(encoding), b""
        except UnicodeDecodeError:
            pass
        # maybe a multibyte character is split at the chunk boundary
        for trim in (1, 2, 3, 4):
            if trim >= len(data):
                break
            head, tail = data[:-trim], data[-trim:]
            if any(byte < 0x80 for byte in tail):
                continue
            try:
                return head.decode(encoding), tail
            except UnicodeDecodeError:
                continue
        return None


class LaunchedProcess(ABC):
    """Minimal process handle used by the engine."""

    pid: int

    @abstractmethod
    def poll(self) -> int | None: ...

    @abstractmethod
    def wait(self, timeout: float | None = None) -> int: ...

    @abstractmethod
    def terminate(self) -> None: ...

    @abstractmethod
    def kill(self) -> None: ...


class Launcher(ABC):
    """Starts a process and streams its output."""

    @abstractmethod
    def start(
        self,
        spec: LaunchSpec,
        on_output: OutputCallback,
        on_exit: ExitCallback | None = None,
    ) -> LaunchedProcess: ...


class SubprocessProcessHandle(LaunchedProcess):
    """Handle wrapping :class:`subprocess.Popen`."""

    def __init__(self, popen: subprocess.Popen[bytes]) -> None:
        self._popen = popen
        self.pid = int(popen.pid)

    @property
    def raw(self) -> subprocess.Popen[bytes]:
        return self._popen

    def poll(self) -> int | None:
        return self._popen.poll()

    def wait(self, timeout: float | None = None) -> int:
        return int(self._popen.wait(timeout=timeout))

    def terminate(self) -> None:
        if self._popen.poll() is None:
            self._popen.terminate()

    def kill(self) -> None:
        if self._popen.poll() is None:
            self._popen.kill()


class SubprocessLauncher(Launcher):
    """``subprocess``-based launcher with background reader threads."""

    def __init__(self, *, creationflags: int | None = None) -> None:
        if creationflags is None:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        self._creationflags = creationflags

    # ------------------------------------------------------------------ #
    def start(
        self,
        spec: LaunchSpec,
        on_output: OutputCallback,
        on_exit: ExitCallback | None = None,
    ) -> LaunchedProcess:
        if not spec.command.strip():
            raise LaunchError("empty command")
        # NOTE: CPython wraps the whole line as `cmd.exe /c "<command>"`, which is
        # what keeps "<exe with spaces>" "<script>" intact - do not add quotes here.
        command = spec.command
        try:
            popen = subprocess.Popen(
                command if spec.shell else spec.command.split(),
                cwd=spec.cwd or None,
                env=spec.build_env(),
                shell=spec.shell,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
                creationflags=self._creationflags | spec.extra_creationflags,
            )
        except OSError as exc:
            raise LaunchError(f"cannot start {spec.command!r} in {spec.cwd!r}: {exc}") from exc

        handle = SubprocessProcessHandle(popen)
        for stream_name, pipe in (("stdout", popen.stdout), ("stderr", popen.stderr)):
            if pipe is None:
                continue
            threading.Thread(
                target=self._pump,
                args=(stream_name, pipe, on_output),
                name=f"portpulse-pump-{handle.pid}-{stream_name}",
                daemon=True,
            ).start()
        if on_exit is not None:
            threading.Thread(
                target=self._watch,
                args=(handle, on_exit),
                name=f"portpulse-exit-{handle.pid}",
                daemon=True,
            ).start()
        return handle

    # ------------------------------------------------------------------ #
    def _pump(self, stream_name: str, pipe: Any, on_output: OutputCallback) -> None:
        decoder = ChunkDecoder()
        read1 = getattr(pipe, "read1", None)
        try:
            while True:
                chunk = read1(4096) if read1 is not None else pipe.read(4096)
                if not chunk:
                    break
                text = decoder.feed(chunk)
                if text:
                    on_output(stream_name, text)
            tail = decoder.flush()
            if tail:
                on_output(stream_name, tail)
        except (OSError, ValueError):
            pass
        finally:
            try:
                pipe.close()
            except OSError:
                pass

    def _watch(self, handle: SubprocessProcessHandle, on_exit: ExitCallback) -> None:
        code = handle.wait()
        on_exit(int(code))


@dataclass(slots=True)
class _NullHandle(LaunchedProcess):
    """Used by tests and by the dry-run mode."""

    pid: int = 0
    _code: int | None = field(default=0)

    def poll(self) -> int | None:
        return self._code

    def wait(self, timeout: float | None = None) -> int:
        return int(self._code or 0)

    def terminate(self) -> None:
        self._code = -15

    def kill(self) -> None:
        self._code = -9
