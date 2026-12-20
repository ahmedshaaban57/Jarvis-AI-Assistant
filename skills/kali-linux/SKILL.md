---
name: kali-linux
description: Fix Kali Linux: apt errors, missing packages or keys, tools, WSL2 Win-KeX, network, port 22 connection refused
---

# Kali Linux fixes

## Quick answer
- **"E: Unable to locate package NAME":** (1) `sudo apt update` first; (2) check the sources: `/etc/apt/sources.list.d/kali.sources` (Kali 2026.2+) or `/etc/apt/sources.list` must point at `http.kali.org` with suite `kali-rolling` (one-line form: `deb http://http.kali.org/kali kali-rolling main contrib non-free non-free-firmware`); a wrong mirror or suite is the usual fault; (3) `apt-cache search NAME` / `apt-cache policy NAME` in case the name differs, then install it from the Kali repository, e.g. via a metapackage like `kali-tools-web`. Never from random websites, snap or pip. Burp Suite IS in the Kali repo (`sudo apt install burpsuite`): "Unable to locate" means stale package lists or wrong sources, not a missing package.
- **Key errors (NO_PUBKEY, EXPKEYSIG):** `sudo wget https://archive.kali.org/archive-keyring.gpg -O /usr/share/keyrings/kali-archive-keyring.gpg`, then `sudo apt update`.
- **"Kept back":** `sudo apt full-upgrade`, not `upgrade`.
- **Missing tools:** `sudo apt install -y kali-linux-default` (or `kali-linux-headless`, `kali-linux-large`).
- **`ssh: connect to host X port 22: Connection refused` (ping works):** the target is up but nothing listens on port 22: the SSH server (openssh-server, `sshd`) isn't installed or isn't running on the TARGET, not on Kali. On the target: `sudo systemctl status ssh`; if missing, `sudo apt install openssh-server`, then `sudo systemctl enable --now ssh`; check it listens with `sudo ss -tlnp | grep :22`, and the firewall (`sudo ufw status`). From Kali, `nmap -p 22 TARGET` shows `closed`. A timeout instead of "refused" means a firewall or the wrong network adapter.

## Where it runs
Kali in WSL: `wsl -d kali-linux -u root -e bash -lc 'COMMAND'` (root, so no sudo password). Kali in VirtualBox: Jarvis can't reach it; give Ahmed the commands to paste. Look first, change second.

## Sources: details
The normal deb822 file:
```
Types: deb
URIs: http://http.kali.org/kali/
Suites: kali-rolling
Components: main contrib non-free non-free-firmware
Signed-By: /usr/share/keyrings/kali-archive-keyring.gpg
```
Back up with `cp` before editing. `sudo apt modernize-sources` converts the old file. If rolling is broken, `kali-last-snapshot` is the safer quarterly suite: `sudo sed -i 's/^Suites: .*/Suites: kali-last-snapshot/' /etc/apt/sources.list.d/kali.sources`, then `sudo apt update`. Keys: only from archive.kali.org, then `sudo apt full-upgrade` so the keyring package stays current.

## Other apt trouble
- Kept back: read the REMOVED list; if it is huge, wait a few days. One held package: `sudo apt install NAME`.
- "Trying to overwrite": retry; then add `-o dpkg::options::="--force-overwrite"`.
- Debian general: "dpkg was interrupted" → `sudo dpkg --configure -a`, then `sudo apt --fix-broken install`. "Could not get lock": another apt runs; wait, check `ps aux | grep -E 'apt|dpkg'`; never delete the lock files. If that process is really stuck: `sudo kill PID`, then `sudo dpkg --configure -a`.

## Kali in WSL
- `wsl --install kali-linux`; `wsl --list --verbose` should show VERSION 2 (`wsl --set-version kali-linux 2`). Start: `wsl --distribution kali-linux`.
- Desktop: `sudo apt install -y kali-win-kex`, then `kex --win -s`, `kex --sl -s` or `kex --esm --ip -s` (the command is `kex`). From PowerShell: `wsl -d kali-linux kex --win -s`.
- DNS, `/mnt/c` and 0x80370102 belong to the `wsl-windows-bridge` skill.

## Network checks (inside Kali)
`ip -br a`, `ip route`, `ping -c 3 1.1.1.1` (internet), `ping -c 3 kali.org` (DNS), `cat /etc/resolv.conf`. IP works but the name fails: DNS. Nothing pings: check the VM's adapter. VirtualBox NAT (10.0.2.x) reaches the internet; host-only (192.168.56.x) does not, so apt needs NAT or bridged.

SOURCES: kali.org/docs (handling-common-apt-errors, kali-apt-sources, gpgkey-expiry, metapackages, wsl-preparations, win-kex), kali.org/tools/kali-meta; checked 2026-12-10.
