"""Turn raw tracebacks into human explanations + copyable fixes.

A developer staring at ``ModuleNotFoundError: No module named 'psycopg'`` has
to reason about *which* project, *which* environment and *which* command to
run. PortPulse already knows the service, so it can say it in one line and
offer the fix.
"""

from __future__ import annotations

from portpulse.i18n import tr

import re
from dataclasses import dataclass

__all__ = ["Diagnosis", "diagnose", "diagnose_line"]

#: pip package name for common import names
_IMPORT_TO_PIP: dict[str, str] = {
    "psycopg": "psycopg[binary]",
    "psycopg2": "psycopg2-binary",
    "MySQLdb": "mysqlclient",
    "yaml": "pyyaml",
    "PIL": "pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "jwt": "pyjwt",
    "Crypto": "pycryptodome",
    "OpenSSL": "pyopenssl",
}

_MODULE_NOT_FOUND = re.compile(
    r"(?:ModuleNotFoundError|ImportError): No module named ['\"](?P<module>[\w.\-]+)['\"]"
)
_ADDR_IN_USE = re.compile(
    r"(?:\[WinError 10048\][^\n]*|OSError: \[Errno (?:48|98)\][^\n]*|"
    r"error while attempting to bind on address[^\n]*|Address already in use[^\n]*|"
    r"Only one usage of each socket address[^\n]*)",
    re.IGNORECASE,
)
_PERMISSION = re.compile(r"PermissionError: (?P<msg>[^\n]+)")
_FILE_NOT_FOUND = re.compile(r"FileNotFoundError: (?P<msg>[^\n]+)")
_SYNTAX = re.compile(r"SyntaxError: (?P<msg>[^\n]+)")
_CONN_REFUSED = re.compile(r"(?:ConnectionRefusedError|psycopg\.OperationalError|ConnectionError)[^\n]*")
_PORT_HINT = re.compile(r"--port[= ](?P<port>\d{2,5})", re.IGNORECASE)
_ENV_PORT = re.compile(r"(?:PORT|port)[=:]?\s*(?P<port>\d{2,5})")


@dataclass(frozen=True, slots=True)
class Diagnosis:
    """Actionable explanation of a service failure."""

    kind: str  # missing_dependency | port_busy | permission | file | syntax | connection | unknown
    summary: str  # one line, human language
    detail: str = ""  # optional extra context
    fix_label: str = ""
    fix_command: str = ""  # copyable command / value
    action: str = ""  # "install" | "change_port" | "kill_port" | ""

    @property
    def has_fix(self) -> bool:
        return bool(self.fix_command)


def _pip_for(module: str) -> str:
    root = module.split(".")[0]
    return _IMPORT_TO_PIP.get(root, root)


def diagnose_line(line: str) -> Diagnosis | None:
    """Diagnose a single log line (used when only ``last_error`` is known)."""
    match = _MODULE_NOT_FOUND.search(line)
    if match:
        module = match.group("module")
        return Diagnosis(
            kind="missing_dependency",
            summary=tr("缺少 Python 依赖：{module}", module=module),
            detail=tr("该服务的运行环境里没有这个包，与项目目录/导入路径无关。"),
            fix_label=tr("安装依赖"),
            fix_command=f"pip install {_pip_for(module)}",
            action="install",
        )
    match = _ADDR_IN_USE.search(line)
    if match:
        return Diagnosis(
            kind="port_busy",
            summary=tr("端口已被占用"),
            detail=tr("换一个端口，或用幽灵端口扫描器查杀占用进程。"),
            fix_label=tr("换个端口"),
            fix_command="",
            action="change_port",
        )
    match = _PERMISSION.search(line)
    if match:
        return Diagnosis(
            kind="permission",
            summary=tr("权限不足"),
            detail=match.group("msg").strip(),
            fix_label=tr("检查目录/端口权限"),
            fix_command="",
            action="",
        )
    match = _FILE_NOT_FOUND.search(line)
    if match:
        return Diagnosis(
            kind="file",
            summary=tr("文件或目录不存在"),
            detail=match.group("msg").strip(),
            fix_label=tr("检查工作目录"),
            fix_command="",
            action="",
        )
    match = _SYNTAX.search(line)
    if match:
        return Diagnosis(
            kind="syntax",
            summary=tr("代码语法错误"),
            detail=match.group("msg").strip(),
            fix_label=tr("查看日志定位"),
            fix_command="",
            action="",
        )
    if _CONN_REFUSED.search(line):
        return Diagnosis(
            kind="connection",
            summary=tr("依赖的服务连接被拒绝"),
            detail=tr("通常是数据库/缓存等本地服务未启动。"),
            fix_label=tr("先启动依赖服务"),
            fix_command="",
            action="",
        )
    return None


def diagnose(text: str, *, command: str = "") -> Diagnosis | None:
    """Diagnose a whole log blob, best pattern wins."""
    if not text:
        return None

    # 1. missing dependency is the most specific and common
    for line in reversed(text.splitlines()):
        if _MODULE_NOT_FOUND.search(line):
            return diagnose_line(line)

    # 2. port conflicts
    for line in reversed(text.splitlines()):
        if _ADDR_IN_USE.search(line):
            port = None
            hint = _PORT_HINT.search(command) or _ENV_PORT.search(command) or _ENV_PORT.search(text)
            if hint:
                port = hint.group("port")
            detail = (
                tr("端口 {port} 已被其他进程占用。", port=port)
                if port
                else tr("端口已被其他进程占用。")
            )
            return Diagnosis(
                kind="port_busy",
                summary=tr("端口已被占用"),
                detail=detail,
                fix_label=tr("换个端口启动"),
                fix_command=f"--port {port}" if port else "",
                action="change_port",
            )

    # 3. remaining single line patterns
    for line in reversed(text.splitlines()):
        diagnosis = diagnose_line(line)
        if diagnosis is not None:
            return diagnosis

    # 4. fallback: the last error-ish line as-is
    for line in reversed(text.splitlines()):
        if "error" in line.lower() or "exception" in line.lower():
            return Diagnosis(kind="unknown", summary=line.strip()[:120])
    return None


def summary_of(diagnosis: Diagnosis | None) -> str:
    return diagnosis.summary if diagnosis else ""
