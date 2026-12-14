@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install --upgrade "yt-dlp[default]" gallery-dl
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m gallery_dl --version
.venv\Scripts\python.exe -m yt_dlp --version
echo Download engines updated.
exit /b 0
:fail
echo Update failed. Check the messages above.
exit /b 1
