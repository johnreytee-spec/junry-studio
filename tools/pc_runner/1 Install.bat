@echo off
title Junry Studio runner - install
cd /d "%~dp0"
call :findpy
if not defined PY (
  echo Installing Python...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  call :findpy
)
if not defined PY (
  echo Python is installed. Close this window and double-click "1 Install.bat" again.
  pause
  exit /b
)
echo Using Python: %PY%
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -r requirements.txt
"%PY%" -m playwright install chromium
echo.
echo Done. Now double-click "2 Start runner.bat".
pause
exit /b

:findpy
set "PY="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY for /d %%D in ("%ProgramFiles%\Python3*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py"
exit /b
