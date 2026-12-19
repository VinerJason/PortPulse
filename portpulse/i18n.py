"""Lightweight UI internationalisation (Chinese source + English catalogue).

Design: the **Chinese string is the key**. Code reads ``tr("启动全部")``; in
English mode the catalogue maps it to ``"Start all"``. Unmapped strings fall
back to the source text, so nothing can ever break - and a test scans the UI
source to make sure every ``tr()`` literal has an English entry.

No Qt dependency: the engine can use it too (log hints, diagnosis).
"""

from __future__ import annotations

import threading
from typing import Any

__all__ = [
    "LANGUAGES",
    "available_languages",
    "language",
    "set_language",
    "tr",
    "translate",
]

LANGUAGES: dict[str, str] = {"zh": "中文", "en": "English"}

_lock = threading.RLock()
_current = "zh"

#: Chinese source string -> English translation
EN: dict[str, str] = {
    # ---- composed messages (tr with format args) ----------------------------
    "作者与项目": "Author & project",
    "作者": "Author",
    "邮箱": "Email",
    "源码仓库": "Repository",
    "开源协议": "License",
    "访问 GitHub": "Visit GitHub",
    "双重查杀": "Double kill",
    "运行时快照": "Runtime snapshots",
    "智能导入": "Smart import",
    "中英双语": "中文 / English",
    "界面语言": "Language",
    "界面语言已切换，重启应用后生效": "Language changed - restart the app to apply",
    "端口 {port} 已被其他进程占用。\n": "Port {port} is held by another process.\n",
    "当前端口：{port}，修改后会写入项目配置。": "Current port: {port}. Changes are written to the project config.",
    "修改端口 · {name}": "Change port · {name}",
    "关于 {name}": "About {name}",
    "识别到 {n} 个服务 · 源目录 {folder} —— 请确认名称、命令与端口":
        "Detected {n} services in {folder} — confirm the names, commands and ports",
    "服务 {n}": "service {n}",
    "{name} · {count} 个服务运行中": "{name} · {count} service(s) running",
    "复制 {command}": "Copy {command}",
    "{running}/{total} 运行中": "{running}/{total} running",
    "{running}/{total} 部分运行": "{running}/{total} partly running",
    "字体下载失败，使用系统字体：{exc}": "Font download failed, using system fonts: {exc}",
    "{n} 个字体文件": "{n} font files",
    "{n} 个字体文件（本地缓存）": "{n} font files (local cache)",
    "发现 {n} 个 LISTEN 进程": "Found {n} LISTEN processes",
    "{value} 行": "{value} lines",
    "下载 {name}…": "Downloading {name}…",
    "缺少 Python 依赖：{module}": "Missing Python dependency: {module}",
    "端口 {port} 已被其他进程占用。": "Port {port} is held by another process.",
    "python 入口 {entry}": "python entry point {entry}",
    " · 项目虚拟环境 {name}": " · project virtualenv {name}",
    "# 使用项目虚拟环境: {root}": "# using project virtualenv: {root}",
    "已等待 {seconds:.0f}s，端口 {port} 仍在等待监听（服务启动中）":
        "waited {seconds:.0f}s, port {port} is still waiting to listen (service starting)",
    "端口 {port} 未能监听，且进程已退出": "port {port} never listened and the process has exited",
    "{name}: 端口 {port} 在 {seconds:.0f}s 内未监听": "{name}: port {port} did not listen within {seconds:.0f}s",
    "已复制：{text}": "Copied: {text}",
    "已复制 {n} 行日志": "Copied {n} log lines",
    "正在执行 {op}…": "Running {op}…",
    "端口修改失败：{exc}": "Could not change the port: {exc}",
    "{name} 端口已改为 {port}": "{name} now runs on port {port}",
    "保存失败：{exc}": "Could not save: {exc}",
    "项目「{name}」已保存": "Project “{name}” saved",
    "扫描完成：{n} 个 LISTEN 进程": "Scan complete: {n} LISTEN processes",
    "导入失败：{exc}": "Import failed: {exc}",
    "已导入，共 {n} 个项目": "Imported {n} projects",
    "导出失败：{exc}": "Export failed: {exc}",
    "已导出到 {path}": "Exported to {path}",
    "字体：{note}": "Fonts: {note}",

    # ---- missing / edge keys ----------------------------------------------
    " 秒": " s",
    "秒": "s",
    "使用": "Use",
    "强行退出": "Force quit",
    "选择工作区根目录": "Choose the workspace root folder",
    "该服务的运行环境里没有这个包，与项目目录/导入路径无关。":
        "This package is missing from the service's environment - unrelated to the project folder or import path.",
    "脚本文件 (*.py *.js *.mjs *.cjs *.ps1 *.bat *.cmd *.sh);;所有文件 (*.*)":
        "Scripts (*.py *.js *.mjs *.cjs *.ps1 *.bat *.cmd *.sh);;All files (*.*)",
    "全部": "All",
    "全部停止": "Stop all",
    "取消": "Cancel",
    "保存": "Save",
    "删除": "Delete",
    "添加": "Add",
    "关闭": "Close",
    "打开": "Open",
    "扫描": "Scan",
    "停止": "Stop",
    "启动": "Start",
    "重启": "Restart",
    "强杀": "Force kill",
    "浏览器": "Browser",
    "上一步": "Back",
    "浏览…": "Browse…",
    "高级…": "Advanced…",
    "收起高级": "Hide advanced",
    "（无）": "(none)",
    "主题": "Theme",
    "浅色": "Light",
    "深色（默认 · 护眼）": "Dark (default, easy on the eyes)",
    "平台": "Platform",
    "解释器": "Interpreter",
    "类型": "Type",
    "端口": "Port",
    "进程": "Process",
    "命令行": "Command line",
    "操作": "Actions",
    "数据目录": "Data folders",
    "运行环境": "Runtime environment",
    "系统字体": "System fonts",
    "界面字体": "UI fonts",
    "界面字体 fonts": "UI fonts (fonts)",
    "运行时注册表": "Runtime registry",
    "运行时注册表 runtime": "Runtime registry (runtime)",
    "配置目录": "Config folder",
    "配置目录 config": "Config folder (config)",
    "项目配置": "Projects config",
    "项目配置 projects": "Projects config (projects)",
    "日志目录 logs": "Log folder (logs)",
    "服务名称": "Service name",
    "服务工作目录": "Service working directory",
    "服务列表": "Services",
    "工作目录": "Working directory",
    "工作区目录": "Workspace folder",
    "项目名称": "Project name",
    "新建项目": "New project",
    "编辑项目": "Edit project",
    "创建项目": "Create project",
    "添加服务": "Add service",
    "手动添加": "Added manually",
    "手动添加服务": "Add service manually",
    "启动命令": "Start command",
    "环境变量": "Environment variables",
    "健康检查 URL（可选）": "Health check URL (optional)",
    "新端口": "New port",
    "修改端口": "Change port",
    "端口冲突": "Port conflict",
    "端口范围": "Port range",
    "扫描范围": "Scan range",
    "识别依据": "Detected from",
    "过滤…": "Filter…",
    "重新扫描": "Rescan",
    "开始扫描": "Start scan",
    "扫描中…": "Scanning…",
    "尚未扫描": "Not scanned yet",

    # ---- navigation / pages ----------------------------------------------
    "工 作 区": "W O R K S P A C E S",
    "外 观": "A P P E A R A N C E",
    "行 为": "B E H A V I O R",
    "端 口 扫 描": "P O R T   S C A N",
    "数 据 与 目 录": "D A T A   &   F O L D E R S",
    "关 于": "A B O U T",
    "全局设置": "Settings",
    "幽灵端口扫描器": "Ghost port scanner",
    "智能导入项目": "Smart import",
    "＋ 智能导入项目": "+  Smart import",
    "打开主窗口": "Open main window",
    "打开关于…": "Open about…",
    "打开配置目录": "Open config folder",
    "退出 PortPulse": "Quit PortPulse",
    "实时日志": "Live logs",
    "实时日志（已收起，点击展开）": "Live logs (collapsed, click to expand)",
    "展开日志面板": "Expand log panel",
    "收起日志面板": "Collapse log panel",
    "自动滚动到最新输出": "Auto scroll to the newest output",
    "复制当前日志到剪贴板": "Copy the visible log to the clipboard",
    "清空当前日志": "Clear the current log",
    "查看日志": "Show logs",
    "停止全部": "Stop all",
    "启动全部": "Start all",
    "复制 .dev-runtime.json 的完整路径": "Copy the full path of .dev-runtime.json",
    "复制诊断信息": "Copy diagnostics",
    "关闭到托盘": "Minimize to tray on close",
    "开机自动启动": "Start with Windows",
    "运行巡检间隔": "Background audit interval",
    "启动等待超时": "Start patience",
    "基础字号": "Base font size",
    "使用网络字体": "Use web fonts",
    "下载 / 更新字体": "Download / update fonts",
    "下载代理端口": "Download proxy port",
    "完整代理地址": "Full proxy URL",
    "日志保留行数": "Log lines kept",
    "紧急出口": "Emergency exit",
    "强行退出 PortPulse": "Force quit PortPulse",
    "导入项目配置": "Import projects",
    "导入项目配置…": "Import projects…",
    "导出项目配置": "Export projects",
    "导出项目配置…": "Export projects…",

    # ---- tooltips / hints -------------------------------------------------
    "点击修改端口": "Click to change the port",
    "监听端口的进程 PID": "PID of the process listening on this port",
    "服务端口 / service port": "Service port",
    "递归终结进程树并反查端口补刀": "Recursively kill the process tree, then sweep the port",
    "在浏览器中打开服务地址": "Open the service URL in the browser",
    "扫描 3000~9999 端口上残留的 LISTEN 进程": "Scan for leftover LISTEN processes on ports 3000-9999",
    "选择项目文件夹，自动识别其中的服务并生成配置": "Pick a folder, detect its services and generate the config",
    "配置完整代理地址（socks5://、带账号密码等）": "Configure a full proxy URL (socks5://, with credentials, …)",
    "停止全部服务后立即结束进程（用于界面无响应时）": "Stop all services and end the process immediately (for unresponsive UI)",
    "幽灵端口扫描器会列出该范围内处于 LISTEN 状态的进程。": "The ghost port scanner lists LISTEN processes inside this range.",
    "启动服务时等待端口监听的时间；与巡检间隔无关，超时只是提示「启动中」，不会误判报错。":
        "How long to wait for the port to open at startup. Unrelated to the audit "
        "interval - timing out only shows 'starting', never a false error.",
    "将停止全部服务并立即结束 PortPulse 进程。\n用于界面无响应或托盘无法唤出时。确定继续吗？":
        "All services will be stopped and the PortPulse process ended immediately.\n"
        "Use this when the UI is unresponsive or the tray cannot be opened. Continue?",
    "所有配置均为纯 JSON 文件，无数据库、无遥测。\n":
        "All configuration is plain JSON - no database, no telemetry.\n",
    "运行时快照 .dev-runtime.json 供 OpenCode / Codex 等 Agent 读取。":
        "The .dev-runtime.json snapshot is read by agents such as OpenCode / Codex.",
    "本地多项目进程与端口管理器": "Local multi-project process & port manager",
    "本地多项目进程与端口管理器\n为全栈开发者与 AI Coding Agent 而生":
        "Local multi-project process & port manager\nfor full-stack developers and AI coding agents",
    "PortPulse — 本地多项目进程与端口管理器": "PortPulse — local multi-project process & port manager",
    "外观、行为、端口扫描与数据目录": "Appearance, behaviour, port scanning and data folders",
    "还没有项目\n点击下方「设置」导入或新建":
        "No projects yet\nUse 'Settings' below to import or create one",
    "该项目还没有配置服务。\n点击右上角「智能导入」自动识别，或用「添加服务」手动填写。":
        "This project has no services yet.\nUse 'Smart import' (top right) or 'Add service' to fill it in.",

    # ---- smart import wizard ---------------------------------------------
    "把项目文件夹交给 PortPulse": "Hand PortPulse your project folder",
    "选择项目根目录后，PortPulse 会自动扫描其中的服务并生成启动配置：\n":
        "Pick the project root and PortPulse scans it for services and start commands:\n",
    "· package.json（npm / pnpm / yarn 的 dev、start 脚本）\n":
        "· package.json (npm / pnpm / yarn dev & start scripts)\n",
    "· manage.py（Django）、FastAPI 入口（uvicorn）、Procfile\n":
        "· manage.py (Django), FastAPI entries (uvicorn), Procfile\n",
    "扫描只读取文件，不会修改你的项目。":
        "Scanning only reads files - your project is never modified.",
    "工作区根目录（用于生成 .dev-runtime.json）": "Workspace root (used to write .dev-runtime.json)",
    "工作区名称，例如 my-app": "Workspace name, e.g. my-app",
    "选择项目文件夹": "Choose a project folder",
    "选择项目根目录": "Choose the workspace root",
    "选择服务工作目录": "Choose a service working directory",
    "选择启动脚本": "Choose a start script",
    "选择 .py/脚本…": "Pick .py / script…",
    "目录…": "Folder…",
    "⚠ 请先选择项目文件夹": "⚠ Please choose a project folder first",
    "⚠ 目录不存在，请重新选择": "⚠ Folder does not exist, please pick another",
    "没有识别到可运行的服务。\n可以回到上一步换一个目录，或点击「手动添加服务」。":
        "No runnable services detected.\nGo back and pick another folder, or use 'Add service manually'.",
    "至少保留一个已勾选的服务。": "Keep at least one checked service.",
    "无法保存": "Cannot save",
    "无法创建": "Cannot create",
    "FastAPI 入口 + uvicorn": "FastAPI entry + uvicorn",
    "服务异常": "Service error",

    # ---- service card -----------------------------------------------------
    "运行中": "Running",
    "启动中": "Starting",
    "停止中": "Stopping",
    "已停止": "Stopped",
    "报错": "Error",
    "部分运行": "Partly running",

    # ---- logs -------------------------------------------------------------
    "全部服务已启动": "All services started",
    "全部服务已停止": "All services stopped",
    "服务已启动": "Service started",
    "服务已停止": "Service stopped",
    "服务已重启": "Service restarted",
    "已完成强杀": "Force kill finished",
    "正在启动服务…": "Starting service…",
    "正在停止服务…": "Stopping service…",
    "正在重启服务…": "Restarting service…",
    "正在强制查杀…": "Force killing…",
    "正在启动全部服务…": "Starting all services…",
    "正在停止全部服务…": "Stopping all services…",
    "正在扫描端口…": "Scanning ports…",
    "正在查杀端口进程…": "Killing port processes…",
    "正在下载字体…": "Downloading fonts…",
    "正在启动…": "Starting…",
    "正在停止…": "Stopping…",
    "已最小化到系统托盘，服务继续运行": "Minimized to the tray; services keep running",
    "已请求停止全部服务": "Stop-all requested",

    # ---- ghost port scanner ----------------------------------------------
    "扫描本机处于 LISTEN 状态的残留进程，支持一键查杀":
        "Scan this machine for leftover LISTEN processes and kill them in one click",
    "扫描范围内没有发现 LISTEN 进程": "No LISTEN processes found in this range",

    # ---- ports / diagnosis ------------------------------------------------
    "端口已被占用": "Port already in use",
    "端口已被其他进程占用。": "The port is held by another process.",
    "换一个端口即可启动，或到幽灵端口扫描器里查杀占用进程。":
        "Pick another port to start, or kill the holder in the ghost port scanner.",
    "换一个端口，或用幽灵端口扫描器查杀占用进程。":
        "Change the port, or kill the holder in the ghost port scanner.",
    "换个端口": "Change port",
    "换个端口启动": "Start on another port",
    "缺少 Python 依赖": "Missing Python dependency",  # noqa: placeholder (diagnose builds its own)
    "安装依赖": "Install dependency",
    "代码语法错误": "Syntax error in code",
    "权限不足": "Permission denied",
    "文件或目录不存在": "File or folder not found",
    "依赖的服务连接被拒绝": "A dependency refused the connection",
    "通常是数据库/缓存等本地服务未启动。": "Usually a local service such as a database/cache is not running.",
    "先启动依赖服务": "Start the dependency first",
    "检查工作目录": "Check the working directory",
    "检查目录/端口权限": "Check folder / port permissions",
    "查看日志定位": "Find it in the log",
    "保存后立即重启该服务": "Restart this service right after saving",
    "启动成功后自动打开浏览器": "Open the browser after a successful start",

    # ---- settings labels ---------------------------------------------------
    "每次询问": "Ask every time",
    "自动追加到 .gitignore": "Append to .gitignore automatically",
    "不处理": "Leave it alone",
    "未下载字体，使用系统字体": "Fonts not downloaded; using system fonts",
    "系统字体（字体包未下载）": "System fonts (bundle not downloaded)",
    "字体注册失败，使用系统字体": "Font registration failed; using system fonts",
    "（本地缓存）": "(local cache)",
    "（本次下载）": "(downloaded now)",

    # ---- file dialogs -----------------------------------------------------
    "JSON 文件 (*.json)": "JSON files (*.json)",

    # ---- form placeholders -------------------------------------------------
    "例如 C:/Users/<user>/Projects/my-app": "e.g. C:/Users/<user>/Projects/my-app",
    "例如 http://127.0.0.1:7890 或 socks5://user:pass@host:port":
        "e.g. http://127.0.0.1:7890 or socks5://user:pass@host:port",
    "例如 npm run dev 或 uvicorn app.main:app --port 8001":
        "e.g. npm run dev or uvicorn app.main:app --port 8001",
    "例如 demo_lab": "e.g. my-app",
    "环境变量，每行一条 KEY=VALUE（可留空）": "Environment variables, one KEY=VALUE per line (optional)",

    # ---- discovery reasons -------------------------------------------------
    "项目虚拟环境": "project virtualenv",  # noqa: placeholder (composed in code)
}


def available_languages() -> list[tuple[str, str]]:
    return list(LANGUAGES.items())


def language() -> str:
    with _lock:
        return _current


def set_language(lang: str) -> str:
    """Switch the active language; returns the language actually used."""
    global _current
    with _lock:
        _current = lang if lang in LANGUAGES else "zh"
        return _current


def translate(text: str) -> str:
    """Translate one source string (falls back to the source itself)."""
    with _lock:
        lang = _current
    if lang == "zh":
        return text
    return EN.get(text, text)


def tr(text: str, **fmt: Any) -> str:
    """Translate, then apply ``str.format`` placeholders if given."""
    result = translate(text)
    if fmt:
        try:
            result = result.format(**fmt)
        except (KeyError, IndexError):  # bad placeholder -> keep raw text
            pass
    return result
