@echo off
cd /d "%~dp0"
if exist "dist\nowtune.exe" (
  start "" "dist\nowtune.exe"
  exit /b 0
)
python nowtune.py --foreground
pause
