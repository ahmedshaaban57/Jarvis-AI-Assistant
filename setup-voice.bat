@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   JARVIS voice input setup (talking to Jarvis)
echo.
echo   Downloads, once:
echo     Speech recognition (faster-whisper)    about 150 MB of packages (skipped if installed)
echo     A Whisper model, Arabic+English:
echo        small   about 480 MB   good
echo        turbo   about 1.6 GB   much better hearing (accents, fast talk), a little slower
echo     "Hey Jarvis" wake word (optional)      about 80 MB more
echo.
echo   Everything runs on this laptop afterwards, with no internet.
echo ============================================================
echo.

if not exist venv\Scripts\activate.bat (
    echo [!] Run setup.bat first.
    pause
    exit /b 1
)
call venv\Scripts\activate.bat

choice /c STN /m "Model: S = small (480 MB), T = turbo (1.6 GB, better), N = cancel"
if errorlevel 3 exit /b 0
set MODEL=small
if errorlevel 2 set MODEL=turbo

echo [1/3] Speech recognition packages...
pip install faster-whisper numpy --quiet
if errorlevel 1 (
    echo [!] Install failed. Scroll up for the reason.
    pause
    exit /b 1
)

echo [2/3] Whisper %MODEL% model (the big download)...
pip install --upgrade "faster-whisper>=1.1" --quiet
python -c "from faster_whisper import WhisperModel; WhisperModel('%MODEL%', device='cpu', compute_type='int8', download_root='models/whisper'); print('      model ready')"
if errorlevel 1 echo [!] The model didn't download. Jarvis will offer to download it the first time you press the mic.
python -c "import json,io; p='config.json'; c=json.load(io.open(p,encoding='utf-8')); c['whisper_model']='%MODEL%'; io.open(p,'w',encoding='utf-8').write(json.dumps(c,indent=2,ensure_ascii=False))"
echo       Jarvis will use the %MODEL% model.

echo.
choice /c YN /m "[3/3] Also install the Hey Jarvis wake word (about 80 MB)"
if errorlevel 2 goto done
pip install openwakeword sounddevice --quiet
if errorlevel 1 (
    echo [!] Wake word install failed. Talking with the mic button still works.
    goto done
)
python -c "import openwakeword.utils as u; u.download_models(['hey_jarvis_v0.1']); print('      wake word ready')"

:done
echo.
echo ============================================================
echo   Done. Restart Jarvis, then press the mic button or Ctrl+Space.
echo   Turn on "Hey Jarvis" in the sidebar to start by voice.
echo ============================================================
pause
