# Changelog

All notable changes to PortPulse are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] - 2026-12-20

First public release / 首个公开版本。

### Added / 新增

**Core engine / 核心引擎（无 GUI 依赖）**
- Start / stop / restart / force kill with **double kill** — recursive process-tree
  kill (1.5s grace) + port backstop (port free within 2s) + Windows Job Object
  safety net / 双重彻底查杀
- Dual runtime snapshots: `.dev-runtime.json` (per project) and
  `~/.portpulse/runtime/runtime.json` (global registry), written atomically and
  only when status / pid / uptime bucket / `last_error` change
- Pure JSON storage (no database), atomic writes via `os.replace()`
- Project virtualenv resolution: `PATH` prefixing, `VIRTUAL_ENV` export and
  interpreter rewrite - services never run on the global Python
- Smart service discovery: `package.json` (npm / pnpm / yarn), `manage.py`,
  FastAPI entries, `Procfile`, with port inference from scripts and `.env`
- Failure diagnosis: tracebacks turned into plain language with copyable fixes
  (missing dependency / port busy / permission / syntax / connection)
- Ghost port scanner core for ports `3000~9999`
- `AGENTS.md` snippet generator for OpenCode / Codex

**Desktop shell / 桌面界面（PySide6）**
- Bento service cards with status badges, PID, command preview and quick actions
- Smart import wizard, project editor, quick port editor (click the `PORT` badge)
- Tabbed live log terminal: per-service tabs, filter, one-click copy, collapse,
  2000-line ring buffer, GBK/UTF-8 safe decoding
- Neutral Stone dark / light themes, 15px type floor, animated buttons and
  switches, soft card shadows
- Noto Sans + Roboto Mono fonts, downloaded with proxy support
- System tray with self-painted popup menu (readable even with shell enhancers),
  close-to-tray, stop-all and force quit
- Full Simplified Chinese + English UI, switchable in settings
- Configurable start patience and audit interval, auto-start with Windows

**Docs & open source / 文档与开源**
- Bilingual README with badges, architecture notes and usage tables
- MIT license, changelog, contributing guide, issue / PR templates, CI workflow
- 153 tests: unit + real process / port integration + headless UI smoke
