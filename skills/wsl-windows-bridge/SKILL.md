---
name: wsl-windows-bridge
description: Fix WSL/Ubuntu on Windows: slow /mnt/c, paths (wslpath), line endings (^M), DNS, localhost, 0x80370102
---

# WSL and Windows together

Run Linux commands with `wsl -e bash -lc 'COMMAND'` (single quotes stop PowerShell touching `$`). Use `bash -lc` for pipes and `&&`. Look first, change second, and tell Ahmed before anything with `sudo`.

## What is installed
- `wsl --list --verbose` shows each distro, running or stopped, WSL 1 or 2. `wsl --status` shows the default.
- `wsl -d Ubuntu -e bash -lc 'pwd'` picks a distro by name.
- `wsl --shutdown` stops every distro and the WSL 2 VM. It also ends any WSL command Jarvis is running, so do it last.

## Slow files
`/mnt/c` is the Windows drive. Linux tools (git, npm, pip) are slow there. Keep Linux projects in the Linux home (`~/project`), not `/mnt/c/Users/...`. Keep files for Windows tools on the Windows drive. `explorer.exe .` (from Linux) opens a folder in Explorer; `\\wsl$` in Explorer shows Linux files.

## Paths
- `wslpath 'C:\Users\Ahmed\x'` gives `/mnt/c/Users/Ahmed/x`.
- `wslpath -w ~/project` gives the Windows path. Quote paths with spaces.
- Arguments to `wsl ...` need Linux-style paths.

## Windows programs and Linux programs
- From Linux: `explorer.exe .`, `ipconfig.exe`, `cmd.exe /C dir`. Keep the `.exe`. CMD built-ins need `cmd.exe /C`.
- From PowerShell: `wsl ls -la`, `wsl ls | findstr git`, `dir | wsl grep git`.

## Line endings (CRLF vs LF)
Signs: `/bin/bash^M: bad interpreter`, `$'\r': command not found`. Windows saved the file with CRLF.
1. Check: `file script.sh` says "CRLF line terminators", or `cat -A script.sh | head -3` shows `^M`.
2. Fix: `dos2unix script.sh` (`sudo apt install dos2unix`), or `sed -i 's/\r$//' script.sh`.
3. Stop it coming back: save as LF in the editor; in WSL git use `git config --global core.autocrlf input`; add `*.sh text eol=lf` to `.gitattributes`.

## DNS: "Temporary failure in name resolution"
Look: `wsl -e bash -lc 'cat /etc/resolv.conf; ping -c1 1.1.1.1; ping -c1 example.com'`. The IP works but the name fails, so it is DNS (often a VPN).
1. Add to `/etc/wsl.conf` (needs sudo): `[network]` then `generateResolvConf=false`.
2. `sudo rm /etc/resolv.conf`, then create it with `nameserver 1.1.1.1` (or the VPN's DNS from `ipconfig.exe /all`; three servers at most).
3. In PowerShell run `wsl --shutdown`, then open Ubuntu again.
Undo: remove those two lines, `sudo rm /etc/resolv.conf`, `wsl --shutdown`.

## localhost and ports
- A server in WSL 2 is normally reachable from Windows at `http://localhost:PORT`. Check it is listening: `ss -ltn`.
- If not, try the distro's IP: `wsl hostname -I` (capital I).
- From WSL to Windows (NAT mode): `ip route show | grep -i default | awk '{print $3}'`.
- Phones or other PCs need the app on `0.0.0.0`, a Windows firewall rule, and either `netsh interface portproxy` or mirrored mode (Windows 11 22H2+: `networkingMode=mirrored` under `[wsl2]` in `%UserProfile%\.wslconfig`, then `wsl --shutdown`).

## Error 0x80370102
"The virtual machine could not be started because a required feature is not installed."
1. Virtual Machine Platform (admin PowerShell, then restart): `dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart`
2. `bcdedit /enum | findstr -i hypervisorlaunchtype`. If it says Off: `bcdedit /set hypervisorlaunchtype Auto`, restart.
3. Virtualization in the BIOS/UEFI (Intel VT-x or AMD-V/SVM). **Ahmed does this himself at boot; Jarvis cannot see or change the BIOS.** Task Manager, Performance, CPU shows "Virtualization: Enabled" when it is on.
Old VirtualBox or VMware can also clash; update them.

SOURCES: learn.microsoft.com/windows/wsl/ (troubleshooting, wsl-config, filesystems, interop, networking, basic-commands, install), checked 2026-12-10. wslpath, dos2unix and git autocrlf are standard tools, not covered by those pages.
