"""Project virtualenv detection and command resolution.

Developer projects almost always run inside a venv; using the global Python
breaks them (wrong packages, wrong interpreter). PortPulse therefore:

1. looks for a virtualenv next to the service directory (``.venv`` / ``venv`` /
   ``env`` …), walking up to the workspace root;
2. prepends its ``Scripts``/``bin`` directory to ``PATH`` so bare ``uvicorn`` /
   ``python`` / ``pip`` resolve to the project environment;
3. rewrites a leading bare ``python`` in the command to the venv interpreter;
4. exports ``VIRTUAL_ENV``, which most tooling expects.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "VENV_DIR_NAMES",
    "VenvInfo",
    "find_venv",
    "resolve_command",
    "venv_for",
]

#: common virtualenv directory names, in preference order
VENV_DIR_NAMES: tuple[str, ...] = (".venv", "venv", "env", ".env", "virtualenv")

_MARKERS = ("pyvenv.cfg", os.path.join("Scripts", "python.exe"), os.path.join("bin", "python"))
_BARE_PYTHON = ("python3", "python", "py")


@dataclass(frozen=True, slots=True)
class VenvInfo:
    """A resolved project virtualenv."""

    root: Path
    python: Path
    bindir: Path

    @property
    def display(self) -> str:
        return self.root.name or str(self.root)


def _is_venv(path: Path) -> bool:
    if not path.is_dir():
        return False
    return (path / "pyvenv.cfg").is_file() or any(
        (path / marker).exists() for marker in _MARKERS[1:]
    )


def find_venv(cwd: str | os.PathLike[str], *, levels_up: int = 3) -> Path | None:
    """Find a virtualenv for *cwd* (its own folder, then parents)."""
    start = Path(cwd).expanduser()
    if start.is_file():
        start = start.parent
    candidates = [start]
    parent = start.parent
    for _ in range(max(0, levels_up)):
        candidates.append(parent)
        parent = parent.parent

    for directory in candidates:
        for name in VENV_DIR_NAMES:
            candidate = directory / name
            if _is_venv(candidate):
                return candidate
    return None


def venv_for(cwd: str | os.PathLike[str], *, levels_up: int = 3) -> VenvInfo | None:
    """Like :func:`find_venv` but resolves the interpreter and bindir."""
    root = find_venv(cwd, levels_up=levels_up)
    if root is None:
        return None
    if os.name == "nt":
        bindir = root / "Scripts"
        python = bindir / "python.exe"
    else:
        bindir = root / "bin"
        python = bindir / "python"
    if not python.exists():
        fallback = shutil.which("python", path=str(bindir))
        if fallback:
            python = Path(fallback)
        else:
            return None
    return VenvInfo(root=root, python=python, bindir=bindir)


def resolve_command(command: str, cwd: str | os.PathLike[str]) -> tuple[str, dict[str, str], VenvInfo | None]:
    """Return ``(command, env_overrides, venv)`` for a service command line.

    * ``PATH`` gets the venv ``Scripts``/``bin`` dir first, so ``uvicorn`` and
      friends run from the project environment;
    * a leading bare ``python``/``python3``/``py`` becomes the venv interpreter.
    """
    info = venv_for(cwd)
    if info is None:
        return command, {}, None

    env_overrides = {
        "PATH": f"{info.bindir}{os.pathsep}{os.environ.get('PATH', '')}",
        "VIRTUAL_ENV": str(info.root),
    }
    stripped = command.lstrip()
    for name in _BARE_PYTHON:
        if stripped == name or stripped.startswith(name + " ") or stripped.startswith(name + "."):
            quoted = f'"{info.python}"' if " " in str(info.python) else str(info.python)
            command = quoted + stripped[len(name) :]
            break
    return command, env_overrides, info
