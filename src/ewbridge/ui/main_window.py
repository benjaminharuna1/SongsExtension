from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ewbridge.services.category_service import CategoryService
from ewbridge.services.song_service import SongService
from ewbridge.ui.pages.categories_page import CategoriesPage
from ewbridge.ui.pages.dashboard_page import DashboardPage
from ewbridge.ui.pages.placeholder_page import PlaceholderPage
from ewbridge.ui.pages.song_library_page import SongLibraryPage


class MainWindow(QMainWindow):
    def __init__(self, db_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.db_path = db_path
        self.song_service = SongService(db_path)
        self.category_service = CategoryService(db_path)

        self.setWindowTitle("EasyWorship–vMix Bridge")
        self.resize(1360, 860)
        self.setMinimumSize(1100, 700)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.nav_panel = QFrame()
        self.nav_panel.setObjectName("NavPanel")
        self.nav_panel.setFixedWidth(240)
        nav_layout = QVBoxLayout(self.nav_panel)
        nav_layout.setContentsMargins(14, 18, 14, 18)
        nav_layout.setSpacing(8)

        app_title = QLabel("EasyWorship–vMix\nBridge")
        app_title.setObjectName("AppTitle")
        nav_layout.addWidget(app_title)
        nav_layout.addSpacing(10)

        self.stack = QStackedWidget()

        self.dashboard_page = DashboardPage(self.song_service, self.category_service)
        self.library_page = SongLibraryPage(self.song_service, self.category_service)
        self.import_page = PlaceholderPage("Import Songs", "EasyWorship import will be implemented in Phase 3. This phase focuses on local song management.")
        self.categories_page = CategoriesPage(self.category_service)
        self.presentation_page = PlaceholderPage("Presentation", "Presentation and vMix output will be implemented in Phases 4-5.")
        self.settings_page = PlaceholderPage("Settings", "Settings UI will be expanded in later phases. Database is configured and ready.")

        self.pages = [
            ("Dashboard", self.dashboard_page),
            ("Song Library", self.library_page),
            ("Import Songs", self.import_page),
            ("Categories", self.categories_page),
            ("Presentation", self.presentation_page),
            ("Settings", self.settings_page),
        ]

        self.nav_buttons: list[QPushButton] = []
        for index, (label, page) in enumerate(self.pages):
            self.stack.addWidget(page)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, i=index: self.switch_page(i))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        nav_layout.addStretch(1)
        db_label = QLabel(f"DB: {self.db_path.name}")
        db_label.setObjectName("Muted")
        db_label.setWordWrap(True)
        nav_layout.addWidget(db_label)

        root.addWidget(self.nav_panel)
        root.addWidget(self.stack, 1)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage(f"Ready | DB: {self.db_path}")

        self.dashboard_page.open_library_requested.connect(lambda: self.switch_page(1))
        self.dashboard_page.open_presentation_requested.connect(lambda: self.switch_page(4))

        self.switch_page(0)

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
        self.status.showMessage(f"{name} | DB: {self.db_path}")
