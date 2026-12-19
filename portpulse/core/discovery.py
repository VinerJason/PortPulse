"""Smart project discovery: point PortPulse at a folder, get services back.

Scans a workspace (and one or two levels of sub directories) for well known
project markers and proposes runnable services with sensible commands and
ports::

    package.json          -> npm/pnpm/yarn run dev|start      (nextjs/node)
    manage.py             -> python manage.py runserver        (python)
    app/main.py + uvicorn -> uvicorn app.main:app --port ...   (fastapi)
    Procfile              -> the ``web`` entry

The user confirms the proposals in the import wizard; nothing is written here.
"""

from __future__ import annotations

from portpulse.i18n import tr

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

__all__ = ["DiscoveredService", "discover_services"]

_SKIP_DIRS = {
    "node_modules", ".git", ".venv", "venv", "env", "__pycache__",
    "dist", "build", ".next", ".nuxt", ".output", ".turbo", ".cache",
    "out", "coverage", "target", ".idea", ".vscode", ".pytest_cache",
    "vendor", "site-packages", ".tox", ".mypy_cache", ".ruff_cache",
}

_PORT_RE = re.compile(r"(?:--port[= ]|-p\s+|PORT=|:\s*)(\d{2,5})", re.IGNORECASE)
_ENV_PORT_RE = re.compile(r"^\s*PORT\s*=\s*(\d{2,5})", re.MULTILINE)
_UVICORN_RE = re.compile(r"uvicorn\s+([\w.]+:\w+)")


@dataclass(slots=True)
class DiscoveredService:
    """One proposal produced by :func:`discover_services`."""

    name: str
    cwd: str
    command: str
    port: int
    type: str
    reason: str
    confidence: str = "medium"  # "high" | "medium"

    def as_config(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "cwd": self.cwd,
            "command": self.command,
            "port": self.port,
        }


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _read_text(path: Path, limit: int = 200_000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:limit]
    except OSError:
        return ""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _env_port(directory: Path) -> int | None:
    match = _ENV_PORT_RE.search(_read_text(directory / ".env", 4096))
    return int(match.group(1)) if match else None


def _port_from_command(*commands: str, fallback: int) -> int:
    for command in commands:
        match = _PORT_RE.search(command or "")
        if match:
            value = int(match.group(1))
            if 1 <= value <= 65535:
                return value
    return fallback


def _package_manager(directory: Path) -> str:
    if (directory / "pnpm-lock.yaml").is_file() or (directory / "pnpm-workspace.yaml").is_file():
        return "pnpm"
    if (directory / "yarn.lock").is_file():
        return "yarn"
    return "npm"


def _unique_name(base: str, taken: set[str], directory: Path) -> str:
    name = base or directory.name or "service"
    candidate, index = name, 1
    while candidate in taken:
        index += 1
        candidate = f"{name}-{index}"
    taken.add(candidate)
    return candidate


# --------------------------------------------------------------------------- #
# detectors
# --------------------------------------------------------------------------- #
def _detect_node(directory: Path, taken: set[str]) -> DiscoveredService | None:
    manifest = _read_json(directory / "package.json")
    if not manifest:
        return None
    scripts = manifest.get("scripts") or {}
    if not isinstance(scripts, dict):
        scripts = {}
    deps = {}
    for section in ("dependencies", "devDependencies"):
        block = manifest.get(section)
        if isinstance(block, dict):
            deps.update(block)

    run_script = next((s for s in ("dev", "start", "serve") if s in scripts), None)
    if run_script is None:
        return None

    manager = _package_manager(directory)
    if manager == "npm" and run_script == "start":
        command = "npm start"
    else:
        command = f"{manager} run {run_script}"
    script_text = str(scripts.get(run_script, ""))

    if "next" in deps:
        kind, default_port = "nextjs", 3000
    elif "nuxt" in deps:
        kind, default_port = "nextjs", 3000
    elif "vite" in deps:
        kind, default_port = "nextjs", 5173
    elif "react-scripts" in deps:
        kind, default_port = "nextjs", 3000
    elif "electron" in deps:
        kind, default_port = "node", 3000
    else:
        kind, default_port = "node", 3000

    port = _port_from_command(script_text, fallback=default_port)
    if port == default_port:
        env_port = _env_port(directory)
        if env_port:
            port = env_port

    label = manifest.get("name")
    reason = f"package.json · {run_script} script ({manager})"
    return DiscoveredService(
        name=_unique_name(str(label) if label else directory.name, taken, directory),
        cwd=str(directory),
        command=command,
        port=port,
        type=kind,
        reason=reason,
        confidence="high",
    )


def _detect_python(directory: Path, taken: set[str]) -> DiscoveredService | None:
    manage = directory / "manage.py"
    if manage.is_file():
        port = _env_port(directory) or 8000
        return DiscoveredService(
            name=_unique_name(directory.name, taken, directory),
            cwd=str(directory),
            command=f"python manage.py runserver {port}",
            port=port,
            type="python",
            reason="manage.py (Django)",
            confidence="high",
        )

    hints = " ".join(
        _read_text(directory / name, 20_000)
        for name in ("requirements.txt", "pyproject.toml", "Pipfile", "poetry.lock")
    ).lower()
    app_module = None
    for candidate in (directory / "app" / "main.py", directory / "main.py", directory / "app.py"):
        if candidate.is_file():
            body = _read_text(candidate, 20_000)
            if "fastapi" in (body + hints).lower() or "flask" in (body + hints).lower():
                app_module = candidate
                break
    if app_module is not None and "fastapi" in (_read_text(app_module, 20_000) + hints).lower():
        if app_module.parent.name == "app" and app_module.name == "main.py":
            target = "app.main:app"
        else:
            target = f"{app_module.stem}:app"
        port = _env_port(directory) or 8000
        return DiscoveredService(
            name=_unique_name(directory.name, taken, directory),
            cwd=str(directory),
            command=f"uvicorn {target} --port {port}",
            port=port,
            type="fastapi",
            reason=tr("FastAPI 入口 + uvicorn"),
            confidence="high",
        )

    entry = next(
        (p for p in ("main.py", "run.py", "server.py", "app.py") if (directory / p).is_file()),
        None,
    )
    if entry and (hints or (directory / "pyproject.toml").is_file()):
        port = _env_port(directory) or 8000
        return DiscoveredService(
            name=_unique_name(directory.name, taken, directory),
            cwd=str(directory),
            command=f"python {entry}",
            port=port,
            type="python",
            reason=tr("python 入口 {entry}", entry=entry),
            confidence="medium",
        )
    return None


def _apply_venv(service: DiscoveredService) -> DiscoveredService:
    """Run python commands from the project virtualenv when one exists."""
    from portpulse.core.venv import resolve_command

    command, _env, info = resolve_command(service.command, service.cwd)
    if info is not None:
        service.command = command
        service.reason += tr(" · 项目虚拟环境 {name}", name=info.display)
    return service


def _detect_procfile(directory: Path, taken: set[str]) -> DiscoveredService | None:
    text = _read_text(directory / "Procfile", 8192)
    for line in text.splitlines():
        name, _, command = line.partition(":")
        if name.strip().lower() in {"web", "server", "dev"} and command.strip():
            command = command.strip()
            return DiscoveredService(
                name=_unique_name(directory.name or name.strip(), taken, directory),
                cwd=str(directory),
                command=command,
                port=_port_from_command(command, fallback=8080),
                type="custom",
                reason=f"Procfile · {name.strip()}",
                confidence="high",
            )
    return None


_DETECTORS = (_detect_procfile, _detect_node, _detect_python)


# --------------------------------------------------------------------------- #
# public api
# --------------------------------------------------------------------------- #
def discover_services(
    root: str | Path,
    *,
    max_depth: int = 2,
    limit: int = 12,
) -> list[DiscoveredService]:
    """Scan *root* and return runnable service proposals (best first)."""
    root_path = Path(root).expanduser()
    if not root_path.is_dir():
        return []

    candidates: list[Path] = [root_path]
    if max_depth >= 1:
        for child in sorted(root_path.iterdir()):
            if child.is_dir() and child.name.lower() not in _SKIP_DIRS and not child.name.startswith("."):
                candidates.append(child)
    if max_depth >= 2:
        for child in list(candidates[1:]):
            try:
                grandchildren = sorted(child.iterdir())
            except OSError:
                continue
            for grandchild in grandchildren:
                if (
                    grandchild.is_dir()
                    and grandchild.name.lower() not in _SKIP_DIRS
                    and not grandchild.name.startswith(".")
                ):
                    candidates.append(grandchild)

    found: list[DiscoveredService] = []
    taken: set[str] = set()
    for directory in candidates:
        for detector in _DETECTORS:
            service = detector(directory, taken)
            if service is not None:
                found.append(_apply_venv(service))
                break
        if len(found) >= limit:
            break

    found.sort(key=lambda s: (s.confidence != "high", s.name))
    return found


def describe(services: Iterable[DiscoveredService]) -> str:
    return ", ".join(f"{s.name}:{s.port}" for s in services) or tr("（无）")
