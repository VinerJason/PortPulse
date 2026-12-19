"""Unit tests: failure diagnosis (turning tracebacks into fixes)."""

from __future__ import annotations

from portpulse.core.diagnose import diagnose, diagnose_line


TRACEBACK = """\
Traceback (most recent call last):
  File "<frozen importlib._bootstrap>", line 1331, in _find_and_load_unlocked
  File "C:/projects/backend/app/core/database.py", line 18, in <module>
    engine = create_engine(
  File "sqlalchemy/engine/create.py", line 602, in create_engine
    dbapi = dbapi_meth(**dbapi_args)
  File "sqlalchemy/dialects/postgresql/psycopg.py", line 498, in import_dbapi
    import psycopg
ModuleNotFoundError: No module named 'psycopg'
"""


def test_missing_dependency_is_explained_with_a_copyable_fix() -> None:
    diagnosis = diagnose(TRACEBACK)
    assert diagnosis is not None
    assert diagnosis.kind == "missing_dependency"
    assert "psycopg" in diagnosis.summary
    assert diagnosis.action == "install"
    assert diagnosis.fix_command == "pip install psycopg[binary]"
    assert diagnosis.has_fix


def test_common_import_names_map_to_pip_packages() -> None:
    assert diagnose_line("ModuleNotFoundError: No module named 'psycopg2'").fix_command == (
        "pip install psycopg2-binary"
    )
    assert diagnose_line("ImportError: No module named 'yaml'").fix_command == "pip install pyyaml"
    assert diagnose_line("ModuleNotFoundError: No module named 'PIL'").fix_command == (
        "pip install pillow"
    )


def test_port_conflict_is_detected() -> None:
    text = "ERROR: [Errno 48] Address already in use\nOSError: [WinError 10048]"
    diagnosis = diagnose(text, command="uvicorn app.main:app --port 8000")
    assert diagnosis is not None
    assert diagnosis.kind == "port_busy"
    assert diagnosis.action == "change_port"
    assert "8000" in diagnosis.detail


def test_win_error_10048_variant() -> None:
    diagnosis = diagnose_line("OSError: [WinError 10048] 通常每个套接字地址只允许使用一次")
    assert diagnosis is not None
    assert diagnosis.kind == "port_busy"
    assert diagnosis.action == "change_port"


def test_syntax_and_connection_errors() -> None:
    assert diagnose_line("SyntaxError: invalid syntax").kind == "syntax"
    assert diagnose_line("ConnectionRefusedError: [Errno 111] Connection refused").kind == "connection"
    assert diagnose_line("PermissionError: [Errno 13] Permission denied").kind == "permission"


def test_unknown_log_falls_back_to_a_summary() -> None:
    diagnosis = diagnose("RuntimeError: something exploded")
    assert diagnosis is not None
    assert diagnosis.kind == "unknown"
    assert "something exploded" in diagnosis.summary


def test_empty_input_is_not_diagnosable() -> None:
    assert diagnose("") is None
    assert diagnose_line("") is None
