@echo off
chcp 65001 >nul
cd /d "%~dp0"

python -m PyInstaller --version >nul 2>&1
if %errorlevel%==0 goto build_py
py -3.12 -m PyInstaller --version >nul 2>&1
if %errorlevel%==0 goto build_launcher
echo PyInstaller not found. Install it with: python -m pip install pyinstaller
pause
exit /b 1

:build_py
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name ncm-watch --icon "assets\ncm-watch.ico" --paths vendor --add-data "compat;compat" --add-data "assets\icon32.b64;assets" --add-data "assets\qr_wechat.png;assets" --add-data "assets\qr_alipay.png;assets" --add-data "vendor\music_unlock\assets;music_unlock/assets" --add-binary "lib\libsndfile_x64.dll;lib" --exclude-module rich --exclude-module markdown_it --exclude-module mdurl --exclude-module pygments --exclude-module PIL ncm_watch.py
goto copy_config

:build_launcher
py -3.12 -m PyInstaller --noconfirm --clean --onefile --noconsole --name ncm-watch --icon "assets\ncm-watch.ico" --paths vendor --add-data "compat;compat" --add-data "assets\icon32.b64;assets" --add-data "assets\qr_wechat.png;assets" --add-data "assets\qr_alipay.png;assets" --add-data "vendor\music_unlock\assets;music_unlock/assets" --add-binary "lib\libsndfile_x64.dll;lib" --exclude-module rich --exclude-module markdown_it --exclude-module mdurl --exclude-module pygments --exclude-module PIL ncm_watch.py

:copy_config
if errorlevel 1 goto failed
copy /Y config.json dist\config.json >nul
echo Built: dist\ncm-watch.exe  (+ dist\config.json)
goto done

:failed
echo Build failed.
pause
exit /b 1

:done
pause
