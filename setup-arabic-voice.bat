@echo off
REM ==========================================================================
REM  Jarvis - set up the good Egyptian Arabic voice
REM  Online: Microsoft's natural ar-EG voice (tiny data per reply).
REM  Offline: your Windows Arabic voice, used automatically when there's no net.
REM  Run this once, then restart Jarvis.
REM ==========================================================================
cd /d "%~dp0"

echo.
echo  Installing the online Egyptian voice (edge-tts + miniaudio)...
echo.
call venv\Scripts\python -m pip install --disable-pip-version-check edge-tts miniaudio

echo.
call venv\Scripts\python -c "import edge_tts, miniaudio; print('  OK - online Egyptian voice ready.')" 2>nul || echo  Install didn't complete - check your internet and run this again.

echo.
echo  For OFFLINE Arabic (when there's no internet), Windows needs an Arabic voice:
echo    Settings - Time ^& Language - Language ^& region - add Arabic (Egypt),
echo    then under it: Language options - Speech. If it's not there, offline Arabic
echo    stays silent and Jarvis uses the online voice instead.
echo.
echo  Done. Close and reopen Jarvis.
echo.
pause
