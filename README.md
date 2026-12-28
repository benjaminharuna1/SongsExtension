# SongBridge

Offline-first Windows desktop app for managing worship songs and presenting lyrics to vMix via a local Browser Input source.

## Current status (implemented)
- PySide6 desktop app (dark UI) with top header navigation: Presentation, Song Library, Import Songs, Categories, Settings; opens directly on the Presentation page
- Local SQLite database (stdlib `sqlite3`) with versioned migrations (`PRAGMA user_version`)
- Song management: create/edit/delete/search, categories, tags/notes, structured lyric sections, duplicate, recently used, and "Add to Schedule" action; songs can also be edited directly from the Presentation schedule (Edit Song button or double-click), and the Song Editor has Quick Edit, Section Details, and an Edit Song Metadata tab with a title field always visible by default
- Categories: create/rename/delete categories, view the songs in each category, and add songs to a category via a searchable picker
- EasyWorship import (read-only): detects local EasyWorship installs/databases, lets you pick a version/source, previews songs, imports selected/all into local DB (duplicate handling + import history)
- Presentation: schedule-based playlist (add songs via a searchable "Add Songs" dialog with category filtering or from Song Library, remove/reorder schedule entries), slide generation from song sections with a Full lyrics / Labels only slide list view (full lyrics include the section label title; unlabeled sections show the slide number/lyrics and fall back to their first line for labels), previous/next/black-clear, default lines-per-slide control, per-song display line overrides (2, 3, 0 = all lines at once, or any 1–12; saved separately from song lyrics), save/open presentations to a JSON file, and a live output preview rendered from the same display page as the vMix output
- Local lyrics server for vMix Browser Input (`/display`, `/health`, `/events`) with live updates (no internet/CDN required)
- Settings: grouped into **General**, **Body**, **Title**, and **Labels** tabs with a live output preview on the right; includes server host/port + copy URL, target display resolution, customizable safe margins (percent of target resolution), 9-position lyrics placement (top/center/bottom × left/center/right), independent 9-position placement (or "Stack with lyrics") plus left/right percentage offsets for both the song title and section label, show/hide title & section label, font sizes, per-element font color (lyrics, title, label), per-element system-font dropdowns (lyrics font plus title/label font with inherit option), alignment, and transparent background. Every display edit is applied live and saved automatically (host/port requires restart).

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
1. Start the app and open **Settings** to confirm/copy the Browser URL (default: `http://127.0.0.1:8765/display`).
2. In vMix, add a **Web Browser** / **Browser Input** and paste the URL.
3. Open **Presentation**, select a song, and use Next/Previous/Black-Clear. The browser output updates live.
4. Customize appearance in **Settings** using the **General**, **Body**, **Title**, and **Labels** tabs while watching the live preview on the right: set the lyrics position (top/center/bottom × left/center/right), place the title and section label independently (any of the same 9 positions) or keep them "Stack with lyrics", toggle title/section visibility, and adjust target resolution, safe margins, font sizes, colors, alignment, font family, and transparent background. The display renders at the target resolution and scales to fit the browser window; safe margins are percentages of that target resolution. Display style changes apply live to the vMix output and previews and are saved automatically as you edit — no restart needed. Only server host/port changes apply after restarting the app.
5. Set the default "Lines/slide" on the **Presentation** page (0 = all lines of a section at once). To override it for one song, choose a value in **For this song** and click **Save Display**, or set **Lines / slide** when editing the song in **Song Library**. Only a separate display preference is saved — the song's lyrics and sections are never changed, and re-importing does not reset it.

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
- On first launch, existing data/settings/logs from the old EasyWorship-vMix Bridge app data folder are migrated automatically.

## Packaging (Windows, optional)
```powershell
pip install -e ".[dev,build]"
pyinstaller --noconfirm --clean --name SongBridge --windowed --collect-all PySide6 --add-data "src/songbridge/ui/styles;songbridge/ui/styles" src/songbridge/__main__.py
```
The built app will be in `dist/SongBridge/`.

## Known limitations
- Presentation is generated from sections/line chunking (no manual per-slide break editor yet).
- No full two-way sync with EasyWorship; import is one-way into local DB.
- vMix control is via Browser Input output (no vMix API control yet).
- Packaging/build should be validated on the target Windows machine.
