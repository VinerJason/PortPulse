"""Per-service log ring buffer with mixed-encoding tolerant line handling and
``last_error`` extraction (``Error:`` / ``Traceback`` / ``Exception``).
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Iterable, Sequence

__all__ = ["LogLine", "LogRingBuffer", "extract_last_error", "MAX_LOG_LINES"]

MAX_LOG_LINES = 2000

_TRACEBACK_HEADER = re.compile(r"^\s*Traceback \(most recent call last\):")
_ERROR_LINE = re.compile(
    r"(?i)(?:"
    r"\b(?:error|exception|critical|fatal|traceback)\b"  # keyword anywhere
    r"|^\s*[A-Za-z_][\w.]*(?:Error|Exception|Warning)\b"  # FooError: ... / FooException: ...
    r")"
)
_BLANK = re.compile(r"^\s*$")


@dataclass(frozen=True, slots=True)
class LogLine:
    """One captured output line."""

    stream: str  # "stdout" | "stderr" | "system"
    text: str
    time: float

    def format(self) -> str:
        stamp = time.strftime("%H:%M:%S", time.localtime(self.time))
        return f"[{stamp}] [{self.stream}] {self.text}"


class LogRingBuffer:
    """Fixed-size (2000 lines) thread safe log buffer per service."""

    def __init__(self, maxlen: int = MAX_LOG_LINES) -> None:
        self._lines: deque[LogLine] = deque(maxlen=max(1, maxlen))
        self._lock = threading.RLock()
        self._partial: dict[str, str] = {}

    # ------------------------------------------------------------------ #
    def append(self, stream: str, text: str, *, now: float | None = None) -> list[LogLine]:
        """Append raw text, splitting it into complete lines.

        Partial trailing lines are held back until the next chunk arrives so
        that pipe chunking never splits a log entry in half.
        """
        if not text:
            return []
        stamp = now if now is not None else time.time()
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        pending = self._partial.get(stream, "") + text
        parts = pending.split("\n")
        tail = parts.pop()  # may be an incomplete line
        created: list[LogLine] = []
        with self._lock:
            for part in parts:
                line = LogLine(stream, part, stamp)
                self._lines.append(line)
                created.append(line)
            self._partial[stream] = tail
        return created

    def flush_partial(self, stream: str, *, now: float | None = None) -> list[LogLine]:
        """Force out a trailing partial line (called on process exit)."""
        with self._lock:
            tail = self._partial.pop(stream, "")
        if not tail:
            return []
        stamp = now if now is not None else time.time()
        line = LogLine(stream, tail, stamp)
        with self._lock:
            self._lines.append(line)
        return [line]

    def add_system(self, text: str) -> list[LogLine]:
        return self.append("system", text if text.endswith("\n") else text + "\n")

    # ------------------------------------------------------------------ #
    def lines(self, *, stream: str | None = None, contains: str | None = None) -> list[LogLine]:
        with self._lock:
            items = list(self._lines)
        if stream is not None:
            items = [line for line in items if line.stream == stream]
        if contains:
            needle = contains.lower()
            items = [line for line in items if needle in line.text.lower()]
        return items

    def texts(self, **kwargs: object) -> list[str]:
        return [line.text for line in self.lines(**kwargs)]  # type: ignore[arg-type]

    def clear(self) -> None:
        with self._lock:
            self._lines.clear()
            self._partial.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._lines)


def extract_last_error(
    lines: Sequence[LogLine] | Iterable[str],
    *,
    max_len: int = 240,
) -> str | None:
    """Extract the most recent error summary from a log.

    Preference order:

    1. the final line of the *last* Python traceback (the exception repr)
    2. the last line matching ``Error:`` / ``Exception`` / ``Traceback``
    """
    texts: list[str] = []
    for item in lines:
        if isinstance(item, LogLine):
            if item.stream == "system":
                continue
            texts.append(item.text)
        else:
            texts.append(str(item))
    if not texts:
        return None

    last_tb = -1
    for index, text in enumerate(texts):
        if _TRACEBACK_HEADER.match(text):
            last_tb = index
    if last_tb >= 0:
        tail = [t for t in texts[last_tb + 1 :] if not _BLANK.match(t)]
        if tail:
            return _trim(tail[-1], max_len)

    for text in reversed(texts):
        if _BLANK.match(text):
            continue
        if _ERROR_LINE.search(text):
            return _trim(text, max_len)
    return None


def _trim(text: str, max_len: int) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"
