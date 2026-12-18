@echo off
title Junry Studio runner - install
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Installing Python...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo Python is installed. Close this window and double-click "1 Install.bat" again.
  pause
  exit /b
)
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
py -m playwright install chromium
echo.
echo Done. Now double-click "2 Start runner.bat".
pause
