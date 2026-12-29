# How to Build SongBridge (Windows)

This guide explains how to compile SongBridge into a standalone Windows application with PyInstaller.

## 1. Prerequisites

- Python 3.11+ (developed and built with Python 3.13)
- The project virtual environment (`.venv`) with dependencies installed

From the project root (`C:\Users\INVESTOR CASH\Desktop\SongsExtension`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,build]"
```

To verify the environment before building:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 2. Build the application

Run from the project root:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --name SongBridge --windowed `
  --collect-all PySide6 `
  --collect-all flask_socketio --collect-all socketio --collect-all engineio `
  --collect-all simple_websocket --collect-all bidict `
  --hidden-import engineio.async_drivers.threading `
  --add-data "src/songbridge/ui/styles;songbridge/ui/styles" `
  src/songbridge/__main__.py
```

This writes `SongBridge.spec` and produces a **one-folder** build:

```
dist\SongBridge\
  SongBridge.exe
  _internal\
    python313.dll
    flask_socketio\  socketio\  engineio\  simple_websocket\  bidict\
    ... (Qt plugins, DLLs, styles, and all other bundled modules)
```

To run the built app locally:

```powershell
.\dist\SongBridge\SongBridge.exe
```

### Rebuilding after code changes

Once `SongBridge.spec` exists, rebuilding is simpler and reuses PyInstaller's analysis cache:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm SongBridge.spec
```

**Important:** close any running `SongBridge.exe` before rebuilding — a running exe locks files in `dist\SongBridge\` and the build will fail.

## 3. Distributing / installing the built app

- Copy the **entire `dist\SongBridge\` folder** (both `SongBridge.exe` and `_internal\`). `SongBridge.exe` must always stay next to `_internal\`.
- If you distribute a ZIP, extract the whole ZIP before running; do not launch the exe from inside a ZIP preview.
- If Windows Defender or antivirus removes `python313.dll` or other files, restore them from quarantine and whitelist the `SongBridge` folder, then copy the folder again.
- App data (database, settings, GT Title profiles, logs) is stored per user via `platformdirs`; no manual setup is needed.

## 4. Troubleshooting

| Symptom | Cause / Fix |
| --- | --- |
| `ModuleNotFoundError: No module named 'flask_socketio'` (or `engineio`, `socketio`, `simple_websocket`, `bidict`) | The build omitted the Flask-SocketIO runtime packages. Use the full `--collect-all ...` command above (or regenerate `SongBridge.spec` with those flags) and rebuild. |
| `python313.dll is not found` | Only the `.exe` was copied, or the DLL was quarantined. Copy the whole `dist\SongBridge\` folder with `_internal\python313.dll`, or restore it from AV quarantine. |
| Build fails with "Permission denied" / file in use | A copy of `SongBridge.exe` is still running. Close it (check Task Manager) and rerun the build. |
| `WARNING: Library not found ... fbclient.dll / OCI.dll / MIMAPI64.dll` | Harmless optional Qt SQL driver warnings during packaging; SongBridge uses SQLite and does not need these DLLs. |
| `WARNING: Failed to collect submodules for 'PySide6.scripts.deploy_lib' ... No module named 'project_lib'` | Harmless PyInstaller warning from PySide6's optional deployment helper. |
| Windowed build shows no error details | Build a temporary console version by replacing `--windowed` with `--console` to see the traceback, then fix and rebuild with `--windowed`. |

## 5. Quick reference (commands used for the last successful build)

```powershell
cd "C:\Users\INVESTOR CASH\Desktop\SongsExtension"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm SongBridge.spec
```

The resulting application is at `dist\SongBridge\SongBridge.exe`.
