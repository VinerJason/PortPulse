"""Main window: sidebar navigation + Bento workspace + log console + tray."""

from __future__ import annotations

from portpulse.i18n import tr

import os
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QStatusBar,
    QWidget,
)

from portpulse.core.app_settings import AppSettings
from portpulse.core.diagnose import diagnose
from portpulse.core.log_buffer import LogLine
from portpulse.models.project import ProjectConfig
from portpulse.models.runtime import ServiceRuntime, ServiceStatus
from portpulse.ui.controller import Controller
from portpulse.ui.dialogs.about_dialog import AboutDialog
from portpulse.ui.dialogs.import_wizard import ImportWizardDialog
from portpulse.ui.dialogs.port_dialog import PortEditDialog
from portpulse.ui.dialogs.project_dialog import ProjectDialog
from portpulse.ui.font_loader import FontBundle, load_fonts, register_cached
from portpulse.ui.pages.ghost_ports_page import GhostPortsPage
from portpulse.ui.pages.project_page import ProjectPage
from portpulse.ui.pages.settings_page import SettingsPage
from portpulse.ui.theme import Palette, apply_theme, base_font, set_font_chains
from portpulse.ui.tray import TrayController
from portpulse.ui.widgets.nav_panel import NavPanel
from portpulse.ui.widgets.toast import Toast

__all__ = ["MainWindow", "aggregate_status"]


def aggregate_status(runtimes: list[ServiceRuntime]) -> str:
    """Overall status of one workspace for the sidebar dot."""
    if not runtimes:
        return "stopped"
    active = [r for r in runtimes if r.status.is_active]
    errors = [r for r in runtimes if r.status is ServiceStatus.ERROR]
    if errors and not active:
        return "error"
    if len(active) == len(runtimes) and not errors:
        return "running"
    if active:
        return "partial"
    return "stopped"


class MainWindow(QMainWindow):
    themeChanged = Signal(str)

    def __init__(
        self,
        controller: Controller,
        palette: Palette,
        settings: AppSettings,
        fonts: FontBundle | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.palette = palette
        self.settings = settings
        self.fonts = fonts or register_cached()
        self.current_project_id: str | None = None
        self._log_items: list[tuple[str, LogLine]] = []
        self._quitting = False

        self.setWindowTitle(tr("PortPulse — 本地多项目进程与端口管理器"))
        self.resize(settings.window_width, settings.window_height)
        self.setMinimumSize(1120, 760)

        self.nav = NavPanel(palette, self)
        self.stack = QStackedWidget(self)
        self.project_page = ProjectPage(palette, self.stack)
        self.ghost_page = GhostPortsPage(palette, self.stack)
        self.settings_page = SettingsPage(settings, palette, self.stack)
        self.stack.addWidget(self.project_page)
        self.stack.addWidget(self.ghost_page)
        self.stack.addWidget(self.settings_page)

        central = QWidget(self)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.nav)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.setStatusBar(QStatusBar(self))
        self.statusBar().setVisible(False)  # toast carries the feedback

        self.tray = TrayController(palette, self)
        self.tray.show()  # <- without this Windows never shows the icon

        self.settings_page.set_font_status(self.fonts.note or tr("系统字体"))
        self._wire()
        self._start_timers()

    # ================================================================== #
    # wiring
    # ================================================================== #
    def _wire(self) -> None:
        nav = self.nav
        nav.projectSelected.connect(self.select_project)
        nav.importRequested.connect(self._import_project_wizard)
        nav.ghostPortsRequested.connect(
            lambda: (self.stack.setCurrentWidget(self.ghost_page), self._scan_ghosts())
        )
        nav.settingsRequested.connect(lambda: self.stack.setCurrentWidget(self.settings_page))

        page = self.project_page
        page.startAllRequested.connect(self.controller.start_all)
        page.stopAllRequested.connect(self.controller.stop_all)
        page.startServiceRequested.connect(self.controller.start_service)
        page.stopServiceRequested.connect(self.controller.stop_service)
        page.restartServiceRequested.connect(self.controller.restart_service)
        page.killServiceRequested.connect(self.controller.force_kill)
        page.openBrowserRequested.connect(self._open_browser)
        page.editProjectRequested.connect(lambda pid: self._edit_project())
        page.addServiceRequested.connect(lambda pid: self._edit_project())
        page.importRequested.connect(self._import_project_wizard)
        page.portEditRequested.connect(self._edit_port)
        page.copyTextRequested.connect(lambda text: self.notify(tr("已复制：{text}", text=text)))
        page.log_console.clearRequested.connect(self._clear_logs)
        page.log_console.serviceSelected.connect(lambda sid: self._reload_logs())
        page.log_console.copied.connect(lambda n: self.notify(tr("已复制 {n} 行日志", n=n), "success"))

        self.ghost_page.scanRequested.connect(self.controller.ghost_ports)
        self.ghost_page.killRequested.connect(self._kill_ghost)

        settings_page = self.settings_page
        settings_page.themeChanged.connect(self._apply_theme)
        settings_page.languageChanged.connect(self._on_language_changed)
        settings_page.fontSizeChanged.connect(self._apply_font_size)
        settings_page.fontsChanged.connect(self._reload_fonts)
        settings_page.fontDownloadRequested.connect(self._download_fonts)
        settings_page.importRequested.connect(self._import_projects)
        settings_page.exportRequested.connect(self._export_projects)
        settings_page.aboutRequested.connect(self._show_about)
        settings_page.forceQuitRequested.connect(self._confirm_force_quit)
        settings_page.changed.connect(self._sync_engine_settings)

        ctrl = self.controller
        ctrl.log_line.connect(self._on_log_line)
        ctrl.service_updated.connect(self._on_service_updated)
        ctrl.project_updated.connect(lambda pid: self._refresh_projects_view())
        ctrl.task_done.connect(self._on_task_done)
        ctrl.task_failed.connect(self._on_task_failed)
        ctrl.task_started.connect(self._on_task_started)

        self.tray.showRequested.connect(self._show_from_tray)
        self.tray.stopAllRequested.connect(self._stop_all_from_tray)
        self.tray.quitRequested.connect(self._quit_from_tray)
        self.tray.projectSelected.connect(self._show_project_from_tray)

    def _start_timers(self) -> None:
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(1000)
        self.refresh_timer.timeout.connect(self._refresh_projects_view)
        self.refresh_timer.start()

    # ================================================================== #
    # feedback
    # ================================================================== #
    def notify(self, message: str, kind: str = "info") -> None:
        Toast.notify(self, message, self.palette, kind=kind)

    # ================================================================== #
    # projects
    # ================================================================== #
    def load_projects(self) -> list[ProjectConfig]:
        projects = self.controller.refresh_projects()
        self.nav.set_projects(projects)
        if projects and self.current_project_id is None:
            self.select_project(projects[0].id)
        elif self.current_project_id:
            self._refresh_projects_view()
        self._refresh_tray()
        return projects

    def select_project(self, project_id: str) -> None:
        self.current_project_id = project_id
        self.nav.set_active(project_id)
        self.stack.setCurrentWidget(self.project_page)
        self._refresh_projects_view()
        self._reload_logs()

    def _refresh_projects_view(self) -> None:
        projects = self.controller.engine.store.projects
        self.nav.set_projects(projects)
        for project in projects:
            runtimes = self.controller.engine.runtimes(project.id)
            running = len([r for r in runtimes if r.status.is_active])
            self.nav.set_project_state(
                project.id, aggregate_status(runtimes), running, len(runtimes)
            )
        project = self._current_project()
        if project is None:
            self._refresh_tray()
            return
        runtimes = {r.name: r for r in self.controller.engine.runtimes(project.id)}
        by_id = {
            svc.id: runtimes[svc.name]
            for svc in project.services
            if svc.name in runtimes
        }
        self.project_page.set_project(project, by_id)
        self._refresh_tray()

    def _current_project(self) -> ProjectConfig | None:
        if not self.current_project_id:
            return None
        try:
            return self.controller.engine.store.get(self.current_project_id)
        except Exception:  # noqa: BLE001 - project may have been removed
            return None

    def _reload_logs(self) -> None:
        """Pull the ring buffers of the current project into the console."""
        project = self._current_project()
        if project is None:
            return
        engine = self.controller.engine
        items: list[tuple[str, LogLine]] = []
        for service in project.services:
            for line in engine.logs(project.id, service.id):
                items.append((service.id, line))
        items.sort(key=lambda item: item[1].time)
        self._log_items = items[-1500:]
        self.project_page.logs.set_lines(self._log_items)

    def _refresh_tray(self) -> None:
        engine = self.controller.engine
        entries: list[tuple[str, str, int]] = []
        for project in engine.store.projects:
            runtimes = engine.runtimes(project.id)
            running = len([r for r in runtimes if r.status.is_active])
            if running:
                entries.append((project.id, project.name, running))
        self.tray.set_running_projects(entries)
        self.tray.set_status("running" if entries else "stopped")

    # ================================================================== #
    # engine feedback
    # ================================================================== #
    def _on_log_line(self, project_id: str, service_id: str, stream: str, text: str) -> None:
        if project_id != self.current_project_id:
            return
        line = LogLine(stream, text.rstrip("\n"), time.time())
        self._log_items.append((service_id, line))
        self.project_page.logs.append_line(line, service_id)

    def _on_service_updated(self, project_id: str, service_id: str) -> None:
        if project_id != self.current_project_id:
            return
        try:
            runtime = self.controller.engine.runtime(project_id, service_id)
        except Exception:  # noqa: BLE001
            return
        self.project_page.update_runtime(service_id, runtime)

    def _on_task_started(self, op: str, project_id: str, service_id: str) -> None:
        labels = {
            "start": tr("正在启动服务…"),
            "stop": tr("正在停止服务…"),
            "restart": tr("正在重启服务…"),
            "kill": tr("正在强制查杀…"),
            "start_all": tr("正在启动全部服务…"),
            "stop_all": tr("正在停止全部服务…"),
            "scan": tr("正在扫描端口…"),
            "kill_port": tr("正在查杀端口进程…"),
            "fonts": tr("正在下载字体…"),
        }
        self.statusBar().showMessage(labels.get(op, tr("正在执行 {op}…", op=op)))

    def _on_task_done(self, op: str, project_id: str, service_id: str, result) -> None:
        messages = {
            "start": tr("服务已启动"),
            "stop": tr("服务已停止"),
            "restart": tr("服务已重启"),
            "kill": tr("已完成强杀"),
            "start_all": tr("全部服务已启动"),
            "stop_all": tr("全部服务已停止"),
        }
        if op in messages:
            self.notify(messages[op], "success")
        if project_id == self.current_project_id and op in {"start", "stop", "restart", "kill"}:
            self._reload_logs()
        self._refresh_projects_view()

    def _on_task_failed(self, op: str, project_id: str, service_id: str, message: str) -> None:
        self.notify(message, "error")
        if op in {"start", "stop", "kill", "start_all", "stop_all"}:
            self.tray.show_message("PortPulse", message)
        self._refresh_projects_view()
        if op in {"start", "restart", "start_all"}:
            self._offer_conflict_fix(project_id, service_id)

    def _offer_conflict_fix(self, project_id: str, service_id: str) -> None:
        """Port busy? Offer the one click port change instead of only an error."""
        if not service_id:
            return
        engine = self.controller.engine
        try:
            project = engine.store.get(project_id)
            service = project.service(service_id)
            log_text = "\n".join(line.text for line in engine.logs(project_id, service_id))
        except Exception:  # noqa: BLE001
            return
        diagnosis = diagnose(log_text, command=service.command)
        if diagnosis is not None and diagnosis.action == "change_port":
            self._edit_port(project_id, service_id, conflict=True)

    def _clear_logs(self, service_id: str) -> None:
        engine = self.controller.engine
        project = self._current_project()
        if project is None:
            return
        targets = [service_id] if service_id else [svc.id for svc in project.services]
        for sid in targets:
            engine.clear_logs(project.id, sid)
        self._log_items = []
        self.project_page.logs.clear_view()

    # ================================================================== #
    # project actions
    # ================================================================== #
    def _open_browser(self, project_id: str, service_id: str) -> None:
        try:
            runtime = self.controller.engine.runtime(project_id, service_id)
        except Exception:  # noqa: BLE001
            return
        url = runtime.snapshot().get("url")
        if url:
            QDesktopServices.openUrl(QUrl(str(url)))

    def _import_project_wizard(self) -> None:
        dialog = ImportWizardDialog(self.palette, self)
        if dialog.exec() and dialog.result_project is not None:
            self._store_project(dialog.result_project, created=True)

    def _edit_project(self) -> None:
        project = self._current_project()
        dialog = ProjectDialog(self.palette, project, self)
        if dialog.exec() and dialog.result_project is not None:
            self._store_project(dialog.result_project, created=project is None)

    def _edit_port(self, project_id: str, service_id: str, *, conflict: bool = False) -> None:
        """Quick port change - also used to resolve port conflicts in one click."""
        engine = self.controller.engine
        try:
            project = engine.store.get(project_id)
            service = project.service(service_id)
        except Exception:  # noqa: BLE001
            return

        dialog = PortEditDialog(self.palette, service, conflict=conflict, parent=self)
        if not dialog.exec() or dialog.result_port is None:
            return
        if dialog.result_port == service.port:
            return

        service.port = int(dialog.result_port)
        try:
            engine.store.update(project)
            engine.register_project(project)
        except Exception as exc:  # noqa: BLE001
            self.notify(tr("端口修改失败：{exc}", exc=exc), "error")
            return
        self._refresh_projects_view()
        self.notify(tr("{name} 端口已改为 {port}", name=service.name, port=service.port), "success")
        if dialog.restart_after:
            self.controller.restart_service(project.id, service.id)

    def _store_project(self, project: ProjectConfig, *, created: bool) -> None:
        store = self.controller.engine.store
        try:
            if created:
                store.add(project)
            else:
                store.update(project)
            self.controller.engine.register_project(project)
        except Exception as exc:  # noqa: BLE001
            self.notify(tr("保存失败：{exc}", exc=exc), "error")
            return
        self.current_project_id = project.id
        self.load_projects()
        self.notify(tr("项目「{name}」已保存", name=project.name), "success")

    def _scan_ghosts(self) -> None:
        self.ghost_page.set_busy(True)
        self.controller.ghost_ports(
            self.settings.port_scan_start,
            self.settings.port_scan_end,
            on_done=self._on_ghosts_scanned,
        )

    def _on_ghosts_scanned(self, listeners) -> None:
        self.ghost_page.set_busy(False)
        self.ghost_page.set_results(list(listeners))
        self.notify(tr("扫描完成：{n} 个 LISTEN 进程", n=len(listeners)))

    def _kill_ghost(self, port: int) -> None:
        self.controller.kill_port(port, on_done=lambda killed: self._scan_ghosts())

    def _import_projects(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("导入项目配置"), "", tr("JSON 文件 (*.json)"))
        if not path:
            return
        try:
            merged = self.controller.engine.store.import_from(Path(path), mode="merge")
        except Exception as exc:  # noqa: BLE001
            self.notify(tr("导入失败：{exc}", exc=exc), "error")
            return
        for project in merged:
            self.controller.engine.register_project(project)
        self.load_projects()
        self.notify(tr("已导入，共 {n} 个项目", n=len(merged)), "success")

    def _export_projects(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, tr("导出项目配置"), "portpulse-projects.json", tr("JSON 文件 (*.json)")
        )
        if not path:
            return
        try:
            written = self.controller.engine.store.export_to(Path(path))
        except Exception as exc:  # noqa: BLE001
            self.notify(tr("导出失败：{exc}", exc=exc), "error")
            return
        self.notify(tr("已导出到 {path}", path=written), "success")

    def _show_about(self) -> None:
        dialog = AboutDialog(self.palette, self)
        dialog.exec()

    # ================================================================== #
    # theme & fonts
    # ================================================================== #
    def _apply_theme(self, mode: str) -> None:
        app = QApplication.instance()
        if app is None:
            return
        palette = apply_theme(app, mode, font_size=self.settings.font_size)  # type: ignore[arg-type]
        self.palette = palette
        self.nav.set_palette(palette)
        self.project_page.set_palette(palette)
        self.ghost_page.set_palette(palette)
        self.settings_page.set_palette(palette)
        self.tray.set_palette(palette)
        self.settings.theme = mode
        self.settings.save()
        self.themeChanged.emit(mode)

    def _sync_engine_settings(self) -> None:
        """Push engine knobs (intervals, patience, gitignore policy) from settings."""
        engine = self.controller.engine
        engine.check_interval = float(self.settings.check_interval)
        engine.start_timeout = float(self.settings.start_timeout)
        engine.gitignore_mode = self.settings.gitignore_mode

    def _on_language_changed(self, _lang: str) -> None:
        """Most labels are built at startup, so the switch needs a restart."""
        self.notify(tr("界面语言已切换，重启应用后生效"), "success")

    def _apply_font_size(self, size: int) -> None:
        """Regenerate the whole stylesheet - QSS px values win over app font."""
        app = QApplication.instance()
        if app is None:
            return
        self.settings.font_size = int(size)
        self.settings.save()
        self._apply_theme(self.settings.theme)

    def _reload_fonts(self) -> None:
        if self.settings.use_webfonts:
            self._download_fonts()
            return
        self.fonts = register_cached()
        self._apply_font_bundle()

    def _download_fonts(self, force: bool = True) -> None:
        proxy = self.settings.font_proxy or None

        def _work():
            return load_fonts(proxy=proxy, timeout=90.0, force=force)

        self.controller.submit("fonts", _work, on_done=self._on_fonts_loaded)

    def _on_fonts_loaded(self, bundle: FontBundle) -> None:
        try:
            self.fonts = bundle
            self._apply_font_bundle()
        except RuntimeError:  # widgets already torn down
            pass

    def _apply_font_bundle(self) -> None:
        set_font_chains(self.fonts.sans, self.fonts.mono)
        self.settings_page.set_font_status(self.fonts.note or tr("系统字体"))
        self._apply_theme(self.settings.theme)
        self.notify(tr("字体：{note}", note=self.fonts.note), "success")

    # ================================================================== #
    # tray
    # ================================================================== #
    def _show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _show_project_from_tray(self, project_id: str) -> None:
        self.select_project(project_id)
        self._show_from_tray()

    def _stop_all_from_tray(self) -> None:
        engine = self.controller.engine
        for project in engine.store.projects:
            self.controller.stop_all(project.id)
        self.notify(tr("已请求停止全部服务"))

    def _quit_from_tray(self) -> None:
        self.force_quit()

    def _confirm_force_quit(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        answer = QMessageBox.question(
            self,
            tr("强行退出"),
            tr("将停止全部服务并立即结束 PortPulse 进程。\n用于界面无响应或托盘无法唤出时。确定继续吗？"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.force_quit()

    def force_quit(self) -> None:
        """Escape hatch: stop services with a hard budget, then exit now.

        ``os._exit`` skips interpreter teardown on purpose - the point is to
        get out even when Qt is wedged. Threads are stopped first so the hard
        exit does not catch them mid call.
        """
        self._quitting = True
        try:
            self.controller.shutdown(stop_all=True)
        except Exception:  # noqa: BLE001 - must exit regardless
            pass
        try:
            shutdown_launcher = getattr(self.controller.engine.launcher, "shutdown", None)
            if callable(shutdown_launcher):
                shutdown_launcher()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.tray.hide()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.15)  # let worker threads return to a safe point
        os._exit(0)

    # ================================================================== #
    # window lifecycle
    # ================================================================== #
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        if self.settings.close_to_tray and not self._quitting:
            self.hide()
            self.tray.show_message("PortPulse", tr("已最小化到系统托盘，服务继续运行"))
            event.ignore()
            return
        self._quitting = True
        self.settings.window_width = self.width()
        self.settings.window_height = self.height()
        self.settings.save()
        self.controller.shutdown(stop_all=True)
        self.tray.hide()
        event.accept()
