from __future__ import annotations

import faulthandler
import logging
import os
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

# QtWebEngine can crash on GPU/EGL initialization on some machines; text overlays
# render correctly with software rendering. Allow callers to override via env.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from ewbridge.config.settings import load_settings
from ewbridge.db.migrations import migrate
from ewbridge.paths import app_data_dir, ensure_app_dirs, logs_dir, settings_path
from ewbridge.ui.main_window import MainWindow

_CRASH_LOG_FILE = None


def _configure_logging() -> Path:
    log_path = logs_dir() / "ewbridge.log"
    root = logging.getLogger()
    already = any(getattr(h, "_ewbridge_log", False) for h in root.handlers)
    if not already:
        root.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        file_handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(fmt)
        file_handler._ewbridge_log = True  # type: ignore[attr-defined]
        root.addHandler(file_handler)
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(fmt)
        root.addHandler(stream_handler)
    # Reduce noisy server access logs (the display fallback polls /health frequently).
    for name in ("werkzeug", "socketio", "engineio"):
        logging.getLogger(name).setLevel(logging.WARNING)

    global _CRASH_LOG_FILE
    try:
        if _CRASH_LOG_FILE is None or _CRASH_LOG_FILE.closed:
            _CRASH_LOG_FILE = open(logs_dir() / "crash.log", "a", encoding="utf-8")
            faulthandler.enable(file=_CRASH_LOG_FILE, all_threads=True)
    except Exception:
        logging.getLogger(__name__).exception("Could not enable native crash logging")
    return log_path


def _install_qt_message_handler() -> None:
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    log = logging.getLogger("qt")
    levels = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def handler(mode, context, message):  # type: ignore[no-untyped-def]
        log.log(levels.get(mode, logging.INFO), "%s", message)

    qInstallMessageHandler(handler)


def _load_stylesheet(app: QApplication) -> None:
    qss_path = Path(__file__).resolve().parent / "ui" / "styles" / "dark.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))
    else:
        logging.getLogger(__name__).warning("Stylesheet not found: %s", qss_path)


def _install_exception_hooks() -> None:
    log = logging.getLogger("ewbridge")

    def handler(exc_type, exc_value, exc_tb):  # type: ignore[no-untyped-def]
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log.error("Unhandled exception:\n%s", details)
        print(details, file=sys.stderr)
        app = QApplication.instance()
        if app is not None:
            QMessageBox.critical(None, "Unexpected Error", f"An unexpected error occurred:\n\n{exc_value}")

    def thread_hook(args):  # type: ignore[no-untyped-def]
        details = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
        log.error("Unhandled exception in thread %s:\n%s", args.thread.name if args.thread else "?", details)

    sys.excepthook = handler
    threading.excepthook = thread_hook


def main(argv: list[str] | None = None) -> int:
    ensure_app_dirs()
    log_path = _configure_logging()
    log = logging.getLogger(__name__)
    log.info("Starting EasyWorship-vMix Bridge")
    log.info("App data dir: %s | settings: %s | log: %s", app_data_dir(), settings_path(), log_path)
    log.info("QTWEBENGINE_CHROMIUM_FLAGS=%s", os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""))
    try:
        settings = load_settings()
        db = settings.resolved_db_path()
        db.parent.mkdir(parents=True, exist_ok=True)
        migrate(db)
        log.info("Database ready: %s", db)

        QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
        app = QApplication(argv or sys.argv)
        app.setApplicationName("EasyWorship-vMix Bridge")
        app.setOrganizationName("EWBridge")
        _load_stylesheet(app)
        _install_qt_message_handler()
        _install_exception_hooks()

        window = MainWindow(db_path=db)
        window.resize(settings.window_width, settings.window_height)
        window.show()
        log.info("Main window shown; entering event loop")
        return app.exec()
    except Exception:
        log.exception("Fatal error during startup")
        raise
