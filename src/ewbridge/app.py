from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from ewbridge.config.settings import load_settings
from ewbridge.db.migrations import migrate
from ewbridge.paths import ensure_app_dirs
from ewbridge.ui.main_window import MainWindow


def _load_stylesheet(app: QApplication) -> None:
    qss_path = Path(__file__).resolve().parent / "ui" / "styles" / "dark.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))


def _install_exception_hook() -> None:
    def handler(exc_type, exc_value, exc_tb):  # type: ignore[no-untyped-def]
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        print(details, file=sys.stderr)
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(None, "Unexpected Error", f"An unexpected error occurred:\n\n{exc_value}")
        # do not silently swallow

    sys.excepthook = handler


def main(argv: list[str] | None = None) -> int:
    ensure_app_dirs()
    settings = load_settings()
    db = settings.resolved_db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    migrate(db)

    app = QApplication(argv or sys.argv)
    app.setApplicationName("EasyWorship-vMix Bridge")
    app.setOrganizationName("EWBridge")
    _load_stylesheet(app)
    _install_exception_hook()

    window = MainWindow(db_path=db)
    window.resize(settings.window_width, settings.window_height)
    window.show()
    return app.exec()
