from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ewbridge.services.category_service import CategoryService
from ewbridge.services.song_service import SongService


class StatCard(QFrame):
    def __init__(self, label: str, value: str = "0", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        self.value_label = QLabel(value)
        self.value_label.setProperty("statValue", True)
        self.name_label = QLabel(label)
        self.name_label.setProperty("statLabel", True)
        layout.addWidget(self.value_label)
        layout.addWidget(self.name_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


class DashboardPage(QWidget):
    open_library_requested = Signal()
    open_presentation_requested = Signal()

    def __init__(self, song_service: SongService, category_service: CategoryService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.song_service = song_service
        self.category_service = category_service

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 32, 32, 32)
        root.setSpacing(18)

        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        subtitle = QLabel("Manage songs locally and prepare lyrics for vMix.")
        subtitle.setObjectName("Muted")
        root.addWidget(subtitle)

        cards = QGridLayout()
        cards.setHorizontalSpacing(12)
        cards.setVerticalSpacing(12)
        self.songs_card = StatCard("Total Songs")
        self.categories_card = StatCard("Categories")
        self.recent_card = StatCard("Recently Added (showing)")
        self.vmix_card = StatCard("vMix Status", "Not connected")
        cards.addWidget(self.songs_card, 0, 0)
        cards.addWidget(self.categories_card, 0, 1)
        cards.addWidget(self.recent_card, 0, 2)
        cards.addWidget(self.vmix_card, 0, 3)
        root.addLayout(cards)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        open_library = QPushButton("Open Song Library")
        open_library.clicked.connect(self.open_library_requested.emit)
        open_presentation = QPushButton("Open Presentation")
        open_presentation.setProperty("secondary", True)
        open_presentation.clicked.connect(self.open_presentation_requested.emit)
        actions.addWidget(open_library)
        actions.addWidget(open_presentation)
        actions.addStretch(1)
        root.addLayout(actions)

        recent_title = QLabel("Recently Added Songs")
        recent_title.setStyleSheet("font-size: 13pt; font-weight: 600;")
        root.addWidget(recent_title)

        self.recent_list = QLabel("No songs yet.")
        self.recent_list.setObjectName("Muted")
        self.recent_list.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.recent_list.setWordWrap(True)
        root.addWidget(self.recent_list)

        used_title = QLabel("Recently Used Songs")
        used_title.setStyleSheet("font-size: 13pt; font-weight: 600;")
        root.addWidget(used_title)
        self.used_list = QLabel("No songs have been marked used yet.")
        self.used_list.setObjectName("Muted")
        self.used_list.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.used_list.setWordWrap(True)
        root.addWidget(self.used_list)
        root.addStretch(1)

    def refresh(self) -> None:
        song_count = self.song_service.count_songs()
        cat_count = self.category_service.count_categories()
        recent = self.song_service.recent_songs(5)
        used = self.song_service.recently_used_songs(5)
        self.songs_card.set_value(str(song_count))
        self.categories_card.set_value(str(cat_count))
        self.recent_card.set_value(str(len(recent)))
        if not recent:
            self.recent_list.setText("No songs yet. Create your first song from the Song Library.")
        else:
            lines = []
            for song in recent:
                meta = f" — {song.author}" if song.author else ""
                lines.append(f"• {song.title}{meta}")
            self.recent_list.setText("\n".join(lines))
        if not used:
            self.used_list.setText("No songs have been marked used yet.")
        else:
            lines = []
            for song in used:
                meta = f" — {song.author}" if song.author else ""
                lines.append(f"• {song.title}{meta}")
            self.used_list.setText("\n".join(lines))
