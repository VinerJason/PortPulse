"""Unit tests: log ring buffer + last_error extraction."""

from __future__ import annotations

from portpulse.core.log_buffer import MAX_LOG_LINES, LogLine, LogRingBuffer, extract_last_error


def test_append_splits_and_buffers_partial_lines() -> None:
    buf = LogRingBuffer()
    created = buf.append("stdout", "hello\nwor")
    assert [line.text for line in created] == ["hello"]
    created = buf.append("stdout", "ld\nsecond\n")
    assert [line.text for line in created] == ["world", "second"]
    assert buf.texts() == ["hello", "world", "second"]


def test_mixed_crlf_and_streams() -> None:
    buf = LogRingBuffer()
    buf.append("stdout", "a\r\nb\rc\n")
    assert buf.texts() == ["a", "b", "c"]
    buf.append("stderr", "oops\n")
    assert buf.texts(stream="stderr") == ["oops"]
    assert [line.stream for line in buf.lines()] == ["stdout", "stdout", "stdout", "stderr"]


def test_ring_buffer_is_capped() -> None:
    buf = LogRingBuffer(maxlen=5)
    for index in range(12):
        buf.append("stdout", f"line-{index}\n")
    assert len(buf) == 5
    assert buf.texts()[-1] == "line-11"
    assert buf.texts()[0] == "line-7"
    assert MAX_LOG_LINES == 2000


def test_flush_partial_and_clear() -> None:
    buf = LogRingBuffer()
    buf.append("stdout", "tail-without-newline")
    assert buf.texts() == []
    assert [line.text for line in buf.flush_partial("stdout")] == ["tail-without-newline"]
    assert buf.flush_partial("stdout") == []
    buf.clear()
    assert len(buf) == 0


def test_keyword_filter() -> None:
    buf = LogRingBuffer()
    buf.append("stdout", "GET /api 200\nERROR: boom\nGET /x 404\n")
    assert buf.texts(contains="error") == ["ERROR: boom"]
    assert buf.texts(contains="nothing") == []


def test_system_lines_are_kept_but_not_used_for_errors() -> None:
    buf = LogRingBuffer()
    buf.add_system("$ python app.py")
    buf.append("stderr", "ValueError: nope\n")
    assert buf.texts(stream="system") == ["$ python app.py"]
    assert extract_last_error(buf.lines()) == "ValueError: nope"


def test_extract_last_error_prefers_traceback_tail() -> None:
    lines = [
        "starting server",
        "Traceback (most recent call last):",
        '  File "app.py", line 3, in <module>',
        "    boom()",
        "RuntimeError: boom: simulated crash",
        "",
    ]
    assert extract_last_error(lines) == "RuntimeError: boom: simulated crash"

    # a later traceback wins over an earlier one
    lines += ["Traceback (most recent call last):", "ValueError: second failure"]
    assert extract_last_error(lines) == "ValueError: second failure"


def test_extract_last_error_matches_error_keywords() -> None:
    assert extract_last_error(["all good"]) is None
    assert extract_last_error(["warn: slow", "Error: cannot bind port 8001"]) == (
        "Error: cannot bind port 8001"
    )
    assert extract_last_error(["CustomException: bad thing"]) == "CustomException: bad thing"
    assert extract_last_error([]) is None


def test_extract_last_error_truncates_long_lines() -> None:
    long_line = "ValueError: " + "x" * 500
    result = extract_last_error([long_line], max_len=64)
    assert result is not None
    assert len(result) == 64
    assert result.endswith("…")


def test_extract_last_error_accepts_log_lines() -> None:
    items = [
        LogLine("stdout", "hello", 0.0),
        LogLine("stderr", "Exception: bad", 0.0),
        LogLine("system", "$ cmd", 0.0),
    ]
    assert extract_last_error(items) == "Exception: bad"
