---
name: windows-troubleshooting
description: "Diagnose and fix common Windows 11 problems: no internet (Wi-Fi/wifi connected but no internet), DNS, slow PC, stuck or broken update, corrupted system files, drivers, winget errors."
---

# Windows 11 troubleshooting

Check before changing anything: run the "look" commands first and explain what they show.

## No internet or some sites fail
1. Look: `Test-NetConnection 1.1.1.1 -Port 53` (internet) and `Resolve-DnsName example.com` (DNS).
2. If the IP works but names don't: `ipconfig /flushdns`, then try again.
3. Wi-Fi details: `netsh wlan show interfaces` (signal, band, adapter).
4. Last resort (needs admin, resets network adapters, reboot after): `netsh winsock reset`.
5. Address 169.254.x.x (APIPA) = no DHCP lease: `ipconfig /release`, `ipconfig /renew`, then restart the router.

## Slow laptop
1. `Get-Process | Sort-Object CPU -Descending | Select-Object -First 10 Name, CPU, WS`
2. Free space: `Get-Volume C`. Below about 15% free slows things down.
3. GPU busy or hot: `nvidia-smi`. Ollama keeps the model loaded 30 minutes; `ollama stop shosho` frees it.

## Corrupted system files or failed updates (admin, takes 10 to 20 minutes)
1. `DISM /Online /Cleanup-Image /RestoreHealth`
2. `sfc /scannow`
Run in that order. Explain the result line at the end.

## Drivers
- List problem devices: `Get-PnpDevice -Status ERROR`
- For the RTX 5050, update through the NVIDIA app, not Windows Update.
- For ASUS chipset/BIOS, use MyASUS or Armoury Crate.

## winget
"Failed when searching source: msstore" (0x8a15005e): `winget source reset --force` (admin), or skip the Store source: `winget install --source winget NAME`.

Never suggest registry cleaners, "debloat" scripts from the internet, or disabling Defender.
