# How to Use vMix GT Titles with SongBridge

This guide explains how to connect SongBridge to an **existing custom vMix GT Title** already loaded in vMix, map its text fields, and test the live configuration.

SongBridge’s GT Title output is **optional and disabled by default**. The existing Browser Input output keeps working normally, even when GT Title output is off or vMix is unreachable.

## What SongBridge does (and does not do)

- Updates only the **mapped text fields** in your selected GT Title using vMix’s HTTP API (`SetText`).
- Can show/hide the title on a chosen vMix **overlay channel** (`OverlayInput{N}In/Out`).
- Receives the **same presentation updates** as Browser Input (Next/Previous, slide selection, song change, Clear).
- Does **not** modify your original `.gtzip` file.
- Does **not** change your title’s design, fonts, colors, background, animations, logos, or layout.
- Does **not** retoggle the overlay on every slide change (it only toggles when visibility needs to change).

## Before you start (in vMix)

1. Open vMix and load the GT Title you want to use (the custom title already designed for your lyrics/lower third/screen).
2. Confirm the title has editable text fields.
   - In vMix, right-click the title input and open the **Title Editor** (or edit the title).
   - Note the text field names you want SongBridge to control.
   - Common examples are `SongTitle.Text`, `Lyrics.Text`, `VerseNumber.Text`, and `Author.Text`, but your template may use different names.
3. Enable vMix Web/API access.
   - In vMix, go to **Settings > Web Controller** and enable it.
   - Note the vMix Web/API address and port. On the same PC the default is usually `127.0.0.1:8088`.
4. Make sure the GT Title input is present in the current vMix preset/session.

## 1. Open the GT Title settings in SongBridge

1. Start SongBridge.
2. Open the **vMix GT Titles** page from the top navigation.
3. You can configure everything before enabling live output. Leave **Enable GT Title output** off until you are ready to test.

## 2. Connect to vMix and discover your title

1. In **vMix Connection**, confirm:
   - **Host:** `127.0.0.1` (or the IP address of the vMix PC)
   - **Port:** `8088` (or your vMix Web port)
2. Click **Discover Inputs**.
3. SongBridge reads vMix status XML (`/api/`) and lists available inputs.
4. Select your GT Title from the **GT Title input** dropdown.
   - GT inputs are shown by default. Use **Show all input types** only if needed.
   - If needed, enter the vMix input key/GUID or exact title manually in **Manual key / name**.
5. After selecting the input, SongBridge shows the discovered `.Text` fields for that title.

**Tip:** SongBridge targets the input by vMix **GUID/key** when possible (most reliable). It also stores the title/number as fallback and shows a warning if the input was renamed, deleted, or changed.

## 3. Map SongBridge fields to your GT Title fields

In **GT Title Input & Field Mappings**, map SongBridge content to the exact GT field names in your template:

| SongBridge content | Typical GT field name (example) | Notes |
|---|---|---|
| Lyrics | `Lyrics.Text` | Main lyric/body text |
| Song title | `SongTitle.Text` | Song name |
| Section / verse label | `Verse.Text` / `VerseNumber.Text` | e.g. `Verse 1`, `Chorus` |
| Author | `Author.Text` | Optional |
| Slide number | `SlideNo.Text` | Optional (current slide number) |
| Slide count | `SlideTotal.Text` | Optional (total slides) |

- Use the dropdown to pick a discovered field, or type a field name manually.
- Field names must match the vMix text field name (including `.Text`).
- Leave a mapping blank if your title does not use that field.
- Use **Add custom mapping** for extra payload keys if needed.

Only mapped fields are sent to vMix.

## 4. Choose overlay and clear behavior

In **Overlay & Clear Behavior**:

- **Overlay channel:** choose the vMix overlay channel (1–8) where this title should appear.
- **Mix (optional):** set only if you need vMix mix-specific overlay targeting.
- **Clear also hides the vMix overlay:**
  - **Off (recommended default):** Clear blanks mapped text only. This matches Browser Input clear behavior.
  - **On:** Clear blanks mapped text and also takes the overlay out.
- **Pause render during multi-field updates:** keep this on for smoother multi-field updates.

## 5. Save and manage profiles

Profiles let you reuse setups (for example: Main Worship Title, Lower Third Lyrics, Large Screen Lyrics).

- Use **New**, **Duplicate**, **Rename**, or **Delete** to manage profiles.
- The selected profile is the **active** profile.
- Switching profiles takes effect immediately (no restart).
- Profiles are saved automatically in SongBridge’s app data as `gt_title_profiles.json` (separate from `settings.json`).

## 6. Enable and test the live configuration

1. Tick **Enable GT Title output**.
2. Click **Test Sample Text**.
   - SongBridge sends a sample song/lyrics payload through the same GT Title update path used for real slides.
   - Confirm the correct text appears in the correct fields in vMix.
3. Use the live controls to verify behavior:
   - **Send Title Live:** sends the current/sample text and shows the overlay if needed.
   - **Update Live Title:** updates mapped text without toggling overlay visibility.
   - **Show Title:** puts the selected GT input on the chosen overlay channel.
   - **Hide Title:** takes that overlay out.
   - **Clear Title:** blanks mapped text (and hides the overlay only if your profile’s clear option is enabled). After clearing, this button changes to **Show Title** so you can resend/show the title again.
4. Test with a real song presentation:
   - Open **Presentation** in SongBridge.
   - Add/load a song and go live.
   - Use **Next**, **Previous**, or select a slide/song as normal.
   - Browser Input and GT Title should update together with the same slide content.
   - Use **Black/Clear** in Presentation to confirm clear behavior. GT text is cleared; the overlay is hidden only if **Clear also hides the vMix overlay** is enabled for the active profile.

## Troubleshooting

### Nothing happens in vMix
- Confirm **Enable GT Title output** is on.
- Confirm vMix Web Controller is enabled and the host/port are correct.
- Click **Discover Inputs** and check the status message.

### Wrong text field updates / no text changes
- Re-check field mappings against the actual GT field names.
- Use **Discover Inputs** and select the discovered `.Text` fields.
- If a field is not discovered, type its exact name manually (including `.Text`).

### Input missing, renamed, or deleted
- In vMix, make sure the title input still exists.
- In SongBridge, click **Discover Inputs** and re-select the correct title.
- SongBridge shows a status warning instead of silently targeting the wrong input.

### Overlay not showing
- Check the overlay channel number.
- Click **Show Title** or **Send Title Live**.
- Make sure the selected input is the correct GT Title.

### vMix is offline
- Browser Input presentation continues to work.
- GT Title status will show an error; when vMix is back, SongBridge retries and resyncs.

### Need to stop GT Title control temporarily
- Untick **Enable GT Title output**.
- SongBridge stops sending GT API calls. It does not force-hide the overlay automatically; use **Hide Title** first if you want the overlay removed.
