from __future__ import annotations

from pathlib import Path

from songbridge.models.slide import Slide
from songbridge.models.song import Song, SongSection
from songbridge.services.slide_service import build_slides_for_song, slide_section_label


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


def test_section_without_label_uses_first_line_as_label():
    song = Song(
        id=1,
        title="Test",
        sections=[
            SongSection(section_type="custom", section_label="", content="First unlabeled line\nSecond line"),
            SongSection(section_type="custom", section_label="[Section label]", content="\nAnother first line\nMore"),
        ],
    )
    slides = build_slides_for_song(song, lines_per_slide=4)
    assert slides[0].section_label == "First unlabeled line"
    assert slides[0].section_has_label is False
    assert slides[0].text == "First unlabeled line\nSecond line"
    assert slides[1].section_label == "Another first line"
    assert slides[1].section_has_label is False

    chunked = build_slides_for_song(
        Song(
            id=2,
            title="Chunked",
            sections=[SongSection(section_type="custom", section_label="", content="One\nTwo\nThree")],
        ),
        lines_per_slide=1,
    )
    assert [slide.section_label for slide in chunked] == ["One", "One", "One"]
    assert [slide.text for slide in chunked] == ["One", "Two", "Three"]


def test_build_slides_zero_shows_all_lines_of_each_section():
    song = _song([
        ("verse", "Verse 1", "V1\nV2\nV3\nV4\nV5"),
        ("chorus", "Chorus", "C1\nC2\nC3"),
    ])
    slides = build_slides_for_song(song, lines_per_slide=0)
    assert len(slides) == 2
    assert slides[0].section_label == "Verse 1"
    assert slides[0].text == "V1\nV2\nV3\nV4\nV5"
    assert slides[1].section_label == "Chorus"
    assert slides[1].text == "C1\nC2\nC3"


def test_build_slides_zero_ignores_blank_lines_within_section():
    song = _song([("verse", "Verse 1", "A1\n\nA2\nA3")])
    slides = build_slides_for_song(song, lines_per_slide=0)
    assert len(slides) == 1
    assert slides[0].text == "A1\nA2\nA3"


def test_build_slides_two_and_three_lines_break_sections_into_subsections():
    song = _song([("verse", "Verse 1", "L1\nL2\nL3\nL4\nL5")])
    assert [s.text for s in build_slides_for_song(song, lines_per_slide=2)] == ["L1\nL2", "L3\nL4", "L5"]
    assert [s.text for s in build_slides_for_song(song, lines_per_slide=3)] == ["L1\nL2\nL3", "L4\nL5"]


def test_split_slides_carry_part_numbers_but_share_section_label():
    song = _song([
        ("verse", "Verse 1", "L1\nL2\nL3\nL4"),
        ("chorus", "Chorus", "C1\nC2"),
    ])
    slides = build_slides_for_song(song, lines_per_slide=2)
    assert [(s.part_number, s.part_count) for s in slides] == [(1, 2), (2, 2), (1, 1)]
    assert [slide_section_label(s) for s in slides] == ["Verse 1", "Verse 1", "Chorus"]

    unsplit = Slide(index=0, song_id=1, section_label="Bridge", section_type="bridge", text="B1\nB2")
    assert slide_section_label(unsplit) == "Bridge"
