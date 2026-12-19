"""Atomic UTF-8 JSON / text file writes.

PortPulse stores everything in plain JSON files (never a database), so writes
must never leave a half-written file behind: data goes to a temp file in the
same directory, is flushed + fsync'ed, then moved over the target with
``os.replace`` which is atomic on both NTFS and POSIX filesystems.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from portpulse.errors import CorruptJsonError, StorageError

__all__ = [
    "atomic_write_bytes",
    "atomic_write_json",
    "atomic_write_text",
    "dumps_json",
    "read_json",
]

JsonT = dict[str, Any] | list[Any]

#: Windows file locking makes readers and ``os.replace`` collide for a few
#: microseconds; transient sharing violations are retried before failing.
_IO_ATTEMPTS = 5
_IO_DELAY = 0.02


def _retry_io(fn: Callable[[], Any]) -> Any:
    last: OSError | None = None
    for attempt in range(_IO_ATTEMPTS):
        try:
            return fn()
        except (PermissionError, BlockingIOError) as exc:  # noqa: PERF203 - rare path
            last = exc
            time.sleep(_IO_DELAY * (attempt + 1))
    assert last is not None
    raise last


def dumps_json(data: Any, *, indent: int | None = 2, sort_keys: bool = False) -> str:
    """Serialise to stable, human readable UTF-8 JSON (no ASCII escaping)."""
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=indent,
        sort_keys=sort_keys,
        allow_nan=False,
    ) + "\n"


def atomic_write_bytes(path: str | os.PathLike[str], payload: bytes) -> Path:
    """Write *payload* to *path* atomically and return the resolved path."""
    target = Path(path).expanduser()
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:  # pragma: no cover - depends on host FS state
        raise StorageError(f"cannot create directory {parent}: {exc}") from exc

    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        _retry_io(lambda: os.replace(tmp_path, target))
    except OSError as exc:
        try:
            tmp_path.unlink(missing_ok=True)
        finally:
            raise StorageError(f"cannot write {target}: {exc}") from exc
    return target


def atomic_write_text(path: str | os.PathLike[str], text: str, *, encoding: str = "utf-8") -> Path:
    """Atomically write text (newline-terminated, UTF-8 by default)."""
    return atomic_write_bytes(path, text.encode(encoding))


def atomic_write_json(
    path: str | os.PathLike[str],
    data: Any,
    *,
    indent: int | None = 2,
    sort_keys: bool = False,
) -> Path:
    """Atomically write *data* as UTF-8 JSON."""
    return atomic_write_text(path, dumps_json(data, indent=indent, sort_keys=sort_keys))


def read_json(path: str | os.PathLike[str], default: JsonT | None = None) -> Any:
    """Read a UTF-8 JSON file.

    Returns *default* when the file does not exist; raises
    :class:`CorruptJsonError` when it exists but cannot be decoded, so callers
    can decide between backing up the file and failing loudly.
    """
    target = Path(path).expanduser()
    try:
        raw = _retry_io(target.read_bytes)
    except FileNotFoundError:
        return default
    except OSError as exc:
        raise StorageError(f"cannot read {target}: {exc}") from exc

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CorruptJsonError(f"{target} is not valid UTF-8: {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise CorruptJsonError(f"{target} is not valid JSON: {exc}") from exc
