@echo off
setlocal
rem ============================================================
rem  Rebuild the desktop GUI as a single-file exe.
rem  --noconsole: double-click opens an independent app window
rem  (no command-line window). Requires Python 3.8+ with pip;
rem  PyInstaller is installed automatically on first run.
rem  The app embeds WebView2 (Win11 built-in) via pywebview.
rem ============================================================
cd /d "%~dp0"

echo [1/4] Installing/upgrading PyInstaller...
python -m pip install --disable-pip-version-check -q -U pyinstaller
if errorlevel 1 goto :fail

echo [2/4] Installing/upgrading pywebview (WebView2 backend)...
python -m pip install --disable-pip-version-check -q -U pywebview
if errorlevel 1 goto :fail

echo [3/4] Building exe...
python -m PyInstaller --onefile --noconsole --clean --noupx ^
  --name "一键迁移工具" ^
  --distpath dist ^
  --workpath build ^
  --hidden-import webview.platforms.edgechromium ^
  --collect-all clr_loader ^
  web\app.py
if errorlevel 1 goto :fail

echo [4/4] Copying exe to project root...
copy /y "dist\一键迁移工具.exe" "一键迁移工具.exe" >nul
if errorlevel 1 goto :fail

echo [3/3] Copying exe to project root...
copy /y "dist\一键迁移工具.exe" "一键迁移工具.exe" >nul
if errorlevel 1 goto :fail

echo.
echo ============================================================
echo   Done! Double-click "一键迁移工具.exe" to open the app.
echo   Keep it in the project root next to config/ scripts/
echo   compose/ web/ so it can find its resources.
echo ============================================================
pause
exit /b 0

:fail
echo.
echo [ERROR] Build failed. See messages above.
pause
exit /b 1
