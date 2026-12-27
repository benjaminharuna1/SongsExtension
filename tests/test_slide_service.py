from __future__ import annotations

from pathlib import Path

from songbridge.models.song import Song, SongSection
from songbridge.services.slide_service import build_slides_for_song


def _song(sections):
    return Song(id=1, title="Test", sections=[SongSection(section_type=t, section_label=l, content=c, position=i) for i,(t,l,c) in enumerate(sections)])


def test_build_slides_one_per_section_when_short():
    song = _song([
        ("verse", "Verse 1", "Line 1\nLine 2"),
        ("chorus", "Chorus", "C1\nC2"),
    ])
    slides = build_slides_for_song(song, lines_per_slide=4)
    assert len(slides) == 2
    assert slides[0].section_label == "Verse 1"
    assert slides[1].section_label == "Chorus"


def test_build_slides_splits_long_section():
    song = _song([
        ("verse", "Verse 1", "L1\nL2\nL3\nL4\nL5"),
    ])
    slides = build_slides_for_song(song, lines_per_slide=2)
    assert len(slides) == 3
    assert slides[0].text == "L1\nL2"
    assert slides[1].text == "L3\nL4"
    assert slides[2].text == "L5"


def test_build_slides_blank_line_splits_block():
    song = _song([
        ("verse", "Verse 1", "A1\nA2\n\nB1\nB2"),
    ])
    slides = build_slides_for_song(song, lines_per_slide=4)
    assert len(slides) == 2
    assert slides[0].text == "A1\nA2"
    assert slides[1].text == "B1\nB2"
