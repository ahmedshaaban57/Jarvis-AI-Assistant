@echo off
title Jarvis online check
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [!] Run setup.bat first.
    pause
    exit /b 1
)
echo Checking each online AI service. This takes about a minute. No keys are shown or saved.
echo.
"venv\Scripts\python.exe" diagnose_online.py
pause
