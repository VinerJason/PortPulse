"""Unit tests: project/service auto discovery."""

from __future__ import annotations

import json
from pathlib import Path

from portpulse.core.discovery import DiscoveredService, discover_services


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_detects_nextjs_monorepo(root: Path | None = None) -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root_path = Path(tmp)
        _write(
            root_path / "frontend" / "package.json",
            json.dumps(
                {
                    "name": "web",
                    "scripts": {"dev": "next dev -p 3100"},
                    "dependencies": {"next": "14.0.0"},
                }
            ),
        )
        _write(
            root_path / "backend" / "app" / "main.py",
            "from fastapi import FastAPI\napp = FastAPI()\n",
        )
        _write(root_path / "backend" / "requirements.txt", "fastapi\nuvicorn\n")

        services = discover_services(root_path)
        by_name = {s.name: s for s in services}

        assert "web" in by_name
        web = by_name["web"]
        assert web.command == "npm run dev"
        assert web.port == 3100  # read from the dev script
        assert web.type == "nextjs"

        backend = next(s for s in services if s.type == "fastapi")
        assert backend.command == "uvicorn app.main:app --port 8000"
        assert backend.port == 8000
        assert backend.confidence == "high"


def test_detects_package_manager_and_defaults() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root_path = Path(tmp)
        service_dir = root_path / "api"
        _write(service_dir / "package.json", json.dumps({"scripts": {"start": "node server.js"}}))
        _write(service_dir / "pnpm-lock.yaml", "lockfileVersion: 5.4")

        services = discover_services(root_path)
        assert len(services) == 1
        assert services[0].command == "pnpm run start"
        assert services[0].port == 3000
        assert services[0].type == "node"


def test_detects_django_and_env_port() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root_path = Path(tmp)
        service_dir = root_path / "site"
        _write(service_dir / "manage.py", "print('django')\n")
        _write(service_dir / ".env", "PORT=8123\nDEBUG=1\n")

        services = discover_services(root_path)
        assert len(services) == 1
        assert services[0].command == "python manage.py runserver 8123"
        assert services[0].port == 8123
        assert services[0].type == "python"


def test_detects_procfile() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root_path = Path(tmp)
        _write(root_path / "Procfile", "web: gunicorn app:app --bind 0.0.0.0:9000\n")
        services = discover_services(root_path)
        assert services
        assert services[0].command.startswith("gunicorn")
        assert services[0].port == 9000


def test_skips_vendor_directories() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root_path = Path(tmp)
        _write(
            root_path / "node_modules" / "dep" / "package.json",
            json.dumps({"scripts": {"dev": "vite"}}),
        )
        _write(root_path / "app" / "package.json", json.dumps({"scripts": {"dev": "vite"}}))
        services = discover_services(root_path)
        assert [s.name for s in services] == ["app"]


def test_empty_and_missing_folders() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root_path = Path(tmp)
        assert discover_services(root_path) == []
        assert discover_services(root_path / "does-not-exist") == []


def test_discovered_service_config_shape() -> None:
    service = DiscoveredService(
        name="api", cwd="C:/Users/<user>/p/api", command="npm run dev", port=3000,
        type="node", reason="package.json",
    )
    cfg = service.as_config()
    assert cfg["name"] == "api"
    assert cfg["port"] == 3000
    assert cfg["command"] == "npm run dev"
