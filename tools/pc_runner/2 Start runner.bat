@echo off
title Junry Studio runner
cd /d "%~dp0"
set "PY="
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY for /d %%D in ("%ProgramFiles%\Python3*") do if exist "%%D\python.exe" set "PY=%%D\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py"
if not defined PY (
  echo Python was not found. Double-click "1 Install.bat" first.
  pause
  exit /b
)
:again
"%PY%" runner.py
if %errorlevel%==3 exit /b
echo.
echo The runner stopped. It starts again in 15 seconds. Close this window to turn it off.
timeout /t 15 /nobreak >nul
goto again
