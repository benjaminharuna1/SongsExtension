from __future__ import annotations

from pathlib import Path

import pytest

from songbridge.services.category_service import CategoryService


def test_category_crud(db_path: Path) -> None:
    svc = CategoryService(db_path)
    assert svc.count_categories() == 0

    cat_id = svc.create_category("Hymns")
    assert svc.count_categories() == 1

    cat = svc.get_category(cat_id)
    assert cat is not None
    assert cat.name == "Hymns"

    svc.rename_category(cat_id, "Classic Hymns")
    assert svc.get_category(cat_id).name == "Classic Hymns"  # type: ignore[union-attr]

    svc.delete_category(cat_id)
    assert svc.count_categories() == 0


def test_category_name_required(db_path: Path) -> None:
    svc = CategoryService(db_path)
    with pytest.raises(ValueError):
        svc.create_category("   ")
