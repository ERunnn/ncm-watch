@echo off
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v nowtune /f >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v ncm-watch /f >nul 2>&1
if %errorlevel%==0 (
  echo Removed autostart entry.
) else (
  echo No autostart entry found.
)
pause
