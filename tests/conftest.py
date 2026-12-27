from __future__ import annotations

from pathlib import Path

import pytest

from songbridge.db.migrations import migrate


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    migrate(path)
    return path
