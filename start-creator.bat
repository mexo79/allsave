@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>nul
if errorlevel 1 goto missing
where ffprobe >nul 2>nul
if errorlevel 1 goto missing
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install -r requirements-creator.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install --upgrade "yt-dlp[default]" gallery-dl
if errorlevel 1 goto fail
start "" http://127.0.0.1:8766
.venv\Scripts\python.exe -m uvicorn creator_api:app --host 127.0.0.1 --port 8766
goto fail
:missing
echo FFmpeg and FFprobe must be installed and on PATH.
:fail
pause

