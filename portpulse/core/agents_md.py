"""Generator for the "AGENTS.md 接入规则" snippet (OpenCode / Codex).

The snippet tells an AI coding agent where the runtime snapshots live and how
to read them, so it never has to guess ports or probe the OS. All example
paths are generic placeholders (``<user>``), never machine specific.
"""

from __future__ import annotations

from pathlib import Path

from portpulse.models.project import RUNTIME_FILENAME

__all__ = ["build_agents_md"]

_TEMPLATE = """\
# PortPulse 运行时上下文接入规则（供 OpenCode / Codex 等 AI Agent 使用）

本机使用 **PortPulse** 统一管理本地开发项目的进程与端口。开始任何依赖"服务运行状态"的任务前，
请先读取运行时快照，**不要猜测端口、不要用 netstat / lsof 重新探测**。

## 快照位置

| 层级 | 路径 | 内容 |
| --- | --- | --- |
| 项目级 | `<workspace_root>/{runtime_file}` | 当前工作区全部服务的实时状态 |
| 全局级 | `{registry_file}` | 本机所有已注册项目的汇总 |

> Windows 路径写法：`C:/Users/<user>/.portpulse/runtime/runtime.json`；macOS / Linux：`~/.portpulse/runtime/runtime.json`。

## 字段说明

```json
{{
  "updated_at": "2026-12-19T12:00:00+08:00",
  "workspace": "my-app",
  "root_dir": "C:/Users/<user>/Projects/my-app",
  "services": [
    {{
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
    }}
  ]
}}
```

- `status`：`starting` / `running` / `stopping` / `stopped` / `error`
- `pid`：**监听该端口的进程 PID**（与 netstat 一致）；`entry` 是启动命令，`cwd` 是工作目录
- `uptime`：粗粒度运行时长档位（`0-1m`/`1-5m`/`5-30m`/`30m-2h`/`2-8h`/`8h+`）
- `last_error`：最近一次错误摘要（`Error:` / `Traceback` / `Exception` 提取结果）
- 快照仅在 **状态 / PID / 运行时长档位 / last_error** 变化时才会重写，`updated_at` 即最后一次真实变更时间；
  内容未变时读到的文件不会更新，这是正常的

## 使用约定

1. 判断"某个服务是否在跑、跑在哪个端口"→ 读快照，不要起新进程去探测。
2. 需要启停服务 → 提示用户用 PortPulse 操作（它会递归终结进程树并反查端口补刀）；
   确需自行处理时，按 `pid` 用进程树方式清理，避免留下孤儿进程。
3. 发现 `last_error` 非空且 `status` 为 `error` → 直接采用该摘要定位问题，再看服务日志。
4. 快照由 PortPulse 自动维护，**不要手工编辑**；如需忽略，请确认 `{gitignore_rule}` 已在 `.gitignore` 中。

## 目录结构

```
~/.portpulse/
    config/projects.json     项目与服务配置
    config/settings.json     界面偏好
    runtime/runtime.json     全局运行时注册表（本文件指向的全局快照）
    fonts/                   界面字体
```
"""


def build_agents_md(*, registry_file: str | Path | None = None) -> str:
    """Return the ready-to-paste AGENTS.md integration snippet."""
    if registry_file is not None:
        registry_path = Path(registry_file).expanduser()
        registry_display = str(registry_path).replace("\\", "/")
        # keep machine specific paths out of the snippet
        home = Path.home()
        try:
            registry_display = "~/" + str(registry_path.relative_to(home)).replace("\\", "/")
        except ValueError:
            pass
    else:
        registry_display = "~/.portpulse/runtime/runtime.json"

    return _TEMPLATE.format(
        runtime_file=RUNTIME_FILENAME,
        registry_file=registry_display,
        gitignore_rule=RUNTIME_FILENAME,
    )
