"""Auto start with Windows (no Qt dependency).

Uses the current user's ``Run`` registry key - the same mechanism the Windows
settings app uses, no admin rights required.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

__all__ = ["is_enabled", "current_command", "set_enabled"]

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "PortPulse"
_IS_WINDOWS = os.name == "nt"


def _launch_command() -> str:
    """Command that starts the GUI without a console window."""
    entry = Path(sys.argv[0]).resolve()
    if entry.suffix.lower() in {".py", ".pyw"}:
        interpreter = Path(sys.executable)
        pythonw = interpreter.with_name("pythonw.exe")
        runner = pythonw if pythonw.exists() else interpreter
        return f'"{runner}" "{entry}"'
    return f'"{entry}"'


def _read_value() -> str | None:
    if not _IS_WINDOWS:
        return None
    import winreg  # noqa: PLC0415 - only on Windows

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, _VALUE_NAME)
            return str(value)
    except OSError:
        return None


def is_enabled() -> bool:
    return _read_value() is not None


def current_command() -> str | None:
    return _read_value()


def set_enabled(enabled: bool) -> bool:
    """Enable/disable auto start. Returns the resulting state."""
    if not _IS_WINDOWS:
        return False
    import winreg  # noqa: PLC0415 - only on Windows

    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, _VALUE_NAME, 0, winreg.REG_SZ, _launch_command())
            else:
                try:
                    winreg.DeleteValue(key, _VALUE_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        return False
    return is_enabled()
