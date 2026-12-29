from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from songbridge.config.gt_title_settings import GtTitleSettings, load_gt_title_settings
from songbridge.config.settings import AppSettings, display_configs_from_settings, load_settings, save_settings
from songbridge.db.migrations import migrate
from songbridge.server.lyrics_server import LyricsServer
from songbridge.services.category_service import CategoryService
from songbridge.services.display_preference_service import DisplayPreferenceService
from songbridge.services.song_service import SongService
from songbridge.ui.pages.categories_page import CategoriesPage
from songbridge.ui.pages.gt_title_page import GtTitlePage
from songbridge.ui.pages.import_page import ImportPage
from songbridge.ui.pages.presentation_page import PresentationPage
from songbridge.ui.pages.settings_page import SettingsPage
from songbridge.ui.pages.song_library_page import SongLibraryPage
from songbridge.ui.pip_window import PipWindow
from songbridge.vmix.gt_title_adapter import GTTitleOutputAdapter

logger = logging.getLogger(__name__)


class _CopyLinkLabel(QLabel):
    """Header link that copies its URL to the clipboard when clicked."""

    clicked = Signal()

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Muted")
        self.setWordWrap(False)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, db_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_path = db_path
        # Ensure the DB schema exists before pages query it (normally done by app.main).
        migrate(self.db_path)
        self.settings = load_settings()
        logger.info("Loaded settings (server %s:%s)", self.settings.server_host, self.settings.server_port)
        self.song_service = SongService(db_path)
        self.category_service = CategoryService(db_path)
        self.display_pref_service = DisplayPreferenceService(db_path)
        self.lyrics_server = LyricsServer(host=self.settings.server_host, port=self.settings.server_port)
        self.lyrics_server.set_display_configs(
            display_configs_from_settings(self.settings), secondary_enabled=self.settings.secondary_enabled
        )
        try:
            self.lyrics_server.start()
            logger.info("Lyrics server started at %s", self.lyrics_server.url)
        except Exception as exc:
            logger.exception("Could not start local lyrics server")
            QMessageBox.warning(self, "Lyrics server", f"Could not start local lyrics server:\n{exc}")

        self.setWindowTitle("SongBridge")
        self.setMinimumSize(1100, 700)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("TopBar")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(16, 10, 16, 10)
        header_layout.setSpacing(8)

        app_title = QLabel("SongBridge")
        app_title.setObjectName("AppTitle")
        header_layout.addWidget(app_title)
        header_layout.addSpacing(8)

        self.stack = QStackedWidget()

        self.library_page = SongLibraryPage(
            self.song_service, self.category_service, display_preference_service=self.display_pref_service
        )
        self.import_page = ImportPage(db_path)
        self.categories_page = CategoriesPage(self.category_service, song_service=self.song_service)
        self.presentation_page = PresentationPage(
            self.song_service,
            self.category_service,
            server_url=self.lyrics_server.url,
            settings=self.settings,
            display_preference_service=self.display_pref_service,
            secondary_url=self.lyrics_server.secondary_url,
        )
        self.settings_page = SettingsPage(
            server_url=self.lyrics_server.url,
            secondary_url=self.lyrics_server.secondary_url,
            settings=self.settings,
        )

        # Optional second output adapter. Disabled by default; shares the exact
        # presentation signals with LyricsServer and never touches browser output.
        self.gt_title_adapter = GTTitleOutputAdapter(settings=load_gt_title_settings())
        self.gt_title_page = GtTitlePage(adapter=self.gt_title_adapter)

        self.pages = [
            ("Presentation", self.presentation_page),
            ("Song Library", self.library_page),
            ("Import Songs", self.import_page),
            ("Categories", self.categories_page),
            ("vMix GT Titles", self.gt_title_page),
            ("Settings", self.settings_page),
        ]

        self.nav_buttons: list[QPushButton] = []
        for index, (label, page) in enumerate(self.pages):
            self.stack.addWidget(page)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, i=index: self.switch_page(i))
            header_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        header_layout.addStretch(1)
        self.pip_toggle_btn = QPushButton("Floating Controls")
        self.pip_toggle_btn.setObjectName("NavButton")
        self.pip_toggle_btn.setCheckable(True)
        self.pip_toggle_btn.setToolTip("Show or hide the always-on-top floating presentation controls.")
        self.pip_toggle_btn.clicked.connect(self._toggle_pip)
        header_layout.addWidget(self.pip_toggle_btn)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(0)
        self._primary_url = self.lyrics_server.url
        self._secondary_url = self.lyrics_server.secondary_url
        self.server_label = _CopyLinkLabel(f"Primary: {self._primary_url}")
        self.server_label.setToolTip("Click to copy the Primary browser URL")
        self.server_label.clicked.connect(lambda: self._copy_link(self._primary_url, "Primary"))
        info_col.addWidget(self.server_label)
        self.secondary_server_label = _CopyLinkLabel(f"Secondary: {self._secondary_url}")
        self.secondary_server_label.setToolTip("Click to copy the Secondary browser URL")
        self.secondary_server_label.clicked.connect(lambda: self._copy_link(self._secondary_url, "Secondary"))
        info_col.addWidget(self.secondary_server_label)
        self.db_label = QLabel(f"DB: {self.db_path.name}")
        self.db_label.setObjectName("Muted")
        self.db_label.setWordWrap(True)
        info_col.addWidget(self.db_label)
        header_layout.addLayout(info_col)

        root.addWidget(self.header)
        root.addWidget(self.stack, 1)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage(f"Ready | Server: {self.lyrics_server.url} | DB: {self.db_path}")
        self.gt_status_label = QLabel("GT Title: off")
        self.gt_status_label.setObjectName("Muted")
        self.status.addPermanentWidget(self.gt_status_label)
        self.gt_title_adapter.signals.status_changed.connect(self._on_gt_status_changed)
        self._on_gt_status_changed(self.gt_title_adapter.status)

        self.library_page.song_added_to_schedule.connect(self._add_song_to_schedule)
        self.presentation_page.live_state_changed.connect(self.lyrics_server.publish)
        self.presentation_page.live_state_changed.connect(self.gt_title_adapter.publish)
        self.presentation_page.live_cleared.connect(self.lyrics_server.clear)
        self.presentation_page.live_cleared.connect(self.gt_title_adapter.clear)
        self.presentation_page.blank_display_changed.connect(self.lyrics_server.set_blanked)
        self.gt_title_page.settings_changed.connect(self._apply_gt_title_settings)
        self.presentation_page.preview_visibility_changed.connect(self._persist_preview_visibility)
        self.settings_page.settings_changed.connect(self._apply_live_settings)
        self.settings_page.settings_saved.connect(self._apply_settings)
        self.presentation_page.default_lines_changed.connect(self._persist_default_lines)
        self.presentation_page.song_edited.connect(self._on_presentation_song_edited)

        self.pip_window = PipWindow(self.presentation_page, main_window=self, settings=self.settings)
        self.pip_window.closed.connect(lambda: self.pip_toggle_btn.setChecked(False))
        self.pip_toggle_btn.setChecked(bool(self.settings.pip_open))
        if self.settings.pip_open:
            self.pip_window.show_pip()

        presentation_index = next(i for i, (label, _page) in enumerate(self.pages) if label == "Presentation")
        self.switch_page(presentation_index)

    def _copy_link(self, url: str, name: str) -> None:
        QApplication.clipboard().setText(url)
        self.status.showMessage(f"Copied {name} URL to clipboard: {url}")

    def _toggle_pip(self, visible: bool) -> None:
        if visible:
            self.pip_window.show_pip()
        else:
            self.pip_window.close_pip()

    def _add_song_to_schedule(self, song_id: int) -> None:
        song = self.song_service.get_song(song_id)
        added = self.presentation_page.add_song_to_schedule(song_id)
        if not added:
            logger.warning("Could not add song %s to schedule", song_id)
            return
        title = song.title if song else f"#{song_id}"
        count = self.presentation_page.schedule_count()
        logger.info("Added song '%s' (id=%s) to schedule; schedule has %s song(s)", title, song_id, count)
        self.status.showMessage(f"Added '{title}' to schedule ({count} song(s)) | DB: {self.db_path}")

    def _on_presentation_song_edited(self, song_id: int) -> None:
        self.library_page.refresh()
        self.categories_page.refresh()
        song = self.song_service.get_song(song_id)
        title = song.title if song else f"#{song_id}"
        self.status.showMessage(f"Updated '{title}' | DB: {self.db_path}")

    def _persist_default_lines(self, value: int) -> None:
        # Save only the default line count so unsaved live display edits stay unsaved.
        default = int(value)
        latest = load_settings()
        if latest.default_lines_per_slide == default:
            return
        latest.default_lines_per_slide = default
        save_settings(latest)
        self.settings.default_lines_per_slide = default
        logger.info("Default lines per slide set to %s", default)

    def _persist_preview_visibility(self, display: str, visible: bool) -> None:
        latest = load_settings()
        if display == "secondary":
            latest.presentation_show_secondary_preview = bool(visible)
        else:
            latest.presentation_show_primary_preview = bool(visible)
        save_settings(latest)
        self.settings = latest
        logger.info("Presentation %s preview %s", display, "shown" if visible else "closed")

    def _on_gt_status_changed(self, message: str) -> None:
        short = message if len(message) <= 70 else message[:67] + "..."
        self.gt_status_label.setText(f"GT Title: {short}")
        self.gt_status_label.setToolTip(message)

    def _apply_gt_title_settings(self, settings: GtTitleSettings) -> None:
        try:
            self.gt_title_adapter.configure(settings, current_payload=self.presentation_page.current_payload())
        except Exception:
            logger.exception("Failed to apply GT Title settings")

    def _apply_display_settings(self, settings: AppSettings) -> None:
        self.lyrics_server.set_display_configs(
            display_configs_from_settings(settings), secondary_enabled=settings.secondary_enabled
        )
        self.presentation_page.set_display_settings(settings)
        # push current slide so both displays update immediately
        try:
            self.lyrics_server.publish(self.presentation_page.current_payload())
        except Exception:
            logger.exception("Failed to publish current slide after settings change")

    def _apply_live_settings(self, settings: AppSettings) -> None:
        # Apply unsaved display changes immediately so output and preview update live.
        self._apply_display_settings(settings)

    def _apply_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        self.pip_window.apply_external_settings(settings)
        self._apply_display_settings(settings)
        logger.info("Applied display settings: target=%sx%s margins=(%s,%s,%s,%s) title=%s label=%s",
                    settings.target_width_px, settings.target_height_px,
                    settings.safe_margin_top_pct, settings.safe_margin_right_pct,
                    settings.safe_margin_bottom_pct, settings.safe_margin_left_pct,
                    settings.show_title, settings.show_section_label)

        # Host/port changes require restart because the server is already running.
        current_url = self.lyrics_server.url
        self._primary_url = current_url
        self._secondary_url = self.lyrics_server.secondary_url
        configured_url = f"http://{settings.server_host}:{settings.server_port}/display"
        if configured_url != current_url:
            self.server_label.setText(f"Primary: {current_url}  (Restart to use {configured_url})")
            self.settings_page.set_server_url(current_url)
            self.status.showMessage(
                f"Settings saved. Display updated now. Server URL change needs restart ({current_url} -> {configured_url}) | DB: {self.db_path}"
            )
        else:
            self.server_label.setText(f"Primary: {current_url}")
            self.settings_page.set_server_url(current_url)
            secondary_state = "enabled" if settings.secondary_enabled else "disabled (blank)"
            self.status.showMessage(
                f"Settings saved and applied | Primary: {current_url} | "
                f"Secondary: {self._secondary_url} ({secondary_state}) | DB: {self.db_path}"
            )
        self.secondary_server_label.setText(f"Secondary: {self._secondary_url}")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        # Close the companion window without clearing its restore-on-startup flag.
        self.pip_window.shutdown()
        self.gt_title_adapter.stop()
        # Persist window size on exit while preserving any other saved settings.
        try:
            latest = load_settings()
            latest.window_width = int(self.width())
            latest.window_height = int(self.height())
            save_settings(latest)
        except Exception:
            pass
        super().closeEvent(event)

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        page = self.stack.currentWidget()
        refresh = getattr(page, "refresh", None)
        if callable(refresh):
            refresh()
        name = self.pages[index][0]
        self.status.showMessage(f"{name} | Server: {self.lyrics_server.url} | DB: {self.db_path}")
