"""TCP port inspection helpers.

Primary source is :mod:`psutil` (``net_connections``), with a ``netstat -ano``
subprocess fallback for environments where psutil is denied access. The engine
also uses these helpers for the "kill by port" backstop.
"""

from __future__ import annotations

import socket
import subprocess
import time
from dataclasses import dataclass
from typing import Iterable, Sequence

import psutil

__all__ = [
    "Listener",
    "find_listeners",
    "is_port_listening",
    "listening_pids",
    "netstat_listeners",
    "scan_listening_ports",
    "wait_for_port",
]


@dataclass(frozen=True, slots=True)
class Listener:
    """A process currently bound to a TCP port."""

    port: int
    pid: int | None
    host: str = ""
    status: str = "LISTEN"
    name: str | None = None
    cmdline: str | None = None

    def describe(self) -> str:
        proc = self.name or "?"
        cmd = (self.cmdline or "").strip()
        return f"{self.port}\t{self.pid or '?'}\t{proc}\t{cmd}"


def _process_info(pid: int) -> tuple[str | None, str | None]:
    try:
        proc = psutil.Process(pid)
        name = proc.name()
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return None, None
    try:
        cmdline = " ".join(proc.cmdline())
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        cmdline = None
    return name, cmdline


def netstat_listeners() -> list[Listener]:
    """Fallback: parse ``netstat -ano -p TCP`` (Windows native)."""
    listeners: list[Listener] = []
    for proto in ("TCP", "TCP6"):
        try:
            completed = subprocess.run(
                ["netstat", "-ano", "-p", proto],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return listeners
        for line in completed.stdout.splitlines():
            parts = line.split()
            if len(parts) < 5 or parts[0].upper() not in {"TCP", "TCP6"}:
                continue
            if parts[3].upper() != "LISTENING":
                continue
            local = parts[1]
            host, _, port_text = local.rpartition(":")
            if not port_text.isdigit():
                continue
            pid_text = parts[4]
            pid = int(pid_text) if pid_text.isdigit() else None
            name, cmdline = _process_info(pid) if pid else (None, None)
            listeners.append(
                Listener(
                    port=int(port_text),
                    pid=pid,
                    host=host,
                    status="LISTEN",
                    name=name,
                    cmdline=cmdline,
                )
            )
    return listeners


def _psutil_listeners() -> list[Listener]:
    listeners: list[Listener] = []
    try:
        connections = psutil.net_connections(kind="inet")
    except (psutil.AccessDenied, psutil.ZombieProcess):
        return netstat_listeners()
    for conn in connections:
        if conn.status != psutil.CONN_LISTEN or not conn.laddr:
            continue
        pid = conn.pid
        name, cmdline = _process_info(pid) if pid else (None, None)
        listeners.append(
            Listener(
                port=int(conn.laddr.port),
                pid=pid,
                host=str(conn.laddr.ip or ""),
                status="LISTEN",
                name=name,
                cmdline=cmdline,
            )
        )
    return listeners


def find_listeners(port: int) -> list[Listener]:
    """Return every process listening on *port* (IPv4 + IPv6)."""
    port = int(port)
    return [item for item in _psutil_listeners() if item.port == port]


def listening_pids(port: int) -> list[int]:
    """Distinct PIDs listening on *port*."""
    seen: list[int] = []
    for item in find_listeners(port):
        if item.pid is not None and item.pid not in seen:
            seen.append(item.pid)
    return seen


def scan_listening_ports(start: int = 3000, end: int = 9999) -> list[Listener]:
    """All LISTEN sockets inside ``[start, end]`` (ghost port scanner)."""
    if end < start:
        raise ValueError("end must be >= start")
    result = [item for item in _psutil_listeners() if start <= item.port <= end]
    result.sort(key=lambda item: (item.port, item.pid or 0))
    return result


def is_port_listening(port: int, *, timeout: float = 0.35, hosts: Sequence[str] | None = None) -> bool:
    """Active probe: try to open a TCP connection to the port."""
    hosts = hosts or ("127.0.0.1",)
    for host in hosts:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            try:
                sock.connect((host, int(port)))
            except (ConnectionRefusedError, TimeoutError, socket.timeout, OSError):
                continue
            return True
    return False


def wait_for_port(
    port: int,
    *,
    timeout: float = 15.0,
    interval: float = 0.1,
    require_pid: bool = False,
) -> bool:
    """Poll until *port* enters LISTEN (or the timeout expires)."""
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        listeners = find_listeners(port)
        if listeners:
            if not require_pid:
                return True
            if any(item.pid for item in listeners):
                return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def wait_for_port_release(
    port: int,
    *,
    timeout: float = 2.0,
    interval: float = 0.1,
) -> bool:
    """Poll until nothing is listening on *port* anymore."""
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        if not find_listeners(port):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def pick_free_port(preferred: int | None = None, *, hosts: Iterable[str] = ("127.0.0.1",)) -> int:
    """Return *preferred* when free, otherwise an ephemeral free port (test helper)."""
    if preferred is not None and not find_listeners(preferred):
        return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((next(iter(hosts)), 0))
        return int(sock.getsockname()[1])
