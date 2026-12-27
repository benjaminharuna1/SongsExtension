from __future__ import annotations

from pathlib import Path

from songbridge.importers.easyworship.parser import parse_easyworship_folder, rtf_to_text, parse_sections_from_text

FIXTURE = Path(__file__).parent / "fixtures" / "easyworship" / "ew6"


def test_parse_easyworship_fixture():
    result = parse_easyworship_folder(FIXTURE)
    report = result["report"]
    songs = result["songs"]
    assert report["songs_detected"] == 4
    assert report["songs_extracted"] == 4
    assert report["songs_with_missing_lyrics"] == 1
    assert report["songs_with_errors"] == 0

    by_title = {s["title"]: s for s in songs}
    assert "Amazing Grace" in by_title
    ag = by_title["Amazing Grace"]
    assert ag["author"] == "John Newton"
    assert ag["copyright"] == "Public Domain"
    assert len(ag["sections"]) >= 4
    assert ag["sections"][0]["section_label"] == "Verse 1"
    assert "Amazing grace how sweet the sound" in ag["sections"][0]["content"]

    missing = by_title["A Heart Like Thine"]
    assert "missing_lyrics" in missing["warnings"]
    assert missing["sections"] == [] or missing["raw_lyrics"] == ""


def test_unicode_metadata_preserved():
    result = parse_easyworship_folder(FIXTURE)
    songs = {s["source_row_id"]: s for s in result["songs"]}
    song = songs[3]
    assert "pl" in song["title"]
    # Danish chars should be intact
    assert "ø" in song["title"] or "å" in song["title"]


def test_rtf_to_text_basic():
    rtf = r"{\rtf1\ansi\deff0 {\fonttbl{\f0 Arial;}}\pard Verse 1\par Line one\par Line two\par}"
    text = rtf_to_text(rtf)
    assert "Verse 1" in text
    assert "Line one" in text
    assert "Line two" in text


def test_parse_sections_from_text():
    text = "Verse 1\nLine A\n\nChorus\nLine B\nLine C\n\nVerse 2\nLine D"
    sections = parse_sections_from_text(text)
    assert [s.section_label for s in sections] == ["Verse 1", "Chorus", "Verse 2"]
    assert sections[1].section_type == "chorus"
    assert "Line B" in sections[1].content
