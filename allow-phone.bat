@echo off
REM ==========================================================================
REM  Jarvis - allow phone and editor access from your Tailscale devices only
REM  Your phone or other laptop can't reach Jarvis until Windows allows incoming
REM  connections on Jarvis's port. This adds one rule: TCP 8780, and only from
REM  Tailscale addresses (100.64.0.0/10), so other devices on any Wi-Fi are
REM  still blocked. Jarvis itself also asks for your passphrase.
REM  Double-click it once. It will ask for admin (needed to change the
REM  firewall), then you're done. If you set another "port" in config.json,
REM  change 8780 below to match.
REM ==========================================================================

REM --- re-launch as administrator if we're not already ---
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Asking for administrator access ^(needed to change the firewall^)...
  powershell -Command "Start-Process '%~f0' -Verb RunAs"
  exit /b
)

echo.
echo  Allowing Jarvis access from your Tailscale devices only...
echo.

REM --- remove the old rule (port 8765, any private network), then add the Tailscale-only one ---
netsh advfirewall firewall delete rule name="Jarvis phone access" >nul 2>&1
netsh advfirewall firewall add rule name="Jarvis phone access" dir=in action=allow protocol=TCP localport=8780 remoteip=100.64.0.0/10 profile=any

echo.
if %errorlevel% equ 0 (
  echo  Windows now allows TCP 8780, only from your Tailscale devices.
  echo.
  echo  Turn on phone access in Jarvis and use the Tailscale address it shows.
  echo  Enter your passphrase when asked.
) else (
  echo  Something went wrong adding the rule. Tell Claude what this window shows.
)
echo.
pause