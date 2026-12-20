@echo off
title Jarvis self-test
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [!] Run setup.bat first.
    pause
    exit /b 1
)
echo Tip: close the Jarvis window first, and keep the lid open: the laptop stays awake while it runs.
echo.
"venv\Scripts\python.exe" selftest.py %*
pause
