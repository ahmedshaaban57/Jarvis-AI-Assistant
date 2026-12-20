@echo off
setlocal
title Fix Ollama on the RTX 50-series
cd /d "%~dp0"
set "LOG=%~dp0fix-ollama-log.txt"
set "OLLAMA_APP=%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"

echo ============================================================
echo   Fixes "CUDA error: shared object initialization failed",
echo   a known Ollama bug on RTX 50-series laptops when memory is
echo   tight. CUDA will load its GPU code at startup instead of on
echo   first use. No download. Safe to run again.
echo ============================================================
echo.
echo Fix run %DATE% %TIME% > "%LOG%"

echo [1/4] Saving the setting CUDA_MODULE_LOADING=EAGER for your user...
setx CUDA_MODULE_LOADING EAGER >> "%LOG%" 2>&1
set "CUDA_MODULE_LOADING=EAGER"

echo [2/4] Restarting Ollama...
taskkill /IM "ollama app.exe" /F >nul 2>&1
taskkill /IM llama-server.exe /F >nul 2>&1
taskkill /IM ollama.exe /F >nul 2>&1
timeout /t 3 /nobreak >nul
if not exist "%OLLAMA_APP%" (
    echo [!] Can't find Ollama at %OLLAMA_APP%
    echo [!] Ollama app not found >> "%LOG%"
    goto end
)
start "" "%OLLAMA_APP%"

echo [3/4] Waiting for Ollama to start...
for /l %%i in (1,1,40) do (
    curl.exe -s -o nul http://127.0.0.1:11434/api/version && goto ready
    timeout /t 1 /nobreak >nul
)
echo [!] Ollama didn't start within 40 seconds.
echo [!] Ollama did not start >> "%LOG%"
goto end

:ready
echo [4/4] Loading shosho the same way Jarvis does (up to a minute)...
> "%TEMP%\jarvis-gpu-test.json" echo {"model":"shosho","prompt":"Reply with the single word OK.","stream":false,"think":false,"options":{"num_ctx":16384}}
curl.exe -s -m 240 http://127.0.0.1:11434/api/generate -d @"%TEMP%\jarvis-gpu-test.json" > "%TEMP%\jarvis-gpu-out.json"
type "%TEMP%\jarvis-gpu-out.json" >> "%LOG%"
echo. >> "%LOG%"
findstr /c:"\"response\"" "%TEMP%\jarvis-gpu-out.json" >nul
if errorlevel 1 (
    echo.
    echo [!] It still failed. Tell Claude "check the log" and it will read
    echo     fix-ollama-log.txt and try the next fix.
    echo RESULT: FAILED >> "%LOG%"
) else (
    echo.
    echo  WORKS. shosho loaded on the graphics card and answered.
    echo  Go back to Jarvis and ask again. You don't need to restart Jarvis.
    echo RESULT: WORKS >> "%LOG%"
)
curl.exe -s http://127.0.0.1:11434/api/ps >> "%LOG%" 2>&1

:end
echo.
pause
