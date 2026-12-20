@echo off
title Jarvis self-test x3
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [!] Run setup.bat first.
    pause
    exit /b 1
)
echo Runs unproven tests 3 times. Proven ones are skipped, except 2 spot checks (about 5 to 10 minutes).
echo Tip: close the Jarvis window first, and keep the lid open: the laptop stays awake while it runs.
echo.
"venv\Scripts\python.exe" selftest.py --repeat 3 %*
pause
