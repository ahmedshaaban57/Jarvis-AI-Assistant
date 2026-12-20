@echo off
REM ==========================================================================
REM  Jarvis - allow phone access on your private home network
REM  Your phone can't reach Jarvis until Windows allows incoming connections
REM  on port 8765 on the Windows Private network profile. This adds one rule.
REM  Double-click it once. It will ask
REM  for admin (that's required to change the firewall), then you're done.
REM ==========================================================================

REM --- re-launch as administrator if we're not already ---
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Asking for administrator access ^(needed to change the firewall^)...
  powershell -Command "Start-Process '%~f0' -Verb RunAs"
  exit /b
)

echo.
echo  Allowing Jarvis phone access on private home networks only...
echo.

REM --- remove an old copy of the rule, then add a Private profile rule ---
netsh advfirewall firewall delete rule name="Jarvis phone access" >nul 2>&1
netsh advfirewall firewall add rule name="Jarvis phone access" dir=in action=allow protocol=TCP localport=8765 profile=private

echo.
if %errorlevel% equ 0 (
  echo  Windows now allows TCP 8765 on the Private network profile.
  echo  This rule does not apply on Public Wi-Fi.
  echo.
  echo  Enable phone access in Jarvis and use the displayed address.
  echo  Connect from your home network and enter your passphrase.
) else (
  echo  Something went wrong adding the rule. Tell Claude what this window shows.
)
echo.
pause
