"""Headless UI smoke tests (QT_QPA_PLATFORM=offscreen).

These validate that the Qt shell wires up correctly and that the ``QProcess``
launcher really starts services and streams logs - the exact integration that
Phase 2 adds on top of the engine tests.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from helpers import free_port, wait_until, wait_until_with_events  # noqa: E402

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([sys.executable])
    yield app


@pytest.fixture()
def ui_env(tmp_path, monkeypatch, qt_app):
    """Build a real window wired to a real engine, with a demo project."""
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir(parents=True, exist_ok=True)

    from portpulse.core.app_settings import AppSettings
    from portpulse.core.process_engine import ProcessEngine
    from portpulse.core.storage import ProjectStore, RuntimeRegistry
    from portpulse.models.project import ProjectConfig
    from portpulse.ui.controller import Controller
    from portpulse.ui.main_window import MainWindow, aggregate_status
    from portpulse.ui.qprocess_launcher import QProcessLauncher
    from portpulse.ui.theme import apply_theme

    app = qt_app
    palette = apply_theme(app, "dark")
    root = tmp_path / "ws"
    (root / "backend").mkdir(parents=True)
    port = free_port()
    project = ProjectConfig.from_dict(
        {
            "name": "ui_demo",
            "root_dir": str(root),
            "services": [
                {
                    "name": "backend",
                    "type": "python",
                    "cwd": str(root / "backend"),
                    "command": _hold_command(port),
                    "port": port,
                }
            ],
        }
    )
    store = ProjectStore(tmp_path / "home" / "projects.json")
    store.save([project])
    registry = RuntimeRegistry(tmp_path / "home" / "runtime.json")

    launcher = QProcessLauncher(app)
    engine = ProcessEngine(
        store,
        registry,
        launcher=launcher,
        check_interval=3600,
        gitignore_mode="append",
    )
    controller = Controller(engine, app)
    settings = AppSettings.load(tmp_path / "home" / "settings.json")
    window = MainWindow(controller, palette, settings)
    window.load_projects()
    window.show()

    yield {
        "window": window,
        "engine": engine,
        "controller": controller,
        "launcher": launcher,
        "project": project,
        "port": port,
        "aggregate_status": aggregate_status,
        "app": app,
    }

    controller.shutdown(stop_all=True)
    launcher.shutdown()
    window.close()
    app.processEvents()


def _hold_command(port: int) -> str:
    import sys as _sys

    fixtures = Path(__file__).resolve().parent / "fixtures"
    return f'"{_sys.executable}" "{fixtures / "hold_port.py"}" --port {port} --mode child'


# --------------------------------------------------------------------------- #
# construction / wiring
# --------------------------------------------------------------------------- #
def test_window_builds_with_all_pages(ui_env) -> None:
    window = ui_env["window"]
    assert window.windowTitle().startswith("PortPulse")
    assert window.stack.count() == 3
    assert window.nav._items, "workspace list should contain the demo project"
    assert window.project_page.project is not None
    assert window.project_page.project.name == "ui_demo"
    # regression: the tray icon must be shown, otherwise Windows shows nothing
    assert window.tray.visible()


def test_theme_toggle_restyles(ui_env) -> None:
    window = ui_env["window"]
    window._apply_theme("light")
    assert window.settings.theme == "light"
    assert window.palette.mode == "light"
    window._apply_theme("dark")
    assert window.palette.mode == "dark"


def test_settings_page_and_agents_md_are_generic(ui_env) -> None:
    from portpulse.core.agents_md import build_agents_md

    text = build_agents_md()
    assert ".dev-runtime.json" in text
    assert "runtime/runtime.json" in text
    assert "不要猜测端口" in text
    # no machine specific / personal paths in the snippet
    # no real user profile path may leak - only the <user> placeholder
    import re as _re

    assert _re.search(r"C:/Users/(?!<user>)[A-Za-z0-9_.\-]+", text) is None
    assert _re.search(r"[A-Za-z]:/Users/[^<]", text) is None
    assert "<user>" in text

    page = ui_env["window"].settings_page
    assert page.combo_theme.count() == 2
    assert page.combo_language.count() == 2            # 中文 / English
    assert page.combo_language.currentData() == "zh"
    assert page.switch_tray.isChecked() is True
    assert page.input_scan_start.int_value() == 3000


def test_number_stepper_and_port_dialog(ui_env) -> None:
    """Stock spinbox arrows are gone; the stepper + quick port dialog work."""
    from portpulse.ui.dialogs.port_dialog import PortEditDialog
    from portpulse.ui.widgets.number_input import NumberInput

    palette = ui_env["window"].palette
    stepper = NumberInput(palette=palette, minimum=1, maximum=65535, width=160)
    stepper.set_value(8000)
    assert stepper.int_value() == 8000
    stepper.step_by(1)
    assert stepper.int_value() == 8001
    stepper.set_value(99999)
    assert stepper.int_value() == 65535  # clamped
    stepper.set_value(8000)
    stepper.edit.setText("8123")
    stepper._commit()
    assert stepper.int_value() == 8123

    service = ui_env["project"].services[0]
    dialog = PortEditDialog(palette, service, conflict=True, parent=ui_env["window"])
    assert dialog.chk_restart.isChecked() is True
    dialog.input_port.set_value(47999)
    dialog._save()
    assert dialog.result_port == 47999
    assert dialog.restart_after is True
    dialog.deleteLater()


def test_log_console_tabs_switch_services(qt_app) -> None:
    from portpulse.core.log_buffer import LogLine
    from portpulse.ui.theme import apply_theme
    from portpulse.ui.widgets.log_console import LogConsole

    palette = apply_theme(qt_app, "dark")
    console = LogConsole(palette)  # standalone: no engine wiring
    console.set_services([("s1", "backend"), ("s2", "frontend")])
    assert console.tabs.count() == 3  # 全部 + 2 services
    assert console.tabs.tabData(0) == ""

    console.set_lines([("s1", LogLine("stdout", "hello backend", 1.0)),
                       ("s2", LogLine("stdout", "hello frontend", 2.0))])
    console.focus_service("s2")
    assert console._visible_service == "s2"
    text = console.console.toPlainText()
    assert "hello frontend" in text
    assert "hello backend" not in text  # filtered by tab

    console.focus_service("")
    assert "hello backend" in console.console.toPlainText()
    console.deleteLater()


def test_flow_grid_keeps_rows_equal_height(qt_app) -> None:
    from PySide6.QtWidgets import QWidget

    from portpulse.ui.theme import apply_theme
    from portpulse.ui.widgets.flow_layout import FlowContainer, FlowLayout

    palette = apply_theme(qt_app, "dark")
    container = FlowContainer()
    layout = FlowLayout(container, spacing=10)
    container.setLayout(layout)

    short = QWidget()
    short.setMinimumSize(200, 80)
    tall = QWidget()
    tall.setMinimumSize(200, 180)
    layout.addWidget(short)
    layout.addWidget(tall)

    container.resize(500, 400)
    container.show()
    qt_app.processEvents()

    # same row -> same height (the tall one wins)
    assert short.height() == tall.height() == 180
    assert container.heightForWidth(500) >= 180


def test_log_console_copy_button_copies_visible_lines(qt_app) -> None:
    from portpulse.core.log_buffer import LogLine
    from portpulse.ui.theme import apply_theme
    from portpulse.ui.widgets.log_console import LogConsole

    palette = apply_theme(qt_app, "dark")
    console = LogConsole(palette)
    console.set_services([("s1", "backend"), ("s2", "frontend")])
    console.set_lines([
        ("s1", LogLine("stdout", "line one", 1.0)),
        ("s1", LogLine("stderr", "line two", 2.0)),
        ("s2", LogLine("stdout", "other service", 3.0)),
    ])

    copied: list[int] = []
    console.copied.connect(copied.append)

    console.focus_service("s1")
    console._on_copy()
    assert copied == [2]
    text = qt_app.clipboard().text()
    assert "line one" in text and "line two" in text
    assert "other service" not in text  # other tab excluded

    console._filter = "two"
    console._on_copy()
    assert copied[-1] == 1
    console.deleteLater()


def test_tray_menu_is_self_painted_and_shell_triggered(ui_env) -> None:
    """Windhawk can black out native menus and eat our signals.

    The menu must therefore be (a) registered via ``setContextMenu`` so the
    shell opens it, and (b) painted by QPainter only.
    """
    from PySide6.QtCore import Qt as QtConstants

    from portpulse.ui.widgets.tray_menu import TrayMenu

    window = ui_env["window"]
    tray = window.tray
    assert isinstance(tray.menu, TrayMenu)
    assert tray.tray.contextMenu() is tray.menu          # shell driven popup
    assert tray.menu.windowFlags() & QtConstants.WindowType.Popup

    fired: list[str] = []
    tray.menu.actionTriggered.connect(fired.append)
    tray.menu.rebuild([("p1", "demo", 1)])
    labels = [action.text() for action in tray.menu.actions()]
    assert any("demo" in text for text in labels)
    assert labels[0].startswith("打开主窗口")            # guaranteed way in

    tray.menu._trigger("project:p1")
    assert fired == ["project:p1"]
    tray.menu._trigger("stop_all")
    assert fired[-1] == "stop_all"   # never trigger "quit" in tests: it os._exit()s

    # fallback path: any caller can open the menu even if right click is
    # swallowed by shell hooks
    tray.open_menu()
    ui_env["app"].processEvents()
    assert tray.menu.isVisible() is True
    assert tray.menu.width() > 0
    tray.menu.hide()


def test_log_console_collapse_toggles_back(qt_app) -> None:
    """Regression: one click used to collapse the log panel with no way back."""
    from portpulse.ui.theme import apply_theme
    from portpulse.ui.widgets.log_console import LogConsole

    palette = apply_theme(qt_app, "dark")
    console = LogConsole(palette)
    console.set_services([("s1", "backend")])
    console.show()
    qt_app.processEvents()

    assert console.collapsed is False
    assert console.console.isVisible() is True

    console.toggle_collapsed()          # first click -> collapse
    qt_app.processEvents()
    assert console.collapsed is True
    assert console.console.isVisible() is False
    assert console.btn_collapse.isVisible() is True   # the way back stays
    assert console.btn_collapse._icon_name == "chevron_down"
    assert "已收起" in console.lbl_title.text()

    console.toggle_collapsed()          # second click -> expand again
    qt_app.processEvents()
    assert console.collapsed is False
    assert console.console.isVisible() is True
    assert console.btn_collapse._icon_name == "chevron_up"
    console.deleteLater()


def test_log_copy_copies_visible_view(qt_app) -> None:
    """One click copies the current tab + filter as plain text."""
    from portpulse.core.log_buffer import LogLine
    from portpulse.ui.theme import apply_theme
    from portpulse.ui.widgets.log_console import LogConsole

    palette = apply_theme(qt_app, "dark")
    console = LogConsole(palette)
    console.set_services([("s1", "backend"), ("s2", "frontend")])
    console.set_lines([
        ("s1", LogLine("stdout", "line one", 1.0)),
        ("s2", LogLine("stdout", "line two", 2.0)),
    ])

    copied: list[str] = []
    console.copyRequested.connect(copied.append)

    console.focus_service("s2")
    console._on_copy()
    assert copied and copied[-1] == "line two"

    console.focus_service("")          # 全部 tab -> prefixed with service name
    console._on_copy()
    assert "[backend] line one" in copied[-1]
    assert "[frontend] line two" in copied[-1]
    console.deleteLater()


def test_settings_page_has_force_quit(ui_env) -> None:
    window = ui_env["window"]
    page = window.settings_page
    # do not open the modal confirmation dialog during tests
    try:
        page.forceQuitRequested.disconnect(window._confirm_force_quit)
    except (RuntimeError, TypeError):
        pass

    fired: list[bool] = []
    page.forceQuitRequested.connect(lambda: fired.append(True))
    buttons = [b for b in page.findChildren(object) if hasattr(b, "text")]
    assert any("强行退出" in b.text() for b in buttons), "force quit button missing"
    for b in buttons:
        if "强行退出" in b.text():
            b.click()
            break
    assert fired == [True]


def test_toast_feedback_shows_and_cleans_up(ui_env) -> None:
    """``Toast.notify`` must not shadow ``QWidget.show`` (regression)."""
    from portpulse.ui.widgets.toast import Toast

    window = ui_env["window"]
    app = ui_env["app"]
    window.notify("服务已启动", "success")
    app.processEvents()
    assert Toast._live, "toast should be visible"
    for toast in list(Toast._live):
        toast._destroy()
    app.processEvents()
    assert not Toast._live


def test_about_dialog_opens(ui_env) -> None:
    from PySide6.QtWidgets import QLabel

    from portpulse.ui.dialogs.about_dialog import (
        AUTHOR_EMAIL,
        AUTHOR_GITHUB,
        AUTHOR_NAME,
        AboutDialog,
        _diagnostics,
    )

    window = ui_env["window"]
    dialog = AboutDialog(window.palette, window)
    assert dialog.windowTitle().startswith("关于")
    text = _diagnostics()
    assert "PortPulse" in text
    assert "config" in text
    # author identity is presented (and paths stay out of the layout labels)
    assert AUTHOR_NAME == "Vixent"
    assert AUTHOR_GITHUB == "VinerJason"
    assert AUTHOR_EMAIL == "vinerjason@qq.com"
    labels = [w.text() for w in dialog.findChildren(QLabel)]
    joined = "\n".join(labels)
    assert "VinerJason" in joined
    assert "vinerjason@qq.com" in joined
    dialog.deleteLater()


# --------------------------------------------------------------------------- #
# QProcess integration
# --------------------------------------------------------------------------- #
def test_qprocess_launcher_starts_service_and_streams_logs(ui_env) -> None:
    import re

    import psutil

    from portpulse.core.port_utils import find_listeners

    window = ui_env["window"]
    engine = ui_env["engine"]
    project = ui_env["project"]
    service = project.services[0]

    result: dict[str, object] = {}

    def _done(runtime) -> None:
        result["runtime"] = runtime

    window.controller.start_service(project.id, service.id, on_done=_done)
    assert wait_until_with_events(
        ui_env["app"], lambda: "runtime" in result, timeout=30
    ), "start never finished"

    runtime = result["runtime"]
    assert runtime.status.value == "running"
    assert runtime.pid is not None
    # regression: a 0 root pid silently disables tree kills + the job object
    assert runtime.root_pid and runtime.root_pid > 0
    assert psutil.pid_exists(runtime.root_pid)

    # logs arrive through the on_log signal chain
    assert wait_until(
        lambda: any("READY" in line.text for line in engine.logs(project.id, service.id)), timeout=15
    )

    # npm-style wrapper: the real port owner is a child process
    logs = "\n".join(line.text for line in engine.logs(project.id, service.id))
    match = re.search(r"child=(\d+)", logs)
    assert match, f"child pid not reported: {logs}"
    child_pid = int(match.group(1))

    # card reflects the runtime
    card = window.project_page._cards[service.id]
    assert "PORT" in card.port_badge.text()

    # stop again and verify the whole tree is gone and the port released
    stopped: dict[str, object] = {}
    window.controller.stop_service(project.id, service.id, on_done=lambda r: stopped.setdefault("r", r))
    assert wait_until_with_events(ui_env["app"], lambda: "r" in stopped, timeout=30)
    assert stopped["r"].runtime.status.value == "stopped"
    assert wait_until(lambda: not psutil.pid_exists(child_pid), timeout=5), "child survived the stop"
    assert wait_until(lambda: find_listeners(service.port) == [], timeout=5), "port still bound"


def test_aggregate_status_mapping(ui_env) -> None:
    from portpulse.models.runtime import ServiceRuntime, ServiceStatus

    def _rt(status):
        return ServiceRuntime(
            name="s", type="python", port=1, cwd="c", entry="e", status=status
        )

    aggregate = ui_env["aggregate_status"]
    assert aggregate([]) == "stopped"
    assert aggregate([_rt(ServiceStatus.RUNNING)]) == "running"
    assert aggregate([_rt(ServiceStatus.RUNNING), _rt(ServiceStatus.STOPPED)]) == "partial"
    assert aggregate([_rt(ServiceStatus.ERROR), _rt(ServiceStatus.STOPPED)]) == "error"


def test_ghost_page_and_settings_page_switch(ui_env) -> None:
    window = ui_env["window"]
    window.nav.ghostPortsRequested.emit()
    assert window.stack.currentWidget() is window.ghost_page
    window.nav.settingsRequested.emit()
    assert window.stack.currentWidget() is window.settings_page
    window.select_project(ui_env["project"].id)
    assert window.stack.currentWidget() is window.project_page


def test_project_dialog_round_trip(ui_env) -> None:
    from portpulse.ui.dialogs.project_dialog import ProjectDialog

    window = ui_env["window"]
    dialog = ProjectDialog(window.palette, ui_env["project"], window)
    assert dialog.edit_name.text() == "ui_demo"
    assert dialog.list_services.count() == 1
    dialog.edit_name.setText("ui_demo_renamed")
    dialog._save()
    assert dialog.result_project is not None
    assert dialog.result_project.name == "ui_demo_renamed"
    dialog.deleteLater()


def test_ghost_port_scanner_finds_and_kills(ui_env) -> None:
    """Phase 3: scan -> table -> one-click kill on a real LISTEN process."""
    import subprocess

    from portpulse.core.port_utils import find_listeners

    window = ui_env["window"]
    fixtures = Path(__file__).resolve().parent / "fixtures"
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, str(fixtures / "hold_port.py"), "--port", str(port), "--mode", "self"]
    )
    try:
        assert wait_until(lambda: bool(find_listeners(port)), timeout=15)

        scanned: dict[str, object] = {}
        window.controller.ghost_ports(port, port, on_done=lambda items: scanned.setdefault("i", items))
        assert wait_until_with_events(ui_env["app"], lambda: "i" in scanned, timeout=15)
        assert [item.port for item in scanned["i"]] == [port]
        window.ghost_page.set_results(list(scanned["i"]))
        assert window.ghost_page.table.rowCount() == 1

        killed: dict[str, object] = {}
        window.controller.kill_port(port, on_done=lambda pids: killed.setdefault("p", pids))
        assert wait_until_with_events(ui_env["app"], lambda: "p" in killed, timeout=15)
        assert killed["p"], "kill_port reported no killed pid"
        assert wait_until(lambda: find_listeners(port) == [], timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)


def test_app_entrypoint_builds_and_tears_down(tmp_path, monkeypatch, qt_app) -> None:
    """``portpulse.app.build_app`` wires engine + QProcess launcher + window."""
    monkeypatch.setenv("PORTPULSE_HOME", str(tmp_path / "home"))
    home = tmp_path / "home"
    (home / "config").mkdir(parents=True, exist_ok=True)
    # no network fonts in tests: they would still download at teardown
    (home / "config" / "settings.json").write_text(
        '{"use_webfonts": false, "theme": "dark"}', encoding="utf-8"
    )

    from portpulse.app import build_app

    app, window, controller, engine, launcher = build_app(["portpulse"])
    assert app is qt_app
    assert window.stack.count() == 3
    assert controller.engine is engine
    assert engine.launcher is launcher
    assert window.settings.use_webfonts is False
    window.load_projects()
    window.show()
    app.processEvents()
    controller.shutdown(stop_all=True)
    launcher.shutdown()
    window.close()
    app.processEvents()
