# SongBridge

Offline-first Windows desktop app for managing worship songs and presenting lyrics to vMix via a local Browser Input source and/or existing custom vMix GT Title templates.

## Current status (implemented)
- PySide6 desktop app (dark UI) with top header navigation: Presentation, Song Library, Import Songs, Categories, vMix GT Titles, Settings; opens directly on the Presentation page. Click either browser URL in the header to copy it to the clipboard with a confirmation message in the status bar
- Local SQLite database (stdlib `sqlite3`) with versioned migrations (`PRAGMA user_version`)
- Song management: create/edit/delete/search, categories, tags/notes, structured lyric sections, duplicate, recently used, and "Add to Schedule" action; songs can also be edited directly from the Presentation schedule (Edit Song button or double-click), and the Song Editor has Quick Edit, Section Details, and an Edit Song Metadata tab with a title field always visible by default
- Categories: create/rename/delete categories, view the songs in each category, and add songs to a category via a searchable picker
- EasyWorship import (read-only): detects local EasyWorship installs/databases, lets you pick a version/source, previews songs, imports selected/all into local DB (duplicate handling + import history)
- Presentation: schedule-based playlist (add songs via a searchable "Add Songs" dialog with category filtering or from Song Library, remove/reorder schedule entries), slide generation from song sections with a Full lyrics / Labels only slide list view (full lyrics include the section label title; unlabeled sections show the slide number/lyrics and fall back to their first line for labels; when a section is split into multiple slides by Lines/slide, the section appears as a bold colored header in the Slides list with its sub-slide chunks indented underneath (no `(1/2)` numbers), while the live preview and vMix output show the plain section label), previous/next/black-clear, default lines-per-slide control, per-song display line overrides (2, 3, 0 = all lines at once, or any 1–12; saved separately from song lyrics), save/open presentations to a JSON file, and stacked Primary (top) / Secondary (bottom) live output previews in a draggable splitter — each preview can be independently closed/reopened or blanked without affecting the other output
- **Floating Controls** (persistent Picture-in-Picture window): an always-on-top companion window with **+ Add Songs** (add songs to the schedule directly from the floating window), Prev/Next/Clear, independent Primary/Secondary blank toggles, mirrored schedule and grouped/indented slide lists, Compact mode, opacity, and a "Main" button to raise the main window. The Schedule and Slides panels work as a mutually exclusive accordion: opening one collapses the other; picking a song in Schedule opens its Slides, and returning to Schedule highlights the active song for quick switching. Prev/Next and adding songs also jump to Slides. Toggle it from **Floating Controls** in the header; its open/closed state, position, size, opacity, and accordion panel are saved and restored on launch. Closing the main window hides the companion without turning off restore-on-startup.
- Local lyrics server for vMix Browser Input (`/display`, `/display/primary`, `/display/secondary`, `/health`, `/events`) with live updates (no internet/CDN required); both outputs stay synchronized on the same slide with independent appearance settings
- **vMix GT Title output** (optional, off by default): separate `GTTitleOutputAdapter` subscribes to the same presentation signals as the Browser Input server and drives an existing GT Title input through the vMix HTTP API (`SetText`, `OverlayInput{N}In/Out`). Discover GT inputs and their `.Text` fields from vMix status XML, map Lyrics / Song title / Section / Author / slide number and custom fields, save multiple profiles, switch active profile instantly, choose whether **Clear** blanks text only or also hides the overlay, and use Send Title Live / Update Live Title / Show / Hide / Clear / Test Sample Text. Overlay is toggled only when visibility changes, never on routine slide text updates; original `.gtzip` files are never modified
- Settings: **Primary display / Secondary display** selector with an **Enable secondary display** switch (secondary fields are inactive and `/display/secondary` is blank/transparent while disabled), **Copy Primary → Secondary** and **Reset display to defaults** presets, and **General**, **Body**, **Title**, and **Labels** tabs with a live output preview on the right; includes server host/port + copy URL for both displays, target display resolution, customizable safe margins (percent of target resolution), 9-position lyrics placement (top/center/bottom × left/center/right), independent 9-position placement (or "Stack with lyrics") plus left/right percentage offsets for both the song title and section label, show/hide title & section label, font sizes, per-element font color (lyrics, title, label), per-element system-font dropdowns (lyrics font plus title/label font with inherit option), alignment, and transparent background. Every display edit is applied live and saved automatically (debounced; host/port requires restart).

## Requirements
- Windows
- Python 3.11+ (developed/tested with Python 3.13)

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

## Run
```powershell
python -m songbridge
```

## Use with vMix
1. Start the app and open **Settings** to confirm/copy the **Primary** Browser URL (default: `http://127.0.0.1:8765/display`) and, if needed, tick **Enable secondary display** and copy the **Secondary** Browser URL (`http://127.0.0.1:8765/display/secondary`). Existing `/display` Browser Inputs keep working unchanged as Primary (`/display/primary` is also available as an explicit alias).
2. In vMix, add a **Web Browser** / **Browser Input** for each output you want and paste its URL.
3. Open **Presentation**, select a song, and use Next/Previous/Black-Clear. Both browser outputs show the same slide in lockstep. The right-hand side shows **Primary** (top) and **Secondary** (bottom) previews in a resizable splitter; use **Blank** on either panel to temporarily blank just that output, or **Close** to hide a preview panel (the browser output keeps running) and reopen it later from **Show Primary** / **Show Secondary**.
4. Customize each display independently in **Settings**: choose **Primary display** or **Secondary display** at the top (Secondary settings are active only when **Enable secondary display** is ticked), then use the **General**, **Body**, **Title**, and **Labels** tabs while watching that display's live preview on the right. Set the lyrics position (top/center/bottom × left/center/right), place the title and section label independently (any of the same 9 positions) or keep them "Stack with lyrics", toggle title/section visibility, and adjust target resolution, safe margins, font sizes, colors, alignment, font family, and transparent background. Use **Copy Primary → Secondary** to start from the Primary look, or **Reset display to defaults** for either display. Each display renders at its target resolution and scales to fit the browser window; safe margins are percentages of that target resolution. Display style changes apply live to the browser outputs and previews and are saved automatically as you edit — no restart needed. Only server host/port changes apply after restarting the app.
5. Set the default "Lines/slide" on the **Presentation** page (0 = all lines of a section at once). To override it for one song, choose a value in **For this song** and click **Save Display**, or set **Lines / slide** when editing the song in **Song Library**. Only a separate display preference is saved — the song's lyrics and sections are never changed, and re-importing does not reset it.
6. Click **Floating Controls** in the header to open the sticky Picture-in-Picture window. It stays on top while you work in other apps (adjustable with **Always on top** and **Opacity**), lets you add songs to the schedule with **+ Add Songs**, advance slides, blank either output, or pick a song/slide directly, and can be collapsed to a compact bar. **Schedule** and **Slides** are an accordion: selecting a song in **Schedule** switches to its **Slides**, and reopening **Schedule** highlights the active song. It restores automatically at its last position/size on the next launch.

## Use with custom vMix GT Title templates
GT Title output is **disabled by default**; Browser Input keeps working exactly as before, even if GT Title is enabled or vMix is offline.

1. In vMix, enable the HTTP Web API (Settings → Web) and note its address (default `http://127.0.0.1:8088`).
2. Open **vMix GT Titles** in SongBridge, tick **Enable GT Title output**, and click **Discover Inputs**. Select your GT Title input (targeted by its vMix GUID `key`, with cached title/number fallback).
3. Review the discovered `<Field>.Text` names and map SongBridge content to them (Lyrics, Song title, Section / verse label, Author, Slide number, Slide count, plus custom mappings). Manual field-name entry is supported if discovery is unavailable or a field is hidden.
4. Choose the **Overlay channel** (1–8), optional **Mix**, and **Clear behavior** (`Blank mapped text only` for parity with Browser Input, or `Clear also hides the vMix overlay`).
5. Save multiple profiles (e.g. Main Worship Title, Lower Third Lyrics) and switch the active profile instantly from the profile dropdown.
6. Use **Test Sample Text** to verify your mappings. During presentation, every Next/Previous/slide selection/song change/Black-Clear updates both Browser Input and the active GT Title automatically from the same slide payload. Explicit **Send Title Live**, **Update Live Title**, **Show Title**, **Hide Title**, and **Clear Title** buttons are also available.

Only mapped text fields are updated via `SetText`; backgrounds, graphics, fonts, layout, animations, and the original `.gtzip` files are untouched.

## EasyWorship import
1. Open **Import Songs**.
2. The app scans common EasyWorship data locations and lists detected sources (version/profile/Data or Archive).
3. Select a source (or browse to a folder containing `Songs.db` and `SongWords.db`).
4. Click **Load / Preview**, then **Import Selected** or **Import All**.

Notes:
- EasyWorship files are opened **read-only**; the app never modifies EasyWorship databases.
- Support is based on actual DB formats tested (including local EW7/EW8 databases on the development machine). If a DB format differs, use the PoC script to inspect before importing.

## PoC / diagnostics
```powershell
python scripts/easyworship_poc.py "C:\Path\To\EasyWorship\Databases\Data" --report-out report.json
```

## Tests
```powershell
pytest -q
```

## Data locations
- App data (DB/settings/logs): per-user app data directory for SongBridge (via `platformdirs`).
- Default DB: `songbridge.db` in the app data directory.
- GT Title profiles: `gt_title_profiles.json` in the app data directory (separate from `settings.json`).
- On first launch, existing data/settings/logs from the old EasyWorship-vMix Bridge app data folder are migrated automatically.

## Packaging (Windows, optional)
See `How to build application.md` for the full build and distribution guide. Quick build:
```powershell
pip install -e ".[dev,build]"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm SongBridge.spec
```
The built app will be in `dist/SongBridge/` (run `SongBridge.exe` together with its `_internal` folder).

## Known limitations
- Presentation is generated from sections/line chunking (no manual per-slide break editor yet).
- No full two-way sync with EasyWorship; import is one-way into local DB.
- GT Title field discovery relies on vMix's status XML (`/api/`); if a template field does not appear there, enter its `.Text` name manually in the mapping dropdown.
- Packaging/build should be validated on the target Windows machine.
