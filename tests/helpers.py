"""Small helpers shared by the PortPulse test-suite."""

from __future__ import annotations

import socket
import sys
import time
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def fixture_command(*args: object, script: str = "hold_port.py") -> str:
    """Build a shell command line running a ``tests/fixtures`` script.

    Quoting matters: the interpreter path may contain spaces and the command is
    executed through ``cmd.exe /c`` on Windows.
    """
    target = FIXTURES_DIR / script
    return f'"{sys.executable}" "{target}" ' + " ".join(str(a) for a in args)


def free_port() -> int:
    """Return a currently free TCP port on loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_until(
    predicate: Callable[[], bool],
    *,
    timeout: float = 10.0,
    interval: float = 0.05,
) -> bool:
    """Poll *predicate* until true or the timeout expires."""
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        if predicate():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def wait_until_with_events(
    app,
    predicate: Callable[[], bool],
    *,
    timeout: float = 10.0,
    interval: float = 0.02,
) -> bool:
    """Like :func:`wait_until` but pumps the Qt event loop between polls.

    Qt signals queued towards the GUI thread are only delivered when the test
    thread processes events - there is no ``app.exec()`` in unit tests.
    """
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        app.processEvents()
        if predicate():
            return True
        if time.monotonic() >= deadline:
            app.processEvents()
            return predicate()
        time.sleep(interval)
