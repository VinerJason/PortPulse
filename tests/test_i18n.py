"""i18n tests: language switching + catalogue completeness.

The completeness test scans the source for ``tr("...")`` literals and asserts
that every one has an English entry - the guarantee that the UI never shows a
half-translated screen.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from portpulse import i18n
from portpulse.i18n import available_languages, language, set_language, tr

ROOT = Path(__file__).resolve().parents[1] / "portpulse"
_STRING = re.compile(r"""tr\(("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""")
_SKIP = {"i18n.py", "agents_md.py"}


def _source_strings() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for path in sorted(ROOT.rglob("*.py")):
        if path.name in _SKIP:
            continue
        source = path.read_text(encoding="utf-8")
        for match in _STRING.finditer(source):
            value = ast.literal_eval(match.group(1))
            found.setdefault(value, set()).add(str(path.relative_to(ROOT)))
    return found


def test_language_switch_and_fallback() -> None:
    try:
        assert language() == "zh"
        assert tr("启动全部") == "启动全部"

        set_language("en")
        assert language() == "en"
        assert tr("启动全部") == "Start all"
        assert tr("不存在的文案") == "不存在的文案"       # falls back to source
        assert tr("已等待 {n}s", n=3) == "已等待 3s"      # format still applied

        set_language("nope")
        assert language() == "zh"                        # unknown -> default
    finally:
        set_language("zh")


def test_available_languages() -> None:
    codes = [code for code, _label in available_languages()]
    assert codes == ["zh", "en"]


def test_language_setting_persists_and_normalises(tmp_path, monkeypatch) -> None:
    from portpulse.core.app_settings import AppSettings

    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "home"))
    (tmp_path / "home" / "config").mkdir(parents=True)

    settings = AppSettings(language="en", theme="light")
    settings.save()
    reloaded = AppSettings.load()
    assert reloaded.language == "en"
    assert reloaded.theme == "light"

    reloaded.language = "fr"          # unknown language must fall back
    reloaded.normalise()
    assert reloaded.language == "zh"


def test_every_tr_string_has_an_english_entry() -> None:
    """No half-translated screens: every tr() literal must be in the catalogue."""
    missing: list[str] = []
    for value, files in sorted(_source_strings().items()):
        if value not in i18n.EN:
            missing.append(f"{value!r}  ({', '.join(sorted(files))})")
    assert not missing, "missing EN translations:\n" + "\n".join(missing)


def test_english_entries_are_actually_english() -> None:
    """Guard against copy-paste: translated values must differ from the source."""
    unchanged = [key for key, value in i18n.EN.items() if key == value and re.search(r"[\u4e00-\u9fff]", key)]
    assert not unchanged, f"untranslated EN entries: {unchanged}"
