"""Unit tests: atomic JSON / text writes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from portpulse.core.atomic_io import atomic_write_json, atomic_write_text, dumps_json, read_json
from portpulse.errors import CorruptJsonError, StorageError


def test_write_and_read_json_utf8(tmp_path: Path) -> None:
    target = tmp_path / "data" / "projects.json"
    payload = {"workspace": "实验项目", "port": 8001, "nested": {"ok": True}}
    written = atomic_write_json(target, payload)
    assert written == target
    assert json.loads(target.read_text(encoding="utf-8")) == payload
    assert "实验项目" in target.read_text(encoding="utf-8")  # no ascii escaping
    assert read_json(target) == payload


def test_write_is_atomic_and_leaves_no_temp_files(tmp_path: Path) -> None:
    target = tmp_path / "runtime.json"
    for index in range(5):
        atomic_write_json(target, {"index": index})
    assert read_json(target) == {"index": 4}
    leftovers = [p for p in tmp_path.iterdir() if p.name != "runtime.json"]
    assert leftovers == []


def test_overwrite_existing_file(tmp_path: Path) -> None:
    target = tmp_path / "a.json"
    atomic_write_json(target, {"v": 1})
    atomic_write_json(target, {"v": 2})
    assert read_json(target) == {"v": 2}


def test_read_json_missing_returns_default(tmp_path: Path) -> None:
    assert read_json(tmp_path / "missing.json") is None
    assert read_json(tmp_path / "missing.json", default={"x": 1}) == {"x": 1}


def test_read_json_corrupt_raises(tmp_path: Path) -> None:
    target = tmp_path / "bad.json"
    target.write_text("{not json", encoding="utf-8")
    with pytest.raises(CorruptJsonError):
        read_json(target)
    target.write_bytes(b"\xff\xfe\x00broken")
    with pytest.raises(CorruptJsonError):
        read_json(target)


def test_atomic_write_failure_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "x.json"

    def boom(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("portpulse.core.atomic_io.os.replace", boom)
    with pytest.raises(StorageError):
        atomic_write_json(target, {"a": 1})
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []  # temp file cleaned up


def test_dumps_json_stable_and_text_write(tmp_path: Path) -> None:
    assert dumps_json({"b": 1, "a": 2}, sort_keys=True) == '{\n  "a": 2,\n  "b": 1\n}\n'
    target = tmp_path / "note.txt"
    atomic_write_text(target, "héllo 中文\n")
    assert target.read_text(encoding="utf-8") == "héllo 中文\n"
