@echo off
title Jarvis self-test (full)
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo [!] Run setup.bat first.
    pause
    exit /b 1
)
echo Runs EVERY test 3 times, including the proven ones (about 30 to 40 minutes).
echo Use it after big changes. For everyday checks use selftest-3x.bat (faster).
echo Tip: close the Jarvis window first, and keep the lid open.
echo.
"venv\Scripts\python.exe" selftest.py --repeat 3 --full %*
pause
