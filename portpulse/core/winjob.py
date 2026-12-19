"""Windows Job Object integration (``ctypes``) for orphan-proof process control.

``npm run dev`` / ``uvicorn --reload`` spawn multi-level child processes that
regularly outlive their parent and keep the port bound. Assigning every launched
process to a Job Object with ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` makes the OS
kill the *entire* descendant tree when the engine releases the job - the last
line of defence after psutil tree termination and the port backstop.

On non-Windows platforms this module degrades to a no-op stub so the engine
stays portable and unit-testable.
"""

from __future__ import annotations

import os
from typing import Any

__all__ = ["IS_WINDOWS", "JobObject", "new_job_object"]

IS_WINDOWS = os.name == "nt"

if IS_WINDOWS:  # pragma: no cover - exercised on Windows only
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9

    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SYNCHRONIZE = 0x00100000
    WAIT_OBJECT_0 = 0x00000000
    WAIT_TIMEOUT = 0x00000102
    INFINITE = 0xFFFFFFFF

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    _k32.SetInformationJobObject.restype = wintypes.BOOL
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.AssignProcessToJobObject.restype = wintypes.BOOL
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.TerminateJobObject.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _k32.WaitForSingleObject.restype = wintypes.DWORD

    class JobObject:
        """A Windows Job Object that kills every assigned descendant on close."""

        def __init__(self, name: str | None = None, *, kill_on_close: bool = True) -> None:
            self._handle = _k32.CreateJobObjectW(None, name)
            if not self._handle:
                raise OSError(f"CreateJobObjectW failed: {ctypes.get_last_error()}")
            self._kill_on_close = kill_on_close
            self._assigned: set[int] = set()
            if kill_on_close:
                self._set_kill_on_close()

        # -------------------------------------------------------------- #
        def _set_kill_on_close(self) -> None:
            info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            ok = _k32.SetInformationJobObject(
                self._handle,
                JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not ok:
                raise OSError(f"SetInformationJobObject failed: {ctypes.get_last_error()}")

        def assign_pid(self, pid: int) -> bool:
            """Attach a running process (and its future children) to the job."""
            if pid <= 0:
                return False
            handle = _k32.OpenProcess(
                PROCESS_SET_QUOTA | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION,
                False,
                int(pid),
            )
            if not handle:
                return False
            try:
                ok = _k32.AssignProcessToJobObject(self._handle, handle)
                if ok:
                    self._assigned.add(int(pid))
                return bool(ok)
            finally:
                _k32.CloseHandle(handle)

        def terminate_all(self, exit_code: int = 1) -> None:
            """Force kill every process currently inside the job."""
            if self._handle:
                _k32.TerminateJobObject(self._handle, exit_code)

        def wait(self, timeout: float | None = None) -> bool:
            """Wait until every process in the job has exited."""
            if not self._handle:
                return True
            ms = INFINITE if timeout is None else max(0, int(timeout * 1000))
            return _k32.WaitForSingleObject(self._handle, ms) == WAIT_OBJECT_0

        def close(self) -> None:
            """Release the handle; with kill-on-close this reaps all descendants."""
            if self._handle:
                _k32.CloseHandle(self._handle)
                self._handle = None

        # context manager ------------------------------------------------ #
        def __enter__(self) -> JobObject:
            return self

        def __exit__(self, *exc: Any) -> None:
            self.close()

else:
    class JobObject:  # type: ignore[no-redef]  # noqa: D101 - portable stub
        """No-op stand-in used on non-Windows platforms."""

        def __init__(self, name: str | None = None, *, kill_on_close: bool = True) -> None:
            self.name = name
            self._assigned: set[int] = set()

        def assign_pid(self, pid: int) -> bool:
            self._assigned.add(int(pid))
            return True

        def terminate_all(self, exit_code: int = 1) -> None:
            return None

        def wait(self, timeout: float | None = None) -> bool:
            return True

        def close(self) -> None:
            return None

        def __enter__(self) -> "JobObject":
            return self

        def __exit__(self, *exc: Any) -> None:
            self.close()


def new_job_object(name: str | None = None, *, kill_on_close: bool = True) -> JobObject:
    """Factory so callers never need the platform check."""
    return JobObject(name, kill_on_close=kill_on_close)
