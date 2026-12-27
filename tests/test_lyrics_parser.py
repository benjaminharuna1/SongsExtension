from __future__ import annotations

from songbridge.services.lyrics_parser import PLACEHOLDER_LABEL, infer_section_type, parse_quick_lyrics, sections_to_quick_text


def test_parse_quick_lyrics_blank_line_sections_get_placeholders():
    text = "Line 1\nLine 2\n\nLine 3\nLine 4"
    sections = parse_quick_lyrics(text)
    assert len(sections) == 2
    # No explicit labels -> empty label placeholders (UI shows [Section label])
    assert sections[0]["section_label"] == ""
    assert sections[0]["content"] == "Line 1\nLine 2"
    assert sections[1]["section_label"] == ""
    assert sections[1]["content"] == "Line 3\nLine 4"


def test_parse_quick_lyrics_with_markers():
    text = "/Verse 1\nLine 1\nLine 2\n\n/Chorus\nC1\nC2\n\n/Verse 2\nLine 3"
    sections = parse_quick_lyrics(text)
    assert [s["section_label"] for s in sections] == ["Verse 1", "Chorus", "Verse 2"]
    assert sections[1]["section_type"] == "chorus"
    assert sections[2]["content"] == "Line 3"


def test_parse_quick_lyrics_plain_labels_and_placeholder():
    text = "Verse 1\nLine 1\n\n[Section label]\nMystery line\n\nChorus\nC1"
    sections = parse_quick_lyrics(text)
    assert [s["section_label"] for s in sections] == ["Verse 1", "", "Chorus"]
    assert sections[1]["content"] == "Mystery line"


def test_sections_to_quick_text_roundtrip_and_placeholder():
    sections = [
        {"section_label": "Verse 1", "section_type": "verse", "content": "A\nB"},
        {"section_label": "", "section_type": "custom", "content": "C"},
        {"section_label": "Chorus", "section_type": "chorus", "content": "D"},
    ]
    text = sections_to_quick_text(sections)
    assert PLACEHOLDER_LABEL in text
    parsed = parse_quick_lyrics(text)
    assert len(parsed) == 3
    assert parsed[0]["section_label"] == "Verse 1"
    assert parsed[1]["section_label"] == ""
    assert parsed[1]["content"] == "C"
    assert parsed[2]["section_label"] == "Chorus"


def test_infer_section_type():
    assert infer_section_type("Verse 3") == "verse"
    assert infer_section_type("Pre-Chorus") == "pre-chorus"
    assert infer_section_type("Bridge") == "bridge"
    assert infer_section_type("Something") == "custom"
    assert infer_section_type("") == "custom"
