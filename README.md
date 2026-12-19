<div align="center">

# 🌊 PortPulse

**本地多项目进程与端口管理器 · Local multi-project process & port manager**

<br/>

*为全栈开发者与 AI Coding Agent 而生 —— 启停服务、彻底查杀端口残留、实时导出运行环境快照*

*Built for full-stack developers and AI coding agents — start/stop services, kill orphaned ports, export live runtime snapshots*

<br/>

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/PySide6-Qt%206-5CA141?style=flat-square&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython/)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6?style=flat-square&logo=windows&logoColor=white)](#-requirements--环境要求)
[![License](https://img.shields.io/badge/license-MIT-yellow?style=flat-square)](LICENSE)
[![i18n](https://img.shields.io/badge/i18n-中文%20%7C%20English-blue?style=flat-square)](#-internationalization--国际化)

<br/>
<br/>

<table>
<tr>
<td>

**中文** · PortPulse 用一个桌面应用统一管理多个本地开发项目的启停脚本，彻底查杀 `npm run dev` / `uvicorn --reload` 这类多层子进程留下的孤儿端口，并实时导出轻量 JSON 运行时快照，让 OpenCode / Codex 等 AI Agent **免猜测**读取你的运行环境。

</td>
<td>

**English** · PortPulse is one desktop app to start and stop the dev services of every local project, aggressively kill the orphaned port holders left behind by `npm run dev` / `uvicorn --reload`, and continuously export a tiny JSON runtime snapshot so AI coding agents can read your environment **without guessing**.

</td>
</tr>
</table>

</div>

---

## 📑 Table of Contents

- [✨ Features / 功能特性](#-features--功能特性)
- [📸 Screenshots / 界面](#-screenshots--界面)
- [🚀 Quick Start / 快速开始](#-quick-start--快速开始)
- [🧭 Usage / 使用说明](#-usage--使用说明)
- [🤖 Runtime Snapshot for AI Agents / 运行时快照](#-runtime-snapshot-for-ai-agents--运行时快照)
- [🩺 Failure Diagnosis / 错误诊断](#-failure-diagnosis--错误诊断)
- [🌍 Internationalization / 国际化](#-internationalization--国际化)
- [🗂 Data Files / 数据文件](#-data-files--数据文件)
- [🏗 Architecture / 架构](#-architecture--架构)
- [🧪 Development / 开发](#-development--开发)
- [🗺 Roadmap / 路线图](#-roadmap--路线图)
- [📄 License / 许可证](#-license--许可证)

---

## ✨ Features / 功能特性

| | Feature / 功能 | Details / 说明 |
| :-: | --- | --- |
| 🧭 | **Smart import / 智能导入** | Pick a folder → auto detect services from `package.json` / `manage.py` / FastAPI entry / `Procfile`, with commands and ports filled in |
| 🗂 | **Workspaces / 工作区分组** | One project, many services — e.g. `demo_lab` → `backend` + `frontend` |
| 🐍 | **Project venv first / 项目虚拟环境优先** | Detects `.venv` / `venv` and runs everything with the project interpreter, never the global one |
| 🚀 | **One-click control / 一键启停** | Per-service start / stop / restart / force kill, plus project-wide start-all / stop-all |
| 💀 | **Double kill / 双重彻底查杀** | ① recursive process-tree kill (1.5s grace) ② port backstop scan (port free within 2s) ③ Windows Job Object safety net |
| 👻 | **Ghost port scanner / 幽灵端口扫描器** | LISTEN processes on `3000~9999` with port / PID / name / command line — kill any of them |
| 📡 | **Runtime snapshots / 运行时快照** | `.dev-runtime.json` per project + global `~/.portpulse/runtime/runtime.json`, written only on real change |
| 🩺 | **Failure diagnosis / 错误诊断** | Turns tracebacks into plain language + a copyable fix (`pip install psycopg[binary]`, "port busy", …) |
| 📜 | **Live log terminal / 实时日志** | Tabs per service, colourised, keyword filter, one-click copy, 2000-line ring buffer, GBK/UTF-8 safe |
| 🎨 | **Neutral Stone design / 中性石设计** | Dark (default) & light themes, Bento cards, breathing status dots, 15px type floor, soft shadows |
| 🔤 | **Noto Sans + Roboto Mono** | Downloaded automatically (proxy friendly), offline fallback to system fonts |
| 🔔 | **System tray / 系统托盘** | Close to tray, running-project menu, stop-all & force quit; self-painted menu immune to shell hooks |
| 🌍 | **i18n / 中英双语** | Full UI in Simplified Chinese and English, switchable at runtime |
| 💾 | **Plain JSON storage / 纯 JSON** | **No database at all** — UTF-8 JSON written atomically via `os.replace()` |

---

## 📸 Screenshots / 界面

> 深色主题 · Bento 卡片 · 实时日志标签页 · 状态呼吸灯
> Dark theme · Bento cards · tabbed live logs · breathing status dots

```
┌──────────────┬──────────────────────────────────────────────────────┐
│ ◉ PortPulse  │  demo_lab        [▶ 启动全部] [■ 停止全部]  [+]   │
│              │  ~/Projects/demo_lab                             │
│ 工 作 区     │  ┌────────────────────┐  ┌────────────────────┐      │
│ ◉ demo   │  │ ● 运行中  PORT 8001│  │ ○ 已停止  PORT 3000│      │
│   1/2 运行中 │  │ backend            │  │ frontend           │      │
│ ○ portfolio  │  │ $ uvicorn app:app  │  │ $ npm run dev      │      │
│              │  │ [停止][重启][强杀] │  │ [启动][重启][强杀] │      │
│ ＋ 智能导入  │  └────────────────────┘  └────────────────────┘      │
│ 幽灵端口扫描 │  实时日志  [全部][backend][frontend]        [复制][清空]│
│ 全局设置     │  $ uvicorn app.main:app --port 8001                  │
└──────────────┴──────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Start / 快速开始

### 📦 Requirements / 环境要求

- Windows 10 / 11（进程与端口引擎针对 Windows 优化，核心层可跨平台）
- Python **3.11+**

### 🔧 Install / 安装

```bash
git clone https://github.com/VinerJason/PortPulse.git
cd portpulse
python -m pip install -r requirements.txt
```

### ▶️ Run / 运行

```bash
python -m portpulse.app        # with console / 带控制台窗口
pythonw portpulse.pyw          # no console — recommended / 无控制台，推荐
python -m portpulse.app --version
```

> 💡 **Windows tip**：想实现「关窗后只剩托盘图标」，请用 `pythonw portpulse.pyw` 或安装后的 `portpulse.exe`，避免残留黑色终端窗口。

### ✅ Self-check / 自检

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q            # 150+ tests: unit + real processes/ports + headless UI
```

---

## 🧭 Usage / 使用说明

| # | 中文 | English |
|:-:| --- | --- |
| 1 | **导入项目**：左下角「＋ 智能导入项目」→ 选文件夹 → 自动识别服务 → 勾选确认 | **Import**: hit *＋ Smart import*, pick a folder, confirm the detected services |
| 2 | **手动创建**：编辑项目 → 添加服务，可用「选择 .py/脚本…」自动生成命令 | **Manual**: *Edit project → Add service*; the script picker fills the command for you |
| 3 | **端口冲突**：点卡片上的 `PORT 徽章` 快速改端口，或一键查杀占用进程 | **Port conflict**: click the `PORT badge` to change the port in one click |
| 4 | **启停**：卡片上的启动/停止/重启/强杀，或顶部启动全部/停止全部 | **Control**: start / stop / restart / force kill per card, or all at once |
| 5 | **看日志**：底部标签页切换服务，支持过滤、复制、自动滚动 | **Logs**: tabs per service with filter, copy and autoscroll |
| 6 | **清残留**：幽灵端口扫描器，列出并查杀 LISTEN 进程 | **Cleanup**: ghost port scanner lists and kills LISTEN processes |
| 7 | **给 Agent 用**：设置页一键复制 `AGENTS.md` 接入规则 | **Agents**: copy the `AGENTS.md` snippet from settings |

> 🔥 **强杀 / Force kill** = 进程树递归终结 → 端口反查补刀 → Job Object 兜底，通常 **2 秒内**端口彻底释放。

---

## 🤖 Runtime Snapshot for AI Agents / 运行时快照

### 项目级 / Project level — `<workspace_root>/.dev-runtime.json`

```json
{
  "updated_at": "2026-12-19T12:00:00+08:00",
  "workspace": "my-app",
  "root_dir": "C:/Users/<user>/Projects/my-app",
  "services": [
    {
      "name": "backend",
      "type": "fastapi",
      "status": "running",
      "port": 8001,
      "url": "http://127.0.0.1:8001",
      "cwd": "C:/Users/<user>/Projects/my-app/backend",
      "entry": "uvicorn app.main:app --port 8001",
      "pid": 18420,
      "last_error": null,
      "uptime": "5-30m"
    }
  ]
}
```

| 字段 / Field | 说明 / Meaning |
| --- | --- |
| `status` | `starting` / `running` / `stopping` / `stopped` / `error` |
| `pid` | **监听该端口的进程 PID**（与 netstat 一致）/ the PID that owns the port |
| `uptime` | 粗粒度运行时长档位 / coarse uptime bucket |
| `last_error` | 最近一次错误摘要 / last extracted error summary |

### 全局级 / Global registry — `~/.portpulse/runtime/runtime.json`

Aggregates every registered project: `{ "updated_at": ..., "projects": [<project snapshot>...] }`.

### 写入策略 / Write policy

- 启动成功（端口进入 `LISTEN`）、手动停止、进程崩溃时**立即**写入
- 运行中每 **20 秒**静默巡检，**仅当 状态 / PID / 运行时长档位 / last_error 变化**时才原子重写
- 所有写入走临时文件 + `os.replace()`，永不产生半截文件

*Immediate writes on start/stop/crash; a silent 20s audit writes only when status / pid / uptime bucket / `last_error` changed. Every write is atomic.*

---

## 🩺 Failure Diagnosis / 错误诊断

PortPulse reads your logs so you don't have to:

| 你看到的 / Raw | PortPulse 说 / Diagnosis | 一键修复 / Fix |
| --- | --- | --- |
| `ModuleNotFoundError: No module named 'psycopg'` | 缺少 Python 依赖：psycopg / missing dependency | `pip install psycopg[binary]` |
| `[WinError 10048] Address already in use` | 端口已被占用 / port busy | 换端口 / change port |
| `ConnectionRefusedError` | 依赖的服务连接被拒绝 / dependency not up | 先启动依赖服务 |
| `PermissionError` / `SyntaxError` | 权限不足 / 语法错误 | 定位到日志行 |

---

## 🌍 Internationalization / 国际化

- 简体中文与 English 全量界面，运行时切换：**设置 → 外观 → 界面语言**
- 实现：`portpulse/i18n.py` 轻量查表（中文为 key，英文为译文），测试自动校验每个 `tr()` 文案都有英文译文
- Full Chinese & English UI, switchable at runtime; a test enforces that every `tr()` string has an English entry

```python
from portpulse.i18n import tr, set_language
set_language("en")           # "zh" | "en"
print(tr("启动全部"))        # -> "Start all"
```

---

## 🗂 Data Files / 数据文件

| Path / 路径 | Purpose / 用途 |
| --- | --- |
| `~/.portpulse/config/projects.json` | 项目与服务配置 / project & service config |
| `~/.portpulse/config/settings.json` | 界面偏好 / UI preferences |
| `~/.portpulse/runtime/runtime.json` | 全局运行时注册表（Agent 读取）/ global runtime registry |
| `~/.portpulse/fonts/` | 界面字体 / UI fonts |
| `<workspace_root>/.dev-runtime.json` | 项目级快照（Agent 读取）/ project snapshot |

Set `PORTPULSE_HOME` to relocate the whole tree (used by tests). 旧版平铺文件会自动迁移 / legacy flat files are migrated automatically.

---

## 🏗 Architecture / 架构

```
portpulse/
├─ models/            纯数据模型（无 I/O）/ pure data models
│   ├─ service.py     ServiceConfig
│   ├─ project.py     ProjectConfig（工作区分组）
│   └─ runtime.py     状态枚举 / 快照结构 / 内容签名
├─ core/              核心引擎（可无 GUI 独立使用）/ headless core
│   ├─ process_engine.py   启停、双重查杀、巡检、快照触发
│   ├─ launcher.py         启动抽象 + GBK/UTF-8 混合解码
│   ├─ winjob.py           ctypes Job Object（孤儿兜底）
│   ├─ venv.py             项目虚拟环境解析 / project venv resolution
│   ├─ port_utils.py       psutil 端口扫描 + netstat 兜底
│   ├─ log_buffer.py       环形缓冲 + last_error 提取
│   ├─ diagnose.py         错误诊断 / failure diagnosis
│   ├─ discovery.py        服务自动识别 / smart service discovery
│   ├─ snapshot.py         快照构建 + 写入判变
│   ├─ storage.py          JSON 存储（原子写）
│   ├─ fonts.py            字体下载（支持代理）
│   ├─ autostart.py        开机自启（Windows Run 键）
│   ├─ gitignore.py        快照忽略守卫
│   └─ agents_md.py        AGENTS.md 规则生成
├─ i18n.py            中英翻译层 / translation layer
└─ ui/                PySide6 桌面层 / desktop shell
    ├─ main_window.py      导航 + 工作区 + 日志 + 托盘
    ├─ controller.py       引擎线程桥接（QThreadPool）
    ├─ qprocess_launcher.py QProcess 后端（专用宿主线程）
    ├─ theme.py            Neutral Stone 设计系统 + QSS
    └─ widgets/ pages/ dialogs/
```

---

## 🧪 Development / 开发

```bash
python -m pytest -q                                  # 全量 / full suite
python -m pytest tests/test_process_engine.py -q     # 真实进程与端口集成
python -m pytest tests/test_ui_smoke.py -q           # 无头 UI 冒烟 / headless UI
python -m compileall portpulse tests                 # 语法自检
```

测试夹具 `tests/fixtures/hold_port.py` 模拟四种真实形态：直接持有端口（uvicorn）、父进程转发（npm run dev）、启动即抛孤儿、启动即崩溃，另有 `--delay` 模拟慢启动。

---

## 🗺 Roadmap / 路线图

- ✅ **Phase 1** — 核心引擎：JSON 存储、`.dev-runtime.json`、Windows 双重查杀
- ✅ **Phase 2** — PySide6 桌面界面：Bento 卡片、项目编辑器、日志终端、系统托盘
- ✅ **Phase 3** — 幽灵端口面板、AGENTS.md 生成、错误诊断、中英双语 README
- ✅ **v0.2** — 智能导入、项目 venv 优先、错误诊断、i18n、自绘托盘菜单、字号体系
- 🔜 Planned / 计划中：`health_url` 健康检查、开机自启托盘气泡增强、打包单文件 exe、远程快照只读分享

---

## 📄 License / 许可证

[MIT](LICENSE) © [Vixent](https://github.com/VinerJason) · [@VinerJason](https://github.com/VinerJason) · vinerjason@qq.com

<div align="center">
<br/>
<b>如果 PortPulse 帮你省下了排查端口的时间，请给个 ⭐ Star 支持一下</b>
<br/>
<i>If PortPulse saved you from another port hunt, please leave a ⭐</i>
</div>
