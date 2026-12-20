---
name: linux-permissions-audit
description: Read-only hardening audit of the permissions on my own machine: sudo rules, SUID/SGID binaries, capabilities (getcap), writable cron and systemd service files, kernel age and outdated packages, each explained as a fix to harden it
---

# Linux permissions audit (read-only, hardening)

## Quick answer
1. Ask which environment first, and wait for his pick: **WSL** (which distro: `wsl -l -v`) or **Kali**. Only a machine he owns. If Kali is a VM Jarvis can't reach, give him the commands to paste and read his output.
2. Run the read-only checks below one at a time with `run_command` (PowerShell, he approves each). For a WSL distro, wrap each one: `wsl -d <distro> -- sh -c "<command>"`.
3. Report each finding as **what it is → why it matters → the hardening fix**. Expected system defaults go in one "normal" line.
4. Change nothing during the audit. Fixes are proposals; he applies each one himself, or asks Jarvis to after a yes.

**Rules:** read-only commands only, no installs, no downloads, no editing during the audit. This is a hardening checklist; it gives no escalation steps.

## Checks
Use `-xdev` so `find` stays on the Linux disk and doesn't crawl the Windows drives under `/mnt/c` in WSL.

1. **Sudo rules.** `sudo -n -l 2>&1` (`-n` never waits for a password; "a password is required" is a fine answer) and `ls -l /etc/sudoers.d`.
   - **Risky:** `NOPASSWD: ALL`, broad wildcards, or rules that let a user run editors, shells or interpreters as root.
   - **Fix:** remove NOPASSWD, limit each rule to the exact command needed, and edit only with `sudo visudo`.
2. **SUID/SGID files.** `find / -xdev -perm -4000 -type f 2>/dev/null` and `find / -xdev -perm -2000 -type f 2>/dev/null`.
   - **Normal:** passwd, su, sudo, mount, umount, chsh, chfn, newgrp, gpasswd, pkexec.
   - **Flag:** anything in /usr/local, /home, /opt or /tmp, and any editor, interpreter or file tool with the bit set.
   - **Fix:** `sudo chmod u-s <file>` (or `g-s`) once he's sure nothing needs it.
3. **File capabilities.** `getcap -r /usr /bin /sbin /opt 2>/dev/null`.
   - **Normal:** `ping` with `cap_net_raw`.
   - **Flag:** `cap_setuid`, `cap_dac_override` or `cap_sys_admin` on general tools or interpreters.
   - **Fix:** `sudo setcap -r <file>`. If getcap is missing, say so and skip it; don't install it.
4. **Cron jobs and services.**
   - **Read:** `ls -l /etc/crontab /etc/cron.d /etc/cron.daily`, `systemctl list-timers 2>/dev/null` (WSL may have no systemd), and `find /etc/cron* /etc/systemd/system /lib/systemd/system -xdev -perm -0002 2>/dev/null` (world-writable).
   - **Check:** any script a root job runs: who owns it, and can others write to it?
   - **Fix:** `sudo chown root:root`, `sudo chmod 644` (755 for scripts), and keep those scripts out of user-writable folders.
5. **World-writable files.** `find /etc /usr/local /opt -xdev -perm -0002 -type f 2>/dev/null`.
   - **Fix:** `sudo chmod o-w <file>`.
6. **Kernel and package age.** `uname -r`, `cat /etc/os-release`, `stat -c %y /var/cache/apt/pkgcache.bin` (last package-list update) and `apt list --upgradable 2>/dev/null | head -20`. That last one reads the local cache only, with no network.
   - **WSL:** the kernel is Microsoft's; mention `wsl --update`, don't run it.
   - **Fix:** update when he chooses to, with `sudo apt update && sudo apt full-upgrade`. That downloads data, so it's his call and not part of the audit.

## Report shape
```
Environment: <distro / Kali>, kernel <x>, packages last updated <date>
Findings (most serious first):
1. <what> - <why it matters> - Fix: <command or change>
Normal / expected: ...
Not checked: <what and why>
```

## Pitfalls
- A finding is a lead, not a verdict: say what you saw and why it matters.
- Don't paste a whole `find` output; group the expected files, list only the unusual ones.
- Never run `sudo` without `-n` through run_command: a password prompt would hang it.
