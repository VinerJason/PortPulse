"""Unit tests: launcher abstraction + mixed-encoding decoder."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from helpers import fixture_command, wait_until
from portpulse.core.launcher import ChunkDecoder, LaunchSpec, SubprocessLauncher
from portpulse.errors import LaunchError


def _run_script(tmp_path: Path, source: str) -> tuple[list[tuple[str, str]], list[int]]:
    """Write *source* to a temp script, run it and return (chunks, exit codes)."""
    script = tmp_path / "script.py"
    script.write_text(source, encoding="utf-8")
    launcher = SubprocessLauncher()
    chunks: list[tuple[str, str]] = []
    done: list[int] = []
    spec = LaunchSpec(command=f'"{sys.executable}" "{script}"', cwd=str(tmp_path))
    launcher.start(spec, on_output=lambda stream, text: chunks.append((stream, text)), on_exit=done.append)
    assert wait_until(lambda: bool(done), timeout=30), "process did not exit"
    return chunks, done


# --------------------------------------------------------------------------- #
# ChunkDecoder
# --------------------------------------------------------------------------- #
def test_decoder_utf8() -> None:
    decoder = ChunkDecoder()
    assert decoder.feed("中文 ok\n".encode("utf-8")) == "中文 ok\n"


def test_decoder_gbk_fallback() -> None:
    decoder = ChunkDecoder()
    assert decoder.feed("中文输出\n".encode("gbk")) == "中文输出\n"


def test_decoder_mixed_encodings_in_one_stream() -> None:
    decoder = ChunkDecoder()
    assert decoder.feed("ascii ".encode()) == "ascii "
    assert decoder.feed("中文".encode("gbk")) == "中文"
    assert decoder.feed(" more\n".encode()) == " more\n"


def test_decoder_holds_split_multibyte_char() -> None:
    decoder = ChunkDecoder()
    payload = "日本語テキスト\n".encode("utf-8")
    first = decoder.feed(payload[:5])  # cuts a 3-byte char in half
    rest = decoder.feed(payload[5:])
    assert first + rest == "日本語テキスト\n"


def test_decoder_never_raises_on_garbage() -> None:
    decoder = ChunkDecoder()
    text = decoder.feed(b"\xff\xfe\xfa garbage \x00")
    assert isinstance(text, str)
    assert decoder.flush() == ""


def test_decoder_flush_returns_pending_bytes() -> None:
    decoder = ChunkDecoder()
    decoder.feed(b"\xe4\xb8")  # first two bytes of a utf-8 char
    tail = decoder.flush()
    assert isinstance(tail, str)


# --------------------------------------------------------------------------- #
# SubprocessLauncher
# --------------------------------------------------------------------------- #
def test_subprocess_launcher_streams_output_and_exit_code(tmp_path: Path) -> None:
    chunks, done = _run_script(tmp_path, "print('hello from launcher')\nraise RuntimeError('boom')\n")
    assert done and done[0] != 0
    text = "".join(t for _, t in chunks)
    assert "hello from launcher" in text
    assert "RuntimeError: boom" in text


def test_subprocess_launcher_reports_streams_separately(tmp_path: Path) -> None:
    source = (
        "import sys\n"
        "sys.stdout.write('OUT\\n')\n"
        "sys.stderr.write('ERR\\n')\n"
        "sys.exit(3)\n"
    )
    chunks, done = _run_script(tmp_path, source)
    assert done == [3]
    assert "OUT" in "".join(t for stream, t in chunks if stream == "stdout")
    assert "ERR" in "".join(t for stream, t in chunks if stream == "stderr")


def test_subprocess_launcher_gbk_bytes_are_decoded(tmp_path: Path) -> None:
    source = "import sys\nsys.stdout.buffer.write('中文测试\\n'.encode('gbk'))\n"
    chunks, _ = _run_script(tmp_path, source)
    assert "中文测试" in "".join(t for _, t in chunks)


def test_fixture_command_runs_through_shell(tmp_path: Path) -> None:
    """The exact command shape used by the engine tests must work."""
    launcher = SubprocessLauncher()
    chunks: list[str] = []
    done: list[int] = []
    spec = LaunchSpec(command=fixture_command("--port", 1, "--crash"), cwd=str(tmp_path))
    launcher.start(spec, on_output=lambda s, t: chunks.append(t), on_exit=done.append)
    assert wait_until(lambda: bool(done), timeout=30)
    assert done[0] != 0
    assert "RuntimeError: boom: simulated crash" in "".join(chunks)


def test_command_with_spaces_in_paths(tmp_path: Path) -> None:
    """cmd.exe quoting: interpreter + script paths may contain spaces."""
    spaced_dir = tmp_path / "dir with spaces"
    spaced_dir.mkdir()
    script = spaced_dir / "hello.py"
    script.write_text("print('HELLO_FROM_SPACED_DIR')\n", encoding="utf-8")

    launcher = SubprocessLauncher()
    text: list[str] = []
    done: list[int] = []
    spec = LaunchSpec(command=f'"{sys.executable}" "{script}"', cwd=str(spaced_dir))
    launcher.start(spec, on_output=lambda s, chunk: text.append(chunk), on_exit=done.append)
    assert wait_until(lambda: bool(done), timeout=30)
    assert wait_until(lambda: "HELLO_FROM_SPACED_DIR" in "".join(text), timeout=5)


def test_launcher_env_merging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PORTPULSE_TEST_ENV", "from-parent")
    spec = LaunchSpec(command="x", cwd=".", env={"PORTPULSE_TEST_ENV": "from-spec", "EXTRA": "1"})
    env = spec.build_env()
    assert env["PORTPULSE_TEST_ENV"] == "from-spec"
    assert env["EXTRA"] == "1"
    assert "PATH" in env


def test_empty_command_is_rejected() -> None:
    with pytest.raises(LaunchError):
        SubprocessLauncher().start(LaunchSpec(command="   ", cwd="."), on_output=lambda s, t: None)


def test_launch_spec_defaults() -> None:
    spec = LaunchSpec(command="npm run dev", cwd="C:/proj")
    assert spec.shell is True
    assert spec.env is None
    assert "PATH" in spec.build_env()
