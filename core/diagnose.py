"""
Live diagnostics — the logic for Jarvis checking a command problem on the real machine.

When you paste a "not recognized" error, or type a command that looks like a typo, Jarvis runs a couple
of SAFE, read-only checks on your PC (Get-Command, Test-Path) and answers from what it actually finds —
instead of guessing. This module is the pure decision logic (what to check, and how to word the verdict);
server.py runs the commands. Keeping it pure makes it testable anywhere.

The headline case it fixes: you type `ipcongih`, Jarvis confirms `ipcongih` doesn't exist but `ipconfig`
does, and tells you it's a two-letter typo — instead of "install the ipcongih tool."
"""

import difflib
import re

from core.fixer import NOT_FOUND, known_commands

SAFE_NAME = re.compile(r"^[A-Za-z][\w.-]{0,40}$")      # what we'll pass to Get-Command: no shell metachars
_BARE = re.compile(r"^[A-Za-z][\w.-]{1,40}(\s+[-/]\S+)+$")   # a command WITH at least one -flag or /flag,
# so a bare word ("hello", "thanks", a name) is never mistaken for a command the user is trying to run

# common commands people fat-finger, so a typo matches even when it isn't an installed cmdlet
COMMON_CMDS = ["ipconfig", "ping", "netstat", "nslookup", "tracert", "pathping", "systeminfo", "hostname",
               "tasklist", "taskkill", "cls", "dir", "cd", "copy", "move", "del", "ren", "type", "findstr",
               "where", "whoami", "git", "python", "pip", "node", "npm", "docker", "ssh", "scp", "curl",
               "wget", "nmap", "code", "ollama", "winget", "choco", "netsh", "arp", "route", "net"]

# Accurate one-liners so Jarvis can explain a command instantly without the model guessing flags.
CMD_HELP = {
    "ipconfig": "shows your PC's IP addresses and network settings. `ipconfig /all` shows everything, `ipconfig /flushdns` clears the DNS cache.",
    "ping": "checks whether another host is reachable and how long replies take. `ping google.com`.",
    "netstat": "lists network connections and listening ports. `netstat -ano` shows ports with the process IDs using them.",
    "nslookup": "looks up the IP address behind a domain name (a DNS query). `nslookup example.com`.",
    "tracert": "shows each hop (router) a packet passes through to reach a host, with timings.",
    "pathping": "combines ping and tracert — traces the route and measures packet loss at each hop over time.",
    "systeminfo": "prints detailed info about the PC: OS version, RAM, uptime, hardware.",
    "hostname": "prints this computer's name.",
    "tasklist": "lists running processes (like Task Manager in text). Pair with taskkill.",
    "taskkill": "ends a process. `taskkill /PID 1234 /F` forces one by its ID; `/IM name.exe` by name.",
    "cls": "clears the terminal screen.",
    "dir": "lists files and folders in the current directory (Windows version of `ls`).",
    "cd": "changes the current folder. `cd ..` goes up one; `cd \\` goes to the drive root.",
    "copy": "copies a file. `copy a.txt b.txt`. For folders use `xcopy` or `robocopy`.",
    "move": "moves or renames a file or folder.",
    "del": "deletes a file (no Recycle Bin — it's gone). `del file.txt`.",
    "ren": "renames a file or folder. `ren old.txt new.txt`.",
    "type": "prints a text file's contents to the screen (Windows version of `cat`).",
    "findstr": "searches for text inside files or output. `netstat -ano | findstr 8765`.",
    "where": "finds where a program lives on your PATH. `where python`.",
    "whoami": "prints the current user account name.",
    "git": "the version-control tool: track code changes, commit, push and pull from GitHub.",
    "python": "runs Python. `python script.py`, or `python --version` to check it's installed.",
    "pip": "installs Python packages. `pip install requests`.",
    "node": "runs JavaScript with Node.js. `node app.js`.",
    "npm": "installs and runs Node.js packages. `npm install`, `npm run <script>`.",
    "docker": "runs apps in containers. `docker ps` lists running containers.",
    "ssh": "opens a secure remote shell to another machine. `ssh user@host`.",
    "scp": "copies files over SSH between machines.",
    "curl": "fetches a URL from the command line (download a page, call an API).",
    "wget": "downloads files from the web by URL.",
    "nmap": "scans a host or network for open ports and services. `nmap 192.168.1.1`.",
    "code": "opens VS Code. `code .` opens the current folder.",
    "ollama": "runs local AI models. `ollama list` shows installed ones, `ollama pull <model>` downloads one.",
    "winget": "Windows' built-in app installer. `winget install <app>`.",
    "choco": "Chocolatey, a third-party Windows package manager. `choco install <app>`.",
    "netsh": "configures Windows networking and the firewall from the command line.",
    "arp": "shows the ARP table — which MAC address maps to which IP on your local network.",
    "route": "shows or edits the PC's network routing table.",
    "net": "a grab-bag of Windows network commands: `net user`, `net share`, `net start <service>`.",
}


def explain(cmd):
    """One-line explanation of a known command, or None."""
    return CMD_HELP.get((cmd or "").strip().lower().lstrip("/\\"))


def base_of(cmd):
    """The program name from a command line, without a .exe/.cmd/.bat/.ps1 tail."""
    first = (cmd or "").split()[0] if (cmd or "").strip() else ""
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", first, flags=re.I)


def first_line(content):
    return content.strip().splitlines()[0].strip() if (content or "").strip() else ""


def should_diagnose(content, base, known=None):
    """Decide whether to run live checks: 'error' (a pasted not-recognized error), 'bare' (a lone
    command that isn't a known one — likely a typo), or None (leave it to the normal answer path)."""
    if not base or not SAFE_NAME.match(base):
        return None
    if NOT_FOUND.search(content or ""):
        return "error"
    known = known_commands() if known is None else known
    if _BARE.match(first_line(content)) and base.lower() not in known:
        return "bare"
    return None


def closest(base, extra=()):
    """The nearest real command name to a typo, or None. A typo barely changes length, so candidates
    must be within one character of the same length — this stops a short real command (e.g. Windows'
    'vds') being offered for longer gibberish ('vdlsd')."""
    base = base.lower()
    pool = [c for c in (set(COMMON_CMDS) | set(known_commands()) | set(extra))
            if abs(len(c) - len(base)) <= 1]
    m = difflib.get_close_matches(base, pool, n=1, cutoff=0.72)
    return m[0] if m else None


def is_git_op(content):
    return bool(re.search(r"\bgit\s+(pull|push|fetch|status|commit|log|branch|checkout|merge|clone)\b",
                          content or "", re.I))


def verdict(base, cmd, found, suggestion, is_repo, pasted=""):
    """The grounded answer, from what the checks actually found on the machine.
    found: is `base` installed? suggestion: a real command it's a typo of (already confirmed to exist),
    or None. is_repo: True/False if a git-repo check ran, else None."""
    parts = []
    not_found_err = re.search(r"is not recognized|not recognised|command not found|CommandNotFound", pasted or "", re.I)
    if found and not_found_err:
        parts.append(f"**`{base}` IS installed here, so that error comes from the window you ran it in.** Usual causes:\n"
                     "1. The terminal was open before the install: close it and open a NEW one (PATH only "
                     "refreshes in new windows).\n"
                     f"2. Windows' Store alias is hijacking `{base}`: Settings > Apps > Advanced app settings > "
                     "App execution aliases, turn off the python/python3 entries (for Python you can also use `py`).\n"
                     "3. It is on PATH for a different shell or user (VS Code terminal, admin window, WSL): run "
                     f"`Get-Command {base}` in the window that failed to compare.")
    elif found:
        parts.append(f"**`{base}` is installed and on your PATH.** The command itself is fine — if it still "
                     "failed, it's the arguments or the folder you ran it in, not a missing tool.")
    elif suggestion:
        fixed = re.sub(re.escape(base), suggestion, cmd, count=1) if cmd else suggestion
        parts.append(f"**`{base}` isn't a command — you meant `{suggestion}`.** I checked on your machine: "
                     f"`{base}` doesn't exist, but `{suggestion}` is installed. Just a typo.")
        parts.append(f"```powershell\n{fixed}\n```")
    else:
        parts.append(f"**`{base}` isn't installed, or isn't on this window's PATH.** I looked and couldn't "
                     "find it. If you just installed it, open a NEW terminal (PATH only refreshes in new "
                     "windows). Otherwise it still needs installing.")
    if is_repo is False:
        parts.append("Also: this folder isn't a git repository (no `.git` here), so `git pull`/`push` have "
                     "nothing to work with even once git runs — it was copied, not cloned.")
    elif is_repo is True:
        parts.append("This folder *is* a git repo, so once git is found, `git pull` will work here.")
    return "\n\n".join(parts) + "\n\n*I checked this on your machine just now.*"
