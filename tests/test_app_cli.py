"""CLI entry point tests (no Qt needed)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_version_flag_prints_and_exits_zero() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "portpulse.app", "--version"],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert "PortPulse" in completed.stdout
    assert "0.1.0" in completed.stdout


def test_main_accepts_explicit_argv() -> None:
    from portpulse.app import main

    assert main(["--version"]) == 0
    assert main(["-V"]) == 0
