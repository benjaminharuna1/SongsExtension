from __future__ import annotations

from pathlib import Path

from songbridge.db.connection import connect
from songbridge.services.category_service import CategoryService
from songbridge.services.song_service import SongService


def _sample_song(category_id: int | None = None) -> dict:
    return {
        "title": "Amazing Grace",
        "author": "John Newton",
        "copyright": "Public Domain",
        "ccli_number": "12345",
        "category_id": category_id,
        "tags": "hymn,classic",
        "notes": "Key of G",
        "source_type": "manual",
    }


def _sample_sections() -> list[dict]:
    return [
        {"section_type": "verse", "section_label": "Verse 1", "content": "Amazing grace how sweet the sound"},
        {"section_type": "chorus", "section_label": "Chorus", "content": "My chains are gone I've been set free"},
    ]


def test_create_get_update_delete_song(db_path: Path) -> None:
    songs = SongService(db_path)
    song_id = songs.create_song(_sample_song(), _sample_sections())

    got = songs.get_song(song_id)
    assert got is not None
    assert got.title == "Amazing Grace"
    assert got.author == "John Newton"
    assert len(got.sections) == 2
    assert got.sections[0].section_label == "Verse 1"

    songs.update_song(song_id, {**_sample_song(), "title": "Amazing Grace (Updated)"}, [ _sample_sections()[0] ])
    updated = songs.get_song(song_id)
    assert updated is not None
    assert updated.title == "Amazing Grace (Updated)"
    assert len(updated.sections) == 1

    songs.delete_song(song_id)
    assert songs.get_song(song_id) is None


def test_set_songs_category(db_path: Path) -> None:
    songs = SongService(db_path)
    cats = CategoryService(db_path)
    hymns = cats.create_category("Hymns")
    first = songs.create_song({"title": "Song A"}, [])
    second = songs.create_song({"title": "Song B"}, [])

    assert songs.set_songs_category([first, second], hymns) == 2
    assert songs.get_song(first).category_id == hymns
    assert songs.get_song(second).category_id == hymns
    assert {s.id for s in songs.list_songs(category_id=hymns)} == {first, second}

    assert songs.set_songs_category([first], None) == 1
    assert songs.get_song(first).category_id is None
    assert {s.id for s in songs.list_songs(category_id=hymns)} == {second}


def test_search_songs_by_title_author_and_lyrics(db_path: Path) -> None:
    songs = SongService(db_path)
    songs.create_song(_sample_song(), _sample_sections())
    songs.create_song(
        {**_sample_song(), "title": "Blessed Assurance", "author": "Fanny Crosby", "tags": "assurance"},
        [{"section_type": "verse", "section_label": "Verse 1", "content": "Blessed assurance Jesus is mine"}],
    )

    assert len(songs.list_songs(query="Amazing")) == 1
    assert len(songs.list_songs(query="Crosby")) == 1
    assert len(songs.list_songs(query="chains are gone")) == 1
    assert len(songs.list_songs(query="assurance")) == 1


def test_category_filter_and_sort(db_path: Path) -> None:
    cats = CategoryService(db_path)
    songs = SongService(db_path)
    hymns = cats.create_category("Hymns")
    praise = cats.create_category("Praise")
    songs.create_song({**_sample_song(), "title": "Zed Song", "category_id": hymns}, _sample_sections())
    songs.create_song({**_sample_song(), "title": "Alpha Song", "category_id": praise}, _sample_sections())
    songs.create_song({**_sample_song(), "title": "Middle Song", "category_id": hymns, "author": "Aaron"}, _sample_sections())

    hymns_only = songs.list_songs(category_id=hymns, sort="title")
    assert [s.title for s in hymns_only] == ["Middle Song", "Zed Song"]

    by_author = songs.list_songs(sort="author")
    assert by_author[0].title == "Middle Song"


def test_duplicate_song(db_path: Path) -> None:
    songs = SongService(db_path)
    song_id = songs.create_song(_sample_song(), _sample_sections())
    copy_id = songs.duplicate_song(song_id)
    assert copy_id != song_id
    copy = songs.get_song(copy_id)
    assert copy is not None
    assert copy.title == "Copy of Amazing Grace"
    assert len(copy.sections) == 2


def test_mark_used_and_recently_used(db_path: Path) -> None:
    songs = SongService(db_path)
    a = songs.create_song({**_sample_song(), "title": "Song A"}, _sample_sections())
    b = songs.create_song({**_sample_song(), "title": "Song B"}, _sample_sections())
    songs.mark_song_used(a)
    songs.mark_song_used(b)
    used = songs.recently_used_songs(2)
    assert [s.id for s in used] == [b, a]


def test_category_delete_sets_song_category_null(db_path: Path) -> None:
    cats = CategoryService(db_path)
    songs = SongService(db_path)
    cat_id = cats.create_category("Hymns")
    song_id = songs.create_song(_sample_song(category_id=cat_id), _sample_sections())

    cats.delete_category(cat_id)
    song = songs.get_song(song_id)
    assert song is not None
    assert song.category_id is None


def test_counts_and_recent(db_path: Path) -> None:
    songs = SongService(db_path)
    songs.create_song(_sample_song(), _sample_sections())
    songs.create_song({**_sample_song(), "title": "Second Song"}, _sample_sections())
    assert songs.count_songs() == 2
    recent = songs.recent_songs(1)
    assert len(recent) == 1
    assert recent[0].title in {"Amazing Grace", "Second Song"}


def test_song_sections_persist_in_order(db_path: Path) -> None:
    songs = SongService(db_path)
    song_id = songs.create_song(
        _sample_song(),
        [
            {"section_type": "chorus", "section_label": "Chorus", "content": "Chorus line"},
            {"section_type": "verse", "section_label": "Verse 1", "content": "Verse line"},
            {"section_type": "bridge", "section_label": "Bridge", "content": "Bridge line"},
        ],
    )
    got = songs.get_song(song_id)
    assert got is not None
    assert [s.section_label for s in got.sections] == ["Chorus", "Verse 1", "Bridge"]
    assert [s.position for s in got.sections] == [0, 1, 2]


def test_delete_song_cascades_sections(db_path: Path) -> None:
    songs = SongService(db_path)
    song_id = songs.create_song(_sample_song(), _sample_sections())
    songs.delete_song(song_id)
    with connect(db_path) as conn:
        rows = conn.execute("SELECT COUNT(*) AS c FROM song_sections WHERE song_id = ?", (song_id,)).fetchone()
    assert int(rows["c"]) == 0
