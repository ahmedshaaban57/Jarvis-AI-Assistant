@echo off
title Jarvis Studio
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo Jarvis isn't set up yet, so setup runs first. This happens once.
    echo.
    call "%~dp0setup.bat" nopause
)
if not exist "venv\Scripts\python.exe" (
    echo.
    echo [!] Setup didn't finish, so Jarvis can't start yet.
    echo     The reason is at the end of setup-log.txt in this folder.
    pause
    exit /b 1
)
"venv\Scripts\python.exe" launcher.py %*
pause
