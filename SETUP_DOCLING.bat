@echo off
setlocal
pushd "%~dp0"
set "JARVIS_DOCLING_PY=venv\Scripts\python.exe"
set "JARVIS_DOCLING_DATA=data\models\docling"
set "JARVIS_DOCLING_BEFORE=0"
set "JARVIS_DOCLING_STATUS=0"

if not exist "%JARVIS_DOCLING_PY%" (
  echo Jarvis's Python environment was not found. Run this from the installed Jarvis folder.
  goto failed
)
for /f "delims=" %%B in ('venv\Scripts\python.exe -B -m core.lecture_docling "data\models\docling" --size') do set "JARVIS_DOCLING_BEFORE=%%B"

echo Installing Docling into this Jarvis environment.
"%JARVIS_DOCLING_PY%" -m pip install docling
if errorlevel 1 goto failed
if not exist "venv\Scripts\docling-tools.exe" (
  echo The Docling model download command was not installed.
  goto failed
)

echo Downloading Docling models to %JARVIS_DOCLING_DATA%.
"venv\Scripts\docling-tools.exe" models download --output-dir "%JARVIS_DOCLING_DATA%"
if errorlevel 1 goto failed

echo Checking Docling on a generated PDF with networking disabled.
"%JARVIS_DOCLING_PY%" -B -m core.lecture_docling "%JARVIS_DOCLING_DATA%" --smoke "%JARVIS_DOCLING_BEFORE%"
if errorlevel 1 goto failed
goto done

:failed
set "JARVIS_DOCLING_STATUS=1"
echo Docling setup did not finish. Look above for the error.

:done
pause
popd
exit /b %JARVIS_DOCLING_STATUS%
