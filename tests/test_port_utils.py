"""Unit tests: TCP port inspection (psutil + netstat fallback)."""

from __future__ import annotations

import socket
import threading
from contextlib import contextmanager

from helpers import free_port, wait_until
from portpulse.core.port_utils import (
    find_listeners,
    is_port_listening,
    listening_pids,
    netstat_listeners,
    scan_listening_ports,
    wait_for_port,
    wait_for_port_release,
)


@contextmanager
def open_listener(port: int | None = None):
    """Context manager yielding (port, pid) of a real listening socket."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port or 0))
    sock.listen(8)
    bound = int(sock.getsockname()[1])
    try:
        yield bound
    finally:
        sock.close()


def test_find_listeners_on_live_socket() -> None:
    with open_listener() as port:
        assert wait_until(lambda: bool(find_listeners(port)), timeout=3)
        listeners = find_listeners(port)
        assert listeners[0].port == port
        assert listeners[0].pid is not None
        assert listeners[0].status == "LISTEN"
        assert is_port_listening(port) is True
        assert listening_pids(port)
        assert wait_for_port(port, timeout=1) is True
        assert port in [item.port for item in scan_listening_ports(port, port)]
    assert wait_for_port_release(port, timeout=3) is True
    assert find_listeners(port) == []
    assert is_port_listening(port) is False


def test_scan_range_excludes_other_ports() -> None:
    with open_listener() as port:
        assert wait_until(lambda: bool(find_listeners(port)), timeout=3)
        assert all(item.port != port for item in scan_listening_ports(port + 1, port + 10))


def test_wait_for_port_release_timeout() -> None:
    with open_listener() as port:
        assert wait_for_port_release(port, timeout=0.2) is False


def test_free_port_helper_returns_unbound_port() -> None:
    port = free_port()
    assert find_listeners(port) == []


def test_netstat_fallback_returns_listeners() -> None:
    # The netstat parser must at least agree with psutil on a known listener.
    with open_listener() as port:
        assert wait_until(lambda: bool(find_listeners(port)), timeout=3)
        ports = {item.port for item in netstat_listeners()}
        assert port in ports


def test_listener_describe_is_compact() -> None:
    with open_listener() as port:
        item = find_listeners(port)[0]
        text = item.describe()
        assert str(port) in text
        assert str(item.pid) in text


def test_background_thread_socket_is_found() -> None:
    """A socket opened by another thread must be visible to the scanner."""
    port = free_port()
    ready = threading.Event()
    stop = threading.Event()

    def serve() -> None:
        with open_listener(port):
            ready.set()
            stop.wait(10)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        assert ready.wait(5)
        assert wait_until(lambda: bool(find_listeners(port)), timeout=3)
    finally:
        stop.set()
        thread.join(5)
