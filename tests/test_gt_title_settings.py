from __future__ import annotations

from pathlib import Path

from songbridge.config.gt_title_settings import (
    GtTitleProfile,
    GtTitleSettings,
    build_field_values,
    load_gt_title_settings,
    save_gt_title_settings,
)


def test_defaults_are_disabled_and_empty(tmp_path: Path):
    path = tmp_path / "gt_title_profiles.json"
    settings = load_gt_title_settings(path)
    assert settings.enabled is False
    assert settings.vmix_host == "127.0.0.1"
    assert settings.vmix_port == 8088
    assert settings.profiles == []
    assert settings.active_profile() is None


def test_save_load_roundtrip_and_tolerant_validation(tmp_path: Path):
    path = tmp_path / "gt_title_profiles.json"
    profile = GtTitleProfile(
        name="Lower Third",
        input_key="guid-1",
        input_title="Lower Third.gtzip",
        input_number=4,
        overlay_channel=3,
        mappings={"text": "Lyrics.Text", "title": "SongTitle.Text"},
        clear_hides_overlay=True,
        use_pause_render=False,
    )
    settings = GtTitleSettings(
        enabled=True,
        vmix_host="10.0.0.5",
        vmix_port=8089,
        active_profile_id=profile.id,
        profiles=[profile],
    )
    save_gt_title_settings(settings, path)
    loaded = load_gt_title_settings(path)
    assert loaded.enabled is True
    assert loaded.vmix_host == "10.0.0.5"
    assert loaded.vmix_port == 8089
    assert loaded.active_profile_id == profile.id
    assert loaded.active_profile().name == "Lower Third"
    assert loaded.active_profile().clear_hides_overlay is True
    assert loaded.active_profile().mappings == {
        "text": "Lyrics.Text", "title": "SongTitle.Text"
    }

    # Corrupt / unknown fields are tolerated.
    path.write_text('{"enabled": "yes", "vmix_port": 99999, "profiles": [{"name": "X", "overlay_channel": 99}, null]}', encoding="utf-8")
    recovered = load_gt_title_settings(path)
    assert recovered.enabled is True
    assert recovered.vmix_port == 65535
    assert len(recovered.profiles) == 1
    assert recovered.profiles[0].overlay_channel == 8
    assert recovered.active_profile() is recovered.profiles[0]


def test_build_field_values_uses_presentation_payload():
    payload = {
        "title": "Amazing Grace",
        "author": "John Newton",
        "section": "Verse 1",
        "section_type": "verse",
        "text": "Line 1\nLine 2",
        "index": 2,
        "total": 7,
    }
    mappings = {
        "text": "Lyrics.Text",
        "title": "SongTitle.Text",
        "section": "Verse.Text",
        "author": "Author.Text",
        "slide_number": "SlideNo.Text",
        "slide_total": "SlideTotal.Text",
        "unmapped": "",
    }
    values = build_field_values(payload, mappings)
    assert values == {
        "Lyrics.Text": "Line 1\r\nLine 2",
        "SongTitle.Text": "Amazing Grace",
        "Verse.Text": "Verse 1",
        "Author.Text": "John Newton",
        "SlideNo.Text": "3",
        "SlideTotal.Text": "7",
    }
