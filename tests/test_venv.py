"""Unit tests: project virtualenv detection & command resolution."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from portpulse.core.venv import find_venv, resolve_command, venv_for


def _make_venv(root: Path, name: str = ".venv") -> Path:
    venv = root / name
    bindir = venv / ("Scripts" if os.name == "nt" else "bin")
    bindir.mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")
    python = bindir / ("python.exe" if os.name == "nt" else "python")
    python.write_bytes(b"stub")
    return venv


def test_finds_venv_in_service_directory(tmp_path: Path) -> None:
    project = tmp_path / "backend"
    project.mkdir()
    venv = _make_venv(project)
    assert find_venv(project) == venv
    assert venv_for(project).python.name.startswith("python")


def test_finds_venv_in_parent_workspace(tmp_path: Path) -> None:
    _make_venv(tmp_path)                       # workspace level venv
    service = tmp_path / "backend"
    service.mkdir()
    assert find_venv(service) == tmp_path / ".venv"


def test_prefers_dot_venv_over_plain_venv(tmp_path: Path) -> None:
    _make_venv(tmp_path, "venv")
    dot = _make_venv(tmp_path, ".venv")
    assert find_venv(tmp_path) == dot


def test_no_venv_returns_none(tmp_path: Path) -> None:
    assert find_venv(tmp_path) is None
    assert venv_for(tmp_path) is None


def test_command_rewrites_bare_python(tmp_path: Path) -> None:
    venv = _make_venv(tmp_path)
    command, env, info = resolve_command("python manage.py runserver 8000", tmp_path)
    assert info is not None
    assert command.startswith(f'"{info.python}"') or command.startswith(str(info.python))
    assert "manage.py runserver 8000" in command
    assert env["VIRTUAL_ENV"] == str(venv)
    assert env["PATH"].split(os.pathsep)[0] == str(info.bindir)


def test_leaves_non_python_commands_alone(tmp_path: Path) -> None:
    _make_venv(tmp_path)
    command, env, info = resolve_command("uvicorn app.main:app --port 8000", tmp_path)
    assert command == "uvicorn app.main:app --port 8000"   # resolved via PATH
    assert info is not None and env["PATH"].startswith(str(info.bindir))


def test_python_is_not_matched_inside_other_words(tmp_path: Path) -> None:
    _make_venv(tmp_path)
    command, _env, _info = resolve_command("pythonw app.py", tmp_path)
    assert command == "pythonw app.py"


def test_without_venv_command_is_untouched(tmp_path: Path) -> None:
    command, env, info = resolve_command("python main.py", tmp_path)
    assert command == "python main.py"
    assert env == {} and info is None
