@echo off
cd /d "%~dp0"
if exist "dist\ncm-watch.exe" (
  start "" "dist\ncm-watch.exe"
  exit /b 0
)
python ncm_watch.py --foreground
pause
