# EasyWorship–vMix Bridge

Offline-first Windows desktop app for managing worship songs and presenting lyrics to vMix via Browser Input.

## Phase 1 (current)
- PySide6 desktop shell with navigation
- Local SQLite database (stdlib `sqlite3`) with versioned migrations (`PRAGMA user_version`)
- Manual song CRUD + song library (create, edit, delete, search)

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
python -m ewbridge
```

## Test
```powershell
pytest -q
```

## Notes
- App data (DB/settings/logs) is stored in the per-user app data directory by default.
- EasyWorship is an import source only; the app never modifies EasyWorship files.
- vMix integration and EasyWorship import are planned for later phases.
