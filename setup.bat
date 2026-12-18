@echo off
setlocal
cd /d "%~dp0"
echo [1/4] Creating virtual environment...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.10+ not found. Install it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)
echo [2/4] Installing packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt -q || (echo Install failed. & pause & exit /b 1)
echo [3/4] Checking agy CLI login...
set "AGY=agy"
where agy >nul 2>nul || set "AGY=%LOCALAPPDATA%\agy\bin\agy.exe"
"%AGY%" usage
if errorlevel 1 (
  echo.
  echo !! agy is not installed or not signed in.
  echo    Install: https://antigravity.google/docs/cli/install
  echo    Then run "agy login" and run this setup again.
)
echo.
echo [4/4] Done. Add this block inside "mcpServers" in claude_desktop_config.json
echo       (Claude Desktop: Settings - Developer - Edit Config):
echo.
".venv\Scripts\python.exe" print_config.py
echo.
pause
