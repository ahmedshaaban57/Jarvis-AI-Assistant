---
name: nmap-lab-recon
description: Step-by-step reconnaissance of a lab VM or CTF box with nmap, from host discovery to service versions, saving results for /lab.
---

# Lab recon with nmap

Only for Ahmed's own lab (VirtualBox host-only 192.168.56.0/24, NAT 10.0.2.0/24) or CTF
targets he is authorised to test. If the target isn't private or in the /lab scope, stop and say so.

## Steps
1. Find live hosts (fast, no port scan):
   `nmap -sn 192.168.56.0/24`
2. All TCP ports on the target, quickly:
   `nmap -p- --min-rate 2000 -T4 -oA full_ports TARGET`
   If it says "Host seems down", add `-Pn` (many lab hosts block ping).
3. Versions and default scripts on the open ports only:
   `nmap -sV -sC -p PORTS -oA services TARGET`
   PORTS is the open ports from step 2, comma-separated, like `-p 22,80,445`. nmap can't read a
   port list from a file, so never write `-p @file`. Before step 2 has run, say "the open ports
   from the first scan" instead of guessing them.
4. Load the XML into the notebook: drop `services.xml` into the Jarvis window, or
   `/lab import services.xml`. Then `/lab next` for ideas.
5. UDP top ports, only if TCP found little (slow):
   `nmap -sU --top-ports 50 TARGET`

## Pitfalls on Windows
- `-sS` and `-O` need Jarvis run as administrator. Without admin use `-sT` (connect scan).
- "Failed to open device" or no results at all: Npcap is missing; reinstall nmap with
  `winget install --id Insecure.Nmap -e --force`.
- VirtualBox host-only targets are only reachable from the host-only adapter; check the VM's
  network setting if nothing answers.
- Always save with `-oA name` so results can be imported and compared later.
