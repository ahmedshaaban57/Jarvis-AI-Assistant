@echo off
setlocal
cd /d "%~dp0"
title Jarvis setup

echo ============================================================
echo   JARVIS STUDIO setup
echo   Safe to run again: it only does what is missing.
echo   Downloads: about 90 MB the first time (plus Python, 27 MB,
echo   if it isn't installed yet).
echo ============================================================
echo.
echo Looking for Python...

set "PYEXE="
rem 1) The py launcher that comes with python.org Python
for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%P"
if defined PYEXE if not exist "%PYEXE%" set "PYEXE="

rem 2) python on the PATH. The fake Microsoft Store "python" fails this test.
if not defined PYEXE for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%P"
if defined PYEXE if not exist "%PYEXE%" set "PYEXE="

rem 3) The usual install folders
if not defined PYEXE for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%~D\python.exe" set "PYEXE=%%~D\python.exe"
if not defined PYEXE for /d %%D in ("%ProgramFiles%\Python3*") do if exist "%%~D\python.exe" set "PYEXE=%%~D\python.exe"

rem 4) Not installed: install Python 3.12 for this user (no admin needed)
if not defined PYEXE (
    echo Python isn't installed. Installing Python 3.12 now, about 27 MB...
    winget install --id Python.Python.3.12 -e --scope user --accept-package-agreements --accept-source-agreements
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PYEXE (
    echo.
    echo [!] Python couldn't be installed automatically.
    echo     Install it from python.org ^(tick "Add python.exe to PATH"^),
    echo     then run setup.bat again.
    echo [!] Python not found and winget install failed. > setup-log.txt
    if /i not "%~1"=="nopause" pause
    exit /b 1
)

echo Using Python: %PYEXE%
echo.
"%PYEXE%" "%~dp0install.py"
set "RESULT=%ERRORLEVEL%"
echo.
if /i not "%~1"=="nopause" pause
exit /b %RESULT%
