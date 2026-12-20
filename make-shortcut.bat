@echo off
setlocal
cd /d "%~dp0"
echo ============================================================
echo   Jarvis shortcut on the Desktop (with the Jarvis icon)
echo ============================================================
set "HERE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Jarvis.lnk'));" ^
  "$s.TargetPath=Join-Path $env:WINDIR 'System32\cmd.exe'; $s.Arguments='/c \"%HERE%run.bat\"';" ^
  "$s.WorkingDirectory='%HERE%'; $s.IconLocation='%HERE%ui\jarvis.ico,0'; $s.WindowStyle=7;" ^
  "$s.Description='Jarvis, my assistant'; $s.Save(); Write-Host ('  Made: ' + (Join-Path $d 'Jarvis.lnk'))"
if errorlevel 1 (
    echo [!] Couldn't make the shortcut. Scroll up for the reason.
    pause
    exit /b 1
)
echo.
echo   To put it on the taskbar: right-click Jarvis on the Desktop,
echo   Show more options, Pin to taskbar.
echo   (The black window starts minimised; closing it closes Jarvis.)
echo ============================================================
pause
