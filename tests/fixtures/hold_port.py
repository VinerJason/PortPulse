"""Dev-service stand-in used by the PortPulse test-suite.

Mimics the awkward real world cases the engine has to survive:

* ``--mode self``    a single process that owns the TCP port (``uvicorn`` style)
* ``--mode child``   a parent that spawns the real port owner (``npm run dev``)
* ``--mode orphan``  a parent that spawns the port owner and dies immediately
* ``--crash``        prints a traceback and exits non-zero
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time


def hold(port: int) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(8)
    print(f"READY pid={os.getpid()} port={port}", flush=True)
    while True:
        time.sleep(0.25)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--mode", choices=("self", "child", "orphan"), default="self")
    parser.add_argument("--crash", action="store_true")
    parser.add_argument("--delay", type=float, default=0.0,
                        help="seconds to wait before binding the port (slow boot)")
    args = parser.parse_args()

    if args.crash:
        print("booting service ...", flush=True)
        raise RuntimeError("boom: simulated crash")

    if args.delay > 0:
        print(f"booting slowly, binding in {args.delay:.0f}s ...", flush=True)
        time.sleep(args.delay)

    if args.mode == "self":
        hold(args.port)
        return 0

    child_cmd = [sys.executable, os.path.abspath(__file__), "--port", str(args.port), "--mode", "self"]
    if args.mode == "child":
        child = subprocess.Popen(child_cmd)
        print(f"READY pid={os.getpid()} child={child.pid} port={args.port}", flush=True)
        while True:
            time.sleep(0.25)

    if args.mode == "orphan":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        subprocess.Popen(child_cmd, creationflags=flags)
        print(f"READY pid={os.getpid()} orphan-child port={args.port}", flush=True)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
