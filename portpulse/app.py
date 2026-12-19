"""Desktop application entry point (PySide6).

Builds the engine with the ``QProcess`` launcher, wires the controller and
shows the main window. ``portpulse --version`` prints the version.

Start-up is instant: only cached fonts are registered; the font bundle is
downloaded in the background on first run (see ``ui.font_loader``).
"""

from __future__ import annotations

import sys

from portpulse import APP_NAME, __version__

__all__ = ["build_app", "main"]


def build_app(argv: list[str] | None = None):
    """Create the Qt application + main window (used by tests too)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from portpulse.core.app_settings import AppSettings
    from portpulse.core.paths import PortPulsePaths
    from portpulse.core.process_engine import ProcessEngine
    from portpulse.core.storage import ProjectStore, RuntimeRegistry
    from portpulse.i18n import set_language
    from portpulse.ui.controller import Controller
    from portpulse.ui.font_loader import register_cached
    from portpulse.ui.main_window import MainWindow
    from portpulse.ui.qprocess_launcher import QProcessLauncher
    from portpulse.ui.theme import apply_theme, set_font_chains

    app = QApplication.instance() or QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setAttribute(Qt.ApplicationAttribute.AA_DontShowIconsInMenus, False)

    PortPulsePaths().bootstrap()  # ~/.portpulse/{config,runtime,fonts,logs}
    settings = AppSettings.load()
    set_language(settings.language)

    fonts = register_cached()
    set_font_chains(fonts.sans, fonts.mono)
    palette = apply_theme(app, settings.theme, font_size=settings.font_size)

    launcher = QProcessLauncher(app)
    engine = ProcessEngine(
        ProjectStore(),
        RuntimeRegistry(),
        launcher=launcher,
        check_interval=settings.check_interval,
        start_timeout=settings.start_timeout,
        gitignore_mode=settings.gitignore_mode,
    )
    controller = Controller(engine, app)
    window = MainWindow(controller, palette, settings, fonts=fonts)

    # first run: fetch the font bundle in the background
    if settings.use_webfonts and not fonts.uses_webfonts:
        window._download_fonts(force=False)
    return app, window, controller, engine, launcher


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:]) if argv is None else list(argv)
    if args and args[0] in {"--version", "-V"}:
        print(f"{APP_NAME} {__version__}")
        return 0

    app, window, controller, engine, launcher = build_app(argv)
    window.load_projects()
    window.show()
    engine.start_watchdog()
    try:
        return int(app.exec())
    finally:
        launcher.shutdown()
        engine.shutdown()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
