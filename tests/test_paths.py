"""Unit tests: storage layout + legacy migration."""

from __future__ import annotations

import json
from pathlib import Path

from portpulse.core.app_settings import AppSettings
from portpulse.core.paths import PortPulsePaths


def test_bootstrap_creates_the_documented_tree(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "pp"))
    paths = PortPulsePaths()
    paths.bootstrap()

    assert paths.config_dir.is_dir()
    assert paths.runtime_dir.is_dir()
    assert paths.fonts_dir.is_dir()
    assert paths.logs_dir.is_dir()
    assert paths.projects_file.parent == paths.config_dir
    assert paths.settings_file.parent == paths.config_dir
    assert paths.registry_file.parent == paths.runtime_dir


def test_home_env_override(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "custom"))
    assert PortPulsePaths().home == tmp_path / "custom"
    monkeypatch.delenv("PORTPULSE_HOME")
    assert PortPulsePaths().home == Path.home() / ".portpulse"


def test_legacy_flat_files_are_migrated(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "pp"
    home.mkdir(parents=True)
    (home / "projects.json").write_text(json.dumps({"version": 1, "projects": []}), encoding="utf-8")
    (home / "runtime.json").write_text('{"updated_at": "", "projects": []}', encoding="utf-8")
    (home / "settings.json").write_text('{"theme": "dark"}', encoding="utf-8")

    monkeypatch.setenv("PORTPULSE_HOME", str(home))
    paths = PortPulsePaths()
    paths.bootstrap()

    assert paths.projects_file.is_file()
    assert paths.registry_file.is_file()
    assert paths.settings_file.is_file()
    assert not (home / "projects.json").exists()
    assert not (home / "runtime.json").exists()
    assert not (home / "settings.json").exists()
    # content survives the move
    assert json.loads(paths.projects_file.read_text(encoding="utf-8"))["projects"] == []


def test_migration_is_idempotent_and_never_overwrites(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "pp"
    (home / "config").mkdir(parents=True)
    (home / "config" / "projects.json").write_text('{"version": 1, "projects": ["new"]}', encoding="utf-8")
    (home / "projects.json").write_text('{"version": 1, "projects": ["old"]}', encoding="utf-8")

    monkeypatch.setenv("PORTPULSE_HOME", str(home))
    paths = PortPulsePaths()
    moved = paths.migrate_legacy()

    assert moved == []  # target already exists -> no overwrite
    assert json.loads(paths.projects_file.read_text(encoding="utf-8"))["projects"] == ["new"]
    assert (home / "projects.json").is_file()  # source left untouched


def test_describe_lists_every_store(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "pp"))
    described = PortPulsePaths().describe()
    assert any("projects" in k for k in described)
    assert any("runtime" in k for k in described)
    assert all(str(tmp_path) in v for v in described.values())


def test_settings_round_trip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "pp"))
    paths = PortPulsePaths()
    paths.bootstrap()

    settings = AppSettings.load()
    assert settings.theme == "dark"
    assert settings.font_size == 15
    settings.theme = "light"
    settings.font_size = 17
    settings.save()

    reloaded = AppSettings.load()
    assert reloaded.theme == "light"
    assert reloaded.font_size == 17


def test_settings_normalise_clamps_values(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "pp"))
    settings = AppSettings(theme="neon", font_size=99, gitignore_mode="nope", log_lines=7,
                           port_scan_start=0, port_scan_end=0, check_interval=0)
    settings.normalise()
    assert settings.theme == "dark"
    assert settings.font_size == 15
    assert settings.gitignore_mode == "prompt"
    assert settings.log_lines == 2000
    assert settings.port_scan_start == 1
    assert settings.port_scan_end == 1
    assert settings.check_interval >= 5
