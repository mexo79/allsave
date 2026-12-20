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
.venv\Scripts\python.exe -c "import fastapi, uvicorn, yt_dlp, gallery_dl, python_multipart; import creator_api" >nul 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements-creator.txt
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe run_local.py
if errorlevel 1 goto fail
exit /b 0
:missing
echo FFmpeg and FFprobe must be installed and on PATH.
:fail
pause

