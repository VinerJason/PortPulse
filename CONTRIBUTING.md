# Contributing to PortPulse

感谢你的兴趣！/ Thanks for your interest!

## 🧰 开发环境 / Development setup

```bash
git clone https://github.com/VinerJason/PortPulse.git
cd portpulse
python -m pip install -r requirements-dev.txt
python -m pytest -q        # must be green / 必须全绿
```

## 📏 约定 / Conventions

- **Python 3.11+**，类型注解齐全 / full type hints
- **无数据库**：所有持久化必须是 UTF-8 JSON + `os.replace()` 原子写入
- **core 层零 Qt 依赖**：引擎必须能在无头环境运行与测试
- **UI 文案走 `tr()`**：新增用户可见字符串必须包 `tr("中文")` 并在
  `portpulse/i18n.py` 的 `EN` 表里补英文（有测试强制校验）
- **测试先行**：修 bug 先写复现测试；改动 UI 请补/改 `tests/test_ui_smoke.py`
- 基础字号地板 **15px**，间距走 4px 网格，颜色取自 `portpulse/ui/theme.py` 的 Palette

## 🧪 测试 / Tests

```bash
python -m pytest -q                                  # full suite
python -m pytest tests/test_process_engine.py -q     # real processes & ports
python -m pytest tests/test_ui_smoke.py -q           # headless UI (offscreen)
```

真实进程测试会启动/杀死子进程，请勿在测试中依赖系统 Python 的包；测试一律使用
`PORTPULSE_HOME` 隔离数据目录。

## 📮 提交 PR / Pull requests

1. Fork + feature branch（`feat/...`、`fix/...`）
2. 保持提交信息简洁：`feat: ...`、`fix: ...`、`docs: ...`
3. PR 里说明：动机、改了什么、如何验证（附测试结果）
4. 确保 CI/本地 `python -m pytest -q` 全绿

## 🐛 报告问题 / Reporting bugs

请用 Issue 模板，附上：Windows 版本、Python 版本、复现步骤、`.dev-runtime.json`
里的相关服务片段（注意脱敏）。

Please use the issue template and include your Windows/Python versions, repro
steps and the relevant service entry from `.dev-runtime.json` (sanitized).
