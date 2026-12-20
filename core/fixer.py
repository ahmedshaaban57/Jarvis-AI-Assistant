"""
Offline error fixer: looks at a failed command and its output and suggests fixes instantly,
with no model and no internet. The model's explanation comes after, if you want it.

Idea from thefuck (nvbn, MIT): a list of small rules, each recognising one kind of mistake.
These rules are new and written for Ahmed's world: Windows PowerShell, Linux habits typed into
PowerShell, nmap and other security tools, Python, pip, git, winget, Ollama, WSL and VMs.

suggest(command, output, code) -> [{"title", "why", "command"(optional), "rule"}]
"""

import difflib
import os
import re

RULES = []


def rule(fn):
    RULES.append(fn)
    return fn


def fix(title, why, command=None):
    return {"title": title, "why": why, "command": command}


NOT_FOUND = re.compile(
    r"is not recognized as (?:the name of )?a cmdlet|is not recognized as an internal or external command|"
    r"CommandNotFoundException|command not found|: not found$|No such file or directory.*\bexec\b|"
    r"The term '[^']+' is not recognized", re.I | re.M)


def program(cmd):
    cmd = cmd.strip()
    cmd = re.sub(r"^(&\s*|sudo\s+|\.\\|\./)", "", cmd)
    m = re.match(r'"([^"]+)"|\'([^\']+)\'|(\S+)', cmd)
    if not m:
        return ""
    word = next(g for g in m.groups() if g)
    return os.path.basename(word).lower()


def rest(cmd):
    parts = cmd.strip().split(None, 1)
    return parts[1] if len(parts) > 1 else ""


def missing_name(output, cmd):
    m = re.search(r"The term '([^']+)' is not recognized", output) or \
        re.search(r"'([^']+)' is not recognized as an internal", output) or \
        re.search(r"(?:bash: |^)([\w.+-]+): (?:command )?not found", output, re.M)
    return (m.group(1) if m else program(cmd)).lower()


WINDOWS = os.name == "nt"

# ---------------------------------------------------------------------------------------
# What to install for a missing command. (winget id, apt package, note)
# ---------------------------------------------------------------------------------------
INSTALL = {
    "nmap": ("Insecure.Nmap", "nmap", "about 30 MB; also installs Npcap, which nmap needs on Windows"),
    "ncat": ("Insecure.Nmap", "ncat", "ncat comes with nmap"),
    "zenmap": ("Insecure.Nmap", "zenmap", "comes with nmap"),
    "git": ("Git.Git", "git", "about 65 MB"),
    "python": ("Python.Python.3.12", "python3", "about 27 MB"),
    "python3": ("Python.Python.3.12", "python3", "on Windows the command is python or py"),
    "py": ("Python.Python.3.12", "python3", "about 27 MB"),
    "node": ("OpenJS.NodeJS.LTS", "nodejs", "about 30 MB"),
    "npm": ("OpenJS.NodeJS.LTS", "npm", "npm comes with Node.js"),
    "npx": ("OpenJS.NodeJS.LTS", "npm", "npx comes with Node.js"),
    "wireshark": ("WiresharkFoundation.Wireshark", "wireshark", "about 85 MB"),
    "tshark": ("WiresharkFoundation.Wireshark", "tshark", "tshark comes with Wireshark"),
    "code": ("Microsoft.VisualStudioCode", None, "about 100 MB"),
    "7z": ("7zip.7zip", "p7zip-full", "small"),
    "ffmpeg": ("Gyan.FFmpeg", "ffmpeg", "about 100 MB"),
    "java": ("EclipseAdoptium.Temurin.21.JDK", "default-jdk", "about 190 MB"),
    "javac": ("EclipseAdoptium.Temurin.21.JDK", "default-jdk", "about 190 MB"),
    "go": ("GoLang.Go", "golang", "about 70 MB"),
    "cargo": ("Rustlang.Rustup", "cargo", "rustup then downloads the Rust toolchain, a few hundred MB"),
    "rustc": ("Rustlang.Rustup", "rustc", "rustup then downloads the Rust toolchain, a few hundred MB"),
    "docker": ("Docker.DockerDesktop", "docker.io", "large: over 500 MB, and it needs WSL 2"),
    "putty": ("PuTTY.PuTTY", "putty", "small"),
    "ollama": ("Ollama.Ollama", None, "about 1 GB with its GPU libraries"),
    "gh": ("GitHub.cli", "gh", "small"),
    "jq": ("jqlang.jq", "jq", "tiny"),
    "wget": ("JernejSimoncic.Wget", "wget", "tiny; in PowerShell you can also use curl.exe -L -O URL"),
    "openssl": ("ShiningLight.OpenSSL.Light", "openssl", "small"),
    "pwsh": ("Microsoft.PowerShell", None, "about 100 MB"),
    "vagrant": ("Hashicorp.Vagrant", "vagrant", "about 250 MB"),
    "virtualbox": ("Oracle.VirtualBox", "virtualbox", "about 110 MB"),
    "winscp": ("WinSCP.WinSCP", None, "small"),
    "notepad++": ("Notepad++.Notepad++", None, "small"),
}
PIP_TOOLS = {"sqlmap": "sqlmap", "impacket-secretsdump": "impacket", "crackmapexec": None,
             "netexec": None, "yara": "yara-python", "scapy": "scapy", "volatility": "volatility3",
             "vol": "volatility3", "ruff": "ruff", "black": "black", "pytest": "pytest",
             "jupyter": "notebook", "httpie": "httpie", "http": "httpie", "yt-dlp": "yt-dlp"}
LINUX_ONLY = {"gobuster", "nikto", "hydra", "john", "enum4linux", "smbclient", "msfconsole",
              "searchsploit", "wpscan", "dirb", "aircrack-ng", "responder", "tcpdump", "dig",
              "netcat", "nc", "traceroute", "ffuf", "masscan", "hashid", "binwalk", "steghide", "exiftool"}

# ---------------------------------------------------------------------------------------
# Linux habits typed into PowerShell
# ---------------------------------------------------------------------------------------
LINUX_TO_PS = [
    (r"^ls\s+-\w*[al]\w*\s*(.*)$", r"Get-ChildItem -Force \1", "PowerShell's ls takes no -la; Get-ChildItem -Force also shows hidden files."),
    (r"^grep\s+(?:-\w+\s+)*['\"]?([^'\"\s]+)['\"]?\s+(\S+)$", r'Select-String -Pattern "\1" -Path \2', "grep isn't in PowerShell; Select-String does the same."),
    (r"^(.+?)\s*\|\s*grep\s+(?:-i\s+)?['\"]?([^'\"]+?)['\"]?$", r'\1 | Select-String "\2"', "grep isn't in PowerShell; Select-String does the same."),
    (r"^cat\s+-n\s+(\S+)$", r"Get-Content \1 | ForEach-Object { $i++; \"$i`t$_\" }", "PowerShell's cat has no -n."),
    (r"^touch\s+(\S+)$", r"New-Item -ItemType File -Path \1 -Force", "touch isn't in PowerShell."),
    (r"^which\s+(\S+)$", r"Get-Command \1", "which isn't in PowerShell; Get-Command shows where a program is."),
    (r"^export\s+(\w+)=['\"]?([^'\"]*)['\"]?$", r'$env:\1 = "\2"', "Environment variables are set with $env: in PowerShell."),
    (r"^rm\s+-(?:rf|fr|r)\s+(.+)$", r"Remove-Item -Recurse -Force \1", "PowerShell's rm takes -Recurse -Force, not -rf."),
    (r"^cp\s+-r\s+(\S+)\s+(\S+)$", r"Copy-Item -Recurse \1 \2", "PowerShell's cp takes -Recurse, not -r."),
    (r"^mkdir\s+-p\s+(.+)$", r"New-Item -ItemType Directory -Force -Path \1", "PowerShell's mkdir already creates parent folders; there is no -p."),
    (r"^ifconfig\b.*$", r"ipconfig /all", "ifconfig is Linux; Windows uses ipconfig."),
    (r"^ip\s+(a|addr)\b.*$", r"ipconfig /all", "ip addr is Linux; Windows uses ipconfig."),
    (r"^ps\s+(-?aux|-ef)\b.*$", r"Get-Process | Sort-Object CPU -Descending | Select-Object -First 25", "ps aux is Linux."),
    (r"^kill\s+-9\s+(\d+)$", r"Stop-Process -Id \1 -Force", "kill -9 is Linux."),
    (r"^head\s+-n?\s*(\d+)\s+(\S+)$", r"Get-Content \2 -TotalCount \1", "head isn't in PowerShell."),
    (r"^tail\s+-f\s+(\S+)$", r"Get-Content \1 -Wait -Tail 20", "tail isn't in PowerShell."),
    (r"^tail\s+-n?\s*(\d+)\s+(\S+)$", r"Get-Content \2 -Tail \1", "tail isn't in PowerShell."),
    (r"^df\s*(-h)?$", r"Get-Volume", "df is Linux."),
    (r"^free\s*(-\w+)?$", r"Get-CimInstance Win32_OperatingSystem | Select-Object @{n='FreeGB';e={[math]::Round($_.FreePhysicalMemory/1MB,1)}}, @{n='TotalGB';e={[math]::Round($_.TotalVisibleMemorySize/1MB,1)}}", "free is Linux."),
    (r"^wget\s+(\S+)$", r"curl.exe -L -O \1", "wget isn't installed; curl.exe comes with Windows."),
    (r"^(?:nano|vim?|gedit)\s+(\S+)$", r"notepad \1", "That's a Linux editor; Notepad opens the file."),
    (r"^man\s+(\S+)$", r"Get-Help \1 -Online", "man is Linux; try Get-Help, or the program's --help."),
    (r"^source\s+(\S*)venv/bin/activate$", r".\\\1venv\\Scripts\\Activate.ps1", "On Windows a venv is activated with Scripts\\Activate.ps1."),
    (r"^python3\s+(.*)$", r"python \1", "On Windows the command is python (or py), not python3."),
    (r"^pip3\s+(.*)$", r"python -m pip \1", "On Windows use python -m pip."),
    (r"^clear$", r"Clear-Host", "Use Clear-Host."),
    (r"^chmod\s+\+x\s+\S+$", None, "Windows doesn't need chmod; scripts run without it. A .sh script needs Git Bash or WSL."),
]


@rule
def linux_habits(cmd, out, code):
    if not WINDOWS:
        return None
    if not (NOT_FOUND.search(out) or "parameter cannot be found" in out.lower()
            or "positional parameter cannot be found" in out.lower()):
        return None
    c = cmd.strip()
    for pattern, repl, why in LINUX_TO_PS:
        if re.match(pattern, c, re.I):
            new = re.sub(pattern, repl, c, flags=re.I).strip() if repl else None
            return [fix("Use the PowerShell way", why, new)]
    if program(c) == "sudo":
        return [fix("Run Jarvis as administrator",
                    "Windows has no sudo by default. Close Jarvis, right-click run.bat and choose "
                    "Run as administrator, then run the command without sudo.", rest(c) or None)]
    if program(c) in ("apt", "apt-get", "yum", "dnf", "pacman", "brew"):
        name = rest(c).split()[-1] if rest(c).split() else ""
        return [fix("Use winget on Windows", f"{program(c)} is a Linux/macOS package manager. "
                    "On Windows, search winget for it.", f"winget search {name}" if name else None)]
    if c.startswith("./") and c.split()[0].endswith(".sh"):
        return [fix("Run the script with bash", "A .sh file is a Linux script. It runs in Git Bash "
                    "(comes with Git) or in WSL.", "bash " + c[2:])]
    return None


@rule
def token_and_and(cmd, out, code):
    if not re.search(r"The token '(&&|\|\|)' is not a valid statement separator", out):
        return None
    if "&&" in cmd:
        parts = [p.strip() for p in cmd.split("&&")]
        new = parts[0] + "".join(f"; if ($?) {{ {p} }}" for p in parts[1:])
        why = "Windows PowerShell 5 doesn't understand &&. This runs each part only if the one before worked."
    else:
        parts = [p.strip() for p in cmd.split("||")]
        new = parts[0] + "".join(f"; if (-not $?) {{ {p} }}" for p in parts[1:])
        why = "Windows PowerShell 5 doesn't understand ||."
    return [fix("Chain the commands the PowerShell way", why, new)]


@rule
def curl_alias(cmd, out, code):
    if WINDOWS and re.match(r"^curl\s", cmd.strip(), re.I) and (
            "Invoke-WebRequest" in out or "parameter cannot be found" in out.lower()):
        return [fix("Use the real curl", "In Windows PowerShell, curl is a nickname for "
                    "Invoke-WebRequest. curl.exe is the real curl and accepts these options.",
                    re.sub(r"^curl\b", "curl.exe", cmd.strip(), flags=re.I))]
    return None


@rule
def python_store_alias(cmd, out, code):
    if "Python was not found; run without arguments to install from the Microsoft Store" in out:
        return [fix("Install Python and turn off the Store shortcut",
                    "Windows has a fake 'python' that opens the Store. Install real Python, then in "
                    "Settings > Apps > Advanced app settings > App execution aliases, turn off "
                    "the two python entries.",
                    "winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements")]
    return None


@rule
def missing_program(cmd, out, code):
    if not NOT_FOUND.search(out):
        return None
    name = missing_name(out, cmd)
    base = re.sub(r"\.(exe|cmd|bat)$", "", name)
    fixes = []
    if base in INSTALL:
        wid, apt, note = INSTALL[base]
        if WINDOWS and wid:
            fixes.append(fix(f"Install {base}", f"{base} isn't installed ({note}). After installing, "
                             "close and reopen Jarvis so it can find the new program.",
                             f"winget install --id {wid} -e --accept-package-agreements --accept-source-agreements"))
        elif apt:
            fixes.append(fix(f"Install {base}", f"{base} isn't installed ({note}).", f"sudo apt install -y {apt}"))
    elif base in PIP_TOOLS:
        pkg = PIP_TOOLS[base]
        if pkg:
            fixes.append(fix(f"Install {base} with pip", f"{base} is a Python tool.", f"python -m pip install {pkg}"))
    elif base in LINUX_ONLY and WINDOWS:
        fixes.append(fix(f"{base} is a Linux tool", f"{base} doesn't run natively on Windows. Use it "
                         "inside WSL or your Kali VM, where it is usually preinstalled.",
                         f"wsl -- {cmd.strip()}"))
    if base in ("pip", "pip3"):
        fixes.append(fix("Run pip through Python", "pip isn't on the PATH, but Python can run it.",
                         "python -m pip " + rest(cmd)))
    close = difflib.get_close_matches(base, known_commands(), n=1, cutoff=0.75)
    if close and close[0].lower() != base:
        fixes.append(fix(f"Did you mean {close[0]}?", f"'{base}' looks like a typo of {close[0]}.",
                         re.sub(re.escape(program(cmd)), close[0], cmd.strip(), count=1, flags=re.I)))
    return fixes or None


# where common tools install on Windows, so "installed but not on PATH" can suggest the full path
_WIN_PATHS = {"git": r"C:\Program Files\Git\cmd\git.exe",
              "node": r"C:\Program Files\nodejs\node.exe",
              "python": r"%LOCALAPPDATA%\Programs\Python\Python312\python.exe"}


@rule
def path_not_refreshed(cmd, out, code):
    """'X is not recognized' after an install usually means the shell's PATH is stale (it only
    refreshes in NEW windows), not that the tool is missing. This adds the reopen-shell / full-path /
    repo-premise advice Jarvis failed to give during the git episode. It runs alongside the specific
    rules (grep->Select-String, install suggestions), not instead of them."""
    if not NOT_FOUND.search(out) or not WINDOWS:
        return None
    if "$'\\r'" in out:              # bash's own CRLF error (WSL/Kali): line_endings fixes it, PATH is fine
        return None
    base = re.sub(r"\.(exe|cmd|bat)$", "", missing_name(out, cmd))
    if not base or base in ("the", "a") or base in LINUX_ONLY:   # Linux-only tools get the wsl fix instead
        return None
    fixes = [fix(
        f"If you just installed {base}, open a NEW terminal",
        f"'{base} is not recognized' usually means one of two things: it isn't installed, or it was "
        f"just installed and this window's PATH is stale. PATH only updates in newly-opened shells, so "
        f"close this PowerShell, open a fresh one, and try again. To check whether it's actually there:",
        f"Get-Command {base} -ErrorAction SilentlyContinue")]
    if base in _WIN_PATHS:
        fixes.append(fix(
            f"Or run {base} by its full path (works right now, no reopening)",
            f"If {base} is installed but not yet on PATH, you can still run it by full path:",
            f'& "{_WIN_PATHS[base]}" ' + (rest(cmd) or "--version")))
    if base == "git" and re.search(r"\bgit\s+(pull|push|fetch|status|log|commit|branch|checkout|merge|clone)\b",
                                   cmd + " " + out, re.I):
        fixes.append(fix(
            "Also check this folder is actually a git repo",
            "git pull/push only work inside a cloned repository. If this folder was copied or downloaded "
            "rather than cloned, there's no .git folder and git has nothing to pull — installing git won't "
            "change that. Check with:",
            "Test-Path .git"))
    return fixes


PIP_NAMES = {"cv2": "opencv-python", "PIL": "pillow", "yaml": "pyyaml", "sklearn": "scikit-learn",
             "bs4": "beautifulsoup4", "docx": "python-docx", "pptx": "python-pptx", "Crypto": "pycryptodome",
             "OpenSSL": "pyopenssl", "dotenv": "python-dotenv", "jwt": "pyjwt", "magic": "python-magic-bin",
             "win32api": "pywin32", "win32con": "pywin32", "win32com": "pywin32", "serial": "pyserial",
             "usb": "pyusb", "nmap": "python-nmap", "dns": "dnspython", "attr": "attrs",
             "google.generativeai": "google-generativeai", "fitz": "pymupdf", "telegram": "python-telegram-bot",
             "discord": "discord.py", "skimage": "scikit-image", "Levenshtein": "python-Levenshtein",
             "speech_recognition": "SpeechRecognition", "sounddevice": "sounddevice", "piper": "piper-tts",
             "faster_whisper": "faster-whisper", "openwakeword": "openwakeword", "pypdf": "pypdf"}


@rule
def python_module(cmd, out, code):
    m = re.search(r"No module named '?([\w.]+)'?", out)
    if not m:
        return None
    mod = m.group(1)
    pkg = PIP_NAMES.get(mod) or PIP_NAMES.get(mod.split(".")[0]) or mod.split(".")[0].replace("_", "-")
    return [fix(f"Install {pkg}", f"The Python package that provides '{mod}' isn't installed. "
                "This installs it into the Python that Jarvis uses to run your scripts.",
                f"python -m pip install {pkg}")]


@rule
def execution_policy(cmd, out, code):
    if "running scripts is disabled on this system" in out:
        return [fix("Allow your own scripts to run",
                    "Windows blocks .ps1 scripts by default. RemoteSigned lets scripts you wrote run, "
                    "while downloaded scripts still need to be signed or unblocked. Only for your user.",
                    "Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned -Force")]
    m = re.search(r"File (.+?) cannot be loaded\. The file .+? is not digitally signed", out, re.S)
    if m:
        return [fix("Unblock this downloaded script",
                    "Windows marks downloaded files. Only do this if you trust the script.",
                    f'Unblock-File -Path "{m.group(1).strip()}"')]
    return None


@rule
def nmap_rules(cmd, out, code):
    if program(cmd) not in ("nmap", "nmap.exe") and "Nmap" not in out:
        return None
    fixes = []
    if "Host seems down" in out:
        fixes.append(fix("Skip the ping check (-Pn)", "Nmap pings first and the host didn't answer. "
                         "Many hosts (and Windows firewall) block ping, so scan anyway.",
                         re.sub(r"^(\S+)", r"\1 -Pn", cmd.strip(), count=1)))
    if re.search(r"requires root privileges|requires? (?:raw socket|privileged)", out, re.I) or \
            ("dnet: Failed to open device" in out) or "pcap_open" in out:
        if re.search(r"-s[SUA-Z]*S|-O\b", cmd):
            fixes.append(fix("Use a scan that works without admin", "SYN scans (-sS) and OS "
                             "detection (-O) need administrator rights. A connect scan (-sT) "
                             "doesn't, it's just a bit slower and noisier.",
                             re.sub(r"\s-O\b", "", re.sub(r"-sS\b", "-sT", cmd.strip()))))
        fixes.append(fix("Run Jarvis as administrator", "Raw-packet scans need admin rights and "
                         "Npcap. Close Jarvis, right-click run.bat, Run as administrator."))
    if re.search(r"Npcap|WinPcap|npf driver|Failed to open device", out, re.I):
        fixes.append(fix("Reinstall nmap with Npcap", "Nmap can't reach the network card driver "
                         "(Npcap). Reinstalling nmap puts Npcap back.",
                         "winget install --id Insecure.Nmap -e --force --accept-package-agreements --accept-source-agreements"))
    m = re.search(r"Failed to resolve \"([^\"]+)\"", out)
    if m:
        fixes.append(fix("Check the target name", f"Nmap couldn't find '{m.group(1)}'. Check the "
                         "spelling, or use the IP address.", f"Resolve-DnsName {m.group(1)}"))
    if "No targets were specified" in out:
        fixes.append(fix("Add a target", "Nmap needs something to scan, such as one IP or your "
                         "lab network.", cmd.strip() + " 192.168.56.0/24"))
    if "Unable to split netmask" in out:
        fixes.append(fix("Fix the network range", "Write ranges like 192.168.1.0/24 or 192.168.1.1-50."))
    if re.search(r"Found no matches for the service mask|is not a valid port|Your port specifications are illegal", out):
        fixes.append(fix("Fix the -p ports", "Use -p 22,80,443 or -p 1-1000 or -p- for all ports."))
    return fixes or None


@rule
def admin_needed(cmd, out, code):
    if re.search(r"requested operation requires elevation|Access is denied|Access to the path .+ is denied|"
                 r"You do not have sufficient (?:access|privileges)|PermissionError: \[WinError 5\]|"
                 r"administrator privileges|Run as administrator|0x80070005", out, re.I):
        return [fix("Run Jarvis as administrator", "This needs administrator rights. Close Jarvis, "
                    "right-click run.bat, choose Run as administrator, and run it again. Go back to "
                    "the normal way afterwards.")]
    if re.search(r"Permission denied", out) and not WINDOWS and not re.search(
            r"(?:bash|zsh|sh): (?:line \d+: )?(?:\./|/)[^\s:]+: Permission denied|Permission denied, please try again|Permission denied \(publickey", out):
        return [fix("Run with sudo", "This needs root rights.", "sudo " + cmd.strip())]
    return None


@rule
def port_in_use(cmd, out, code):
    if not re.search(r"Only one usage of each socket address|address already in use|EADDRINUSE|"
                     r"port is already allocated|Address already in use", out, re.I):
        return None
    m = (re.search(r"(?:port\s+|:)(\d{2,5})\b", out, re.I)
         or re.search(r"(?:--port|-p|port=)\s*(\d{2,5})", cmd, re.I)
         or re.search(r"(?<![\w.:/-])(\d{2,5})(?![\w.])", cmd))
    port = m.group(1) if m else "PORT"
    return [fix(f"Find what is using port {port}", "Another program already uses that port. "
                "This shows which one; stop it or pick a different port.",
                f"Get-NetTCPConnection -LocalPort {port} -State Listen | Select-Object LocalPort, OwningProcess, "
                "@{n='Program';e={(Get-Process -Id $_.OwningProcess).ProcessName}}" if WINDOWS else
                f"sudo ss -ltnp 'sport = :{port}'")]


@rule
def pip_rules(cmd, out, code):
    if "externally-managed-environment" in out:
        return [fix("Use a virtual environment", "This Python is managed by the system. A venv "
                    "keeps your packages separate.",
                    "python3 -m venv venv && . venv/bin/activate" if not WINDOWS
                    else "python -m venv venv; .\\venv\\Scripts\\Activate.ps1")]
    if "Microsoft Visual C++ 14.0 or greater is required" in out:
        return [fix("Look for a ready-made version first", "This package has to be compiled. Often an "
                    "older version has a ready-made wheel for Windows; ask Jarvis which one. The compiler "
                    "itself is a large download (several GB)."),
                fix("Install the C++ build tools (large)", "Only if there's no other way.",
                    "winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-package-agreements "
                    "--accept-source-agreements --override \"--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended\"")]
    m = re.search(r"No matching distribution found for ([\w.\-\[\]=<>~!]+)", out)
    if m:
        return [fix("Check the name and your Python version", f"pip couldn't find '{m.group(1)}'. "
                    "Either the name is wrong, or it doesn't support your Python version yet "
                    "(new Python versions often lack packages for a few months).", "python --version")]
    return None


@rule
def git_rules(cmd, out, code):
    if program(cmd) != "git" and "fatal:" not in out:
        return None
    if "not a git repository" in out:
        return [fix("Start a repository here, or move into one", "This folder isn't a git "
                    "repository. If it should be one, create it.", "git init")]
    m = re.search(r"src refspec (\S+) does not match any", out)
    if m:
        return [fix("Make your first commit", f"There's no commit on '{m.group(1)}' yet, or the "
                    "branch has another name (main vs master).",
                    'git add -A; git commit -m "First commit"; git branch -M main')]
    if "Please tell me who you are" in out:
        return [fix("Tell git your name and email", "Git needs these once. Replace the name and "
                    "email with yours (use the email of your GitHub account).",
                    'git config --global user.name "Your Name"; git config --global user.email "you@example.com"')]
    if re.search(r"Updates were rejected because (the remote contains work|the tip of your current branch is behind)", out) \
            or "fetch first" in out:
        return [fix("Get the remote changes first", "GitHub has commits you don't have. Pull them, "
                    "then push again.", "git pull --rebase; if ($?) { git push }" if WINDOWS
                    else "git pull --rebase && git push")]
    if "Permission denied (publickey)" in out:
        return [fix("Use HTTPS instead of SSH", "Your laptop has no SSH key on GitHub. HTTPS with "
                    "Git Credential Manager (comes with Git) just opens a browser to sign in.",
                    "git remote -v")]
    m = re.search(r"detected dubious ownership in repository at '([^']+)'", out)
    if m:
        return [fix("Trust this folder", "The folder belongs to another Windows user (common "
                    "after copying from a USB drive).", f'git config --global --add safe.directory "{m.group(1)}"')]
    m = re.search(r"destination path '([^']+)' already exists", out)
    if m:
        return [fix("It's already downloaded: update it", "That folder already exists.",
                    f'git -C "{m.group(1)}" pull')]
    if "Your local changes to the following files would be overwritten" in out:
        return [fix("Put your changes aside, update, then bring them back", "Git won't overwrite "
                    "your unsaved changes.", "git stash; git pull; git stash pop")]
    if "refusing to merge unrelated histories" in out:
        return [fix("Allow joining the two histories once", "The local repo and GitHub were started "
                    "separately (for example both got a first commit). Merge them once with this flag, "
                    "fix any conflicts, then push.", "git pull origin main --allow-unrelated-histories")]
    if "remote origin already exists" in out:
        return [fix("Change the existing remote", "There's already an 'origin'. Point it at the new "
                    "address instead (put your repo URL).", "git remote -v")]
    if re.search(r"Authentication failed|Support for password authentication was removed", out):
        return [fix("Sign in the new way", "GitHub no longer accepts passwords in git. Git Credential "
                    "Manager opens a browser sign-in; or use the GitHub CLI.", "gh auth login")]
    return None


@rule
def apt_rules(cmd, out, code):
    """Debian/Ubuntu/Kali package errors (Kali VM, WSL)."""
    m = re.search(r"Unable to locate package (\S+)", out)
    if m:
        pkg = m.group(1)
        return [fix("Refresh the package lists first", f"apt only knows packages from its last update. "
                    f"On a fresh or old VM the lists are empty or stale, so '{pkg}' isn't found yet.",
                    f"sudo apt update && sudo apt install {pkg}"),
                fix("If it's still missing, check the repository", "On Kali the kali-rolling repository must "
                    "be enabled: /etc/apt/sources.list.d/kali.sources on Kali 2026.2 and later, or "
                    "/etc/apt/sources.list on older installs (Suites: kali-rolling, Components: main contrib "
                    "non-free non-free-firmware). Also check the spelling with apt search.",
                    f"cat /etc/apt/sources.list.d/kali.sources /etc/apt/sources.list 2>/dev/null; apt search {pkg}")]
    if "dpkg was interrupted" in out:
        return [fix("Finish the interrupted install first", "An earlier install stopped half-way; dpkg "
                    "must finish it before apt works again.", "sudo dpkg --configure -a")]
    if re.search(r"Could not get lock|Unable to acquire the dpkg frontend lock", out):
        return [fix("Another apt is still running", "Usually automatic updates or another terminal. "
                    "Wait for it to finish; don't delete the lock files. See what holds it:",
                    "ps aux | grep -i -E 'apt|dpkg'")]
    if re.search(r"Release file .* is not valid yet|NO_PUBKEY|EXPKEYSIG|The following signatures were invalid", out):
        return [fix("Fix the clock or the archive key", "A VM with the wrong date, or an old "
                    "repository key, makes apt reject the lists. Sync the time, then update; on Kali "
                    "install the current kali-archive-keyring.", "sudo apt update")]
    if re.search(r"(Temporary failure resolving|Could not resolve) '", out):
        return [fix("The VM has no internet or DNS", "apt can't reach the mirror. Check the VM's "
                    "network adapter (NAT for internet) and DNS.", "ping -c 2 8.8.8.8; cat /etc/resolv.conf")]
    return None


@rule
def winget_rules(cmd, out, code):
    if program(cmd) != "winget":
        return None
    if "No package found matching input criteria" in out:
        words = [w for w in rest(cmd).split() if not w.startswith("-") and w.lower() not in ("install", "upgrade")]
        name = words[-1] if words else ""
        return [fix("Search for the right name", "winget names are exact, like Insecure.Nmap.",
                    f"winget search {name}" if name else "winget search NAME")]
    if re.search(r"hash does not match|0x8a15000f|Failed when searching source", out, re.I):
        return [fix("Refresh winget's package list", "winget's list is out of date or damaged.",
                    "winget source update")]
    return None


@rule
def ssh_rules(cmd, out, code):
    if "REMOTE HOST IDENTIFICATION HAS CHANGED" in out:
        m = re.search(r"Offending \w+ key in .+?:(\d+)", out)
        host = re.search(r"@?([\w.-]+)\s*$", cmd.strip())
        return [fix("Forget the old key (only if you expected this)", "The machine's identity "
                    "changed. That's normal after reinstalling a lab VM, but on a real server it "
                    "can mean someone is intercepting the connection.",
                    f"ssh-keygen -R {host.group(1)}" if host else None)]
    if "Connection refused" in out and program(cmd) in ("ssh", "scp", "sftp"):
        return [fix("Is SSH running there?", "The machine answered but nothing listens on that port. "
                    "Start the SSH service on it, or check the port (-p).")]
    if re.search(r"Connection timed out|Operation timed out", out) and program(cmd) in ("ssh", "scp", "sftp"):
        return [fix("Check the machine is reachable", "No answer at all: wrong IP, machine off, or a "
                    "firewall. Try ping, or check the VM's network adapter.")]
    return None


@rule
def ollama_rules(cmd, out, code):
    m = re.search(r"model ['\"]?([\w.:\-/]+)['\"]? not found|pull model manifest: file does not exist", out)
    if m:
        name = m.group(1) if m.group(1) else (rest(cmd).split() or [""])[-1]
        return [fix("See which models you have", "That model isn't downloaded. Check the exact "
                    "name first; pulling a new one costs several GB of data.", "ollama list")]
    if re.search(r"could not connect to ollama|127\.0\.0\.1:11434.*(refused|actively refused)|"
                 r"No connection could be made.*11434", out, re.I):
        return [fix("Start Ollama", "Ollama isn't running.", "Start-Process ollama -ArgumentList serve -WindowStyle Hidden"
                    if WINDOWS else "ollama serve")]
    return None


@rule
def gpu_memory(cmd, out, code):
    if re.search(r"CUDA out of memory|cudaMalloc failed|out of memory.*(GPU|CUDA|VRAM)|"
                 r"CUBLAS_STATUS_ALLOC_FAILED", out, re.I):
        return [fix("Free up the graphics card", "The 8 GB of graphics memory is full. Ollama keeps "
                    "the model loaded for 30 minutes; other apps also use it. See what's using it.",
                    "nvidia-smi"),
                fix("Unload the AI model for now", "Frees about 6 GB until Jarvis next answers.",
                    "ollama stop shosho")]
    return None


@rule
def docker_rules(cmd, out, code):
    if program(cmd) == "docker" and re.search(r"error during connect|daemon is not running|"
                                              r"dockerDesktopLinuxEngine|Is the docker daemon running", out, re.I):
        return [fix("Start Docker Desktop", "Docker's engine isn't running.",
                    'Start-Process "$env:ProgramFiles\\Docker\\Docker\\Docker Desktop.exe"' if WINDOWS
                    else "sudo systemctl start docker")]
    return None


@rule
def hashcat_rules(cmd, out, code):
    if program(cmd) not in ("hashcat", "hashcat.exe"):
        return None
    if re.search(r"No devices found/left|clGetPlatformIDs|CL_PLATFORM_NOT_FOUND|No OpenCL", out):
        return [fix("Update the NVIDIA driver", "hashcat can't see the graphics card. The NVIDIA "
                    "app installs the driver with CUDA support. -I lists what hashcat sees.",
                    "hashcat -I")]
    if re.search(r"Token length exception|Separator unmatched|No hashes loaded|Hash-value exception", out):
        f = re.search(r"\s(\S+\.(?:txt|hash|hashes))\b", cmd)
        return [fix("Check the hash type (-m)", "The hashes don't match the mode you chose, or the "
                    "file has extra text. hashcat can suggest the mode.",
                    f"hashcat --identify {f.group(1)}" if f else None)]
    return None


@rule
def network_rules(cmd, out, code):
    if "unable to resolve host" in out:          # sudo's own hostname warning, not the internet (dpkg_errors)
        return None
    if re.search(r"Could not resolve host|getaddrinfo failed|Name or service not known|No such host is known|"
                 r"Temporary failure in name resolution|NameResolutionError", out, re.I):
        return [fix("Check the internet connection", "The name couldn't be looked up: you may be "
                    "offline, or the address is misspelled.",
                    "Test-NetConnection 1.1.1.1 -Port 53" if WINDOWS else "ping -c 2 1.1.1.1")]
    if re.search(r"CERTIFICATE_VERIFY_FAILED|unable to get local issuer certificate|SSL certificate problem", out):
        return [fix("Check the clock and network", "The secure connection was rejected. Usually the "
                    "laptop's date/time is wrong, or a network (work, college) inspects HTTPS. "
                    "Don't turn verification off.", "Get-Date")]
    return None


@rule
def virtualization(cmd, out, code):
    if re.search(r"0x80370102|VT-x/AMD-V hardware acceleration is not available|AMD-V is disabled|"
                 r"virtualization.*(disabled|not enabled)|enable the Virtual Machine Platform", out, re.I):
        return [fix("Turn on virtualization in the BIOS", "Restart, press F2 at the ASUS logo, go to "
                    "Advanced > CPU Configuration and set SVM Mode to Enabled, then save (F10)."),
                fix("Turn on the Windows parts WSL needs", "Needs administrator rights and a restart.",
                    "wsl --install --no-distribution")]
    return None


# ---- cloud session, 12 Dec: more offline troubleshooting for WSL, Kali, Windows networking and disks ----
# Each rule recognises an error message and explains the cause; nothing here answers a question by keyword.

@rule
def wsl_errors(cmd, out, code):
    if re.search(r"0x8007019e|Windows Subsystem for Linux (?:Optional Component )?(?:is not|isn't) enabled", out, re.I):
        return [fix("Turn on the WSL feature", "Windows' Linux feature is switched off. This needs "
                    "administrator rights; restart Windows afterwards.", "wsl --install --no-distribution")]
    if re.search(r"0x800701bc|WSL 2 requires an update to its kernel component", out, re.I):
        return [fix("Update WSL", "WSL 2's Linux kernel is missing or too old.", "wsl --update")]
    if re.search(r"0x80370114|required feature is not installed", out, re.I) and re.search(r"wsl|distribution|vm", cmd + out, re.I):
        return [fix("Turn on Virtual Machine Platform", "WSL 2 runs in a small VM and that Windows feature is "
                    "off. Needs administrator rights and a restart.",
                    "dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart")]
    if re.search(r"Wsl/Service/\S*E_ACCESSDENIED|The Windows Subsystem for Linux instance has terminated|"
                 r"Wsl/Service/CreateInstance", out, re.I) or \
            (re.search(r"Catastrophic failure", out, re.I) and program(cmd) in ("wsl", "wsl.exe", "bash", "ubuntu", "kali")):
        return [fix("Restart WSL", "The WSL service got stuck. This stops every running distribution; your "
                    "files stay.", "wsl --shutdown")]
    if re.search(r"localhost proxy configuration was detected but not mirrored", out, re.I):
        return [fix("Optional: mirror the network into WSL", "Only a warning: WSL ignores the Windows proxy. "
                    "To share it, add networkingMode=mirrored under [wsl2] in %UserProfile%\\.wslconfig, then "
                    "run wsl --shutdown.")]
    return None


@rule
def line_endings(cmd, out, code):
    """A script saved with Windows line endings (CRLF) run on Linux, Kali or WSL."""
    m = (re.search(r"(\S+): /bin/(?:ba)?sh\^M: bad interpreter", out)
         or re.search(r"/usr/bin/env: '(\w+)\\r': No such file or directory", out)
         or re.search(r"\$'\\r': command not found", out)
         or re.search(r"syntax error near unexpected token `\$'\\r''", out))
    if not m:
        return None
    script = next((w for w in cmd.split() if w.endswith((".sh", ".py", ".pl"))), "") or \
        (m.group(1) if m.lastindex and m.group(1).endswith((".sh", ".py")) else "SCRIPT.sh")
    script = script.lstrip("./") if script.startswith("./") else script
    return [fix("Convert the script to Linux line endings", "The file was saved on Windows, so every line ends "
                "in an invisible carriage return (\\r) that bash reads as part of the command.",
                f"sed -i 's/\\r$//' {script}"),
            fix("Stop it happening again", "If the script comes from git, tell git to keep LF for shell "
                "scripts: add the line `*.sh text eol=lf` to .gitattributes. In VS Code, click CRLF in the "
                "status bar and pick LF.")]


@rule
def not_executable(cmd, out, code):
    m = re.search(r"(?:bash|zsh|sh): (?:line \d+: )?(\./[^\s:]+|/[^\s:]+): Permission denied", out)
    if not m:
        return None
    path = m.group(1)
    hint = (" On /mnt/c inside WSL, chmod only sticks when the drive is mounted with the metadata option; "
            "running it with bash works either way.") if path.startswith("/mnt/") or "/mnt/" in cmd else ""
    return [fix("Make the file executable", "Linux only runs files that have the execute permission." + hint,
                f"chmod +x {path}"),
            fix("Or run it through its interpreter", "This works without changing permissions.",
                f"bash {path}" if path.endswith(".sh") else f"python3 {path}" if path.endswith(".py") else None)]


@rule
def dpkg_errors(cmd, out, code):
    if re.search(r"Sub-process /usr/bin/dpkg returned an error code \(\d+\)", out) or (
            re.search(r"Errors were encountered while processing", out)
            and program(cmd) in ("apt", "apt-get", "dpkg", "aptitude")):
        broken = re.findall(r"^\s+(\S+)$", out.split("Errors were encountered while processing:")[-1], re.M) \
            if "Errors were encountered while processing:" in out else []
        return [fix("Let dpkg finish and repair", "One package's install script failed, so apt stopped. "
                    "Finish the half-done installs, then let apt fix broken dependencies."
                    + (f" The package that failed: {', '.join(broken[:3])}." if broken else
                       " The lines just above the error name the package that failed."),
                    "sudo dpkg --configure -a && sudo apt -f install")]
    if re.search(r"sudo: unable to resolve host (\S+)", out):
        host = re.search(r"sudo: unable to resolve host (\S+?):?\s", out + " ").group(1)
        return [fix("Add the machine's name to /etc/hosts", f"The hostname '{host}' is missing from /etc/hosts. "
                    "It's only a warning, but it slows sudo down.",
                    f"echo '127.0.1.1 {host}' | sudo tee -a /etc/hosts")]
    return None


@rule
def ping_results(cmd, out, code):
    if not re.search(r"\bping\b", cmd + out, re.I):
        return None
    if re.search(r"General failure|transmit failed", out, re.I):
        return [fix("Check the network adapter", "Windows couldn't even send the ping: the adapter is "
                    "off or disconnected, or a VPN or firewall driver is blocking it. Look for an adapter with "
                    "an IP address and a gateway.", "ipconfig /all")]
    if re.search(r"Destination (?:host|net) unreachable", out, re.I):
        return [fix("No route to that address", "A router or this PC said the address can't be reached: the "
                    "machine is off, or it's on a different network (for a VM, check NAT vs host-only or "
                    "bridged).", "ipconfig" if WINDOWS else "ip route")]
    if re.search(r"Request timed out|100% (?:packet )?loss|\(100% loss\)", out, re.I):
        return [fix("No reply: off, wrong address, or ping blocked", "Windows Firewall blocks ping replies by "
                    "default, so a Windows machine can be up and still time out. Test a real port instead.",
                    "Test-NetConnection ADDRESS -Port 445" if WINDOWS else "nc -vz ADDRESS 22")]
    return None


@rule
def no_dhcp_address(cmd, out, code):
    if re.search(r"(?:IPv4 Address|Autoconfiguration IPv4 Address)[ .]*:\s*169\.254\.\d+\.\d+", out) or \
            re.search(r"\binet 169\.254\.\d+\.\d+", out):
        return [fix("Get a real address from the router", "A 169.254.x.x address means the PC asked for an "
                    "address and nobody answered (no DHCP): check the cable or Wi-Fi, then ask again.",
                    "ipconfig /release; ipconfig /renew" if WINDOWS or "ipconfig" in cmd.lower()
                    else "sudo dhclient -r; sudo dhclient")]
    return None


@rule
def windows_shares(cmd, out, code):
    m = re.search(r"System error (\d+) has occurred", out)
    if not m or program(cmd) not in ("net", "net.exe", "net1", "net1.exe", "new-smbmapping", "new-psdrive"):
        return None                       # other tools print "System error 5" too (Codex phase 18)
    n = m.group(1)
    if n == "53":
        return [fix("The share's computer can't be reached", "Wrong name or IP, the computer is off, or its "
                    "firewall blocks file sharing (port 445). Test the port:",
                    "Test-NetConnection SERVER -Port 445")]
    if n == "1219":
        return [fix("Disconnect the old connection first", "Windows allows one user name per server. `net use` "
                    "lists the connections; remove the one to that server with net use \\\\SERVER\\SHARE /delete, "
                    "then connect again.", "net use")]
    if n == "86":
        return [fix("Check the password", "The user name or password for the share is wrong.")]
    if n == "5":
        return [fix("No permission on that share", "The account you used isn't allowed in. Check the share and "
                    "folder permissions on the other computer.")]
    if n == "67":
        return [fix("Check the share name", "The \\\\server\\share path is misspelled or the share doesn't "
                    "exist. This lists the server's shares:", "net view \\\\SERVER")]
    return None


@rule
def disk_full(cmd, out, code):
    if code == 0:
        return None                       # a passing storage test may mention ENOSPC (Codex phase 18)
    if not re.search(r"No space left on device|ENOSPC|There is not enough space on the disk|"
                     r"OSError: \[Errno 28\]|disk is full", out, re.I):
        return None
    linux = re.search(r"No space left on device|Errno 28", out) and not re.search(r"[A-Z]:\\", out)
    return [fix("See which drive is full", "The disk ran out of space, so the write failed half-way.",
                "df -h" if linux else "Get-PSDrive -PSProvider FileSystem"),
            fix("Free space safely", "On Windows, Disk Cleanup (cleanmgr) removes temporary files. In WSL, "
                "deleting files doesn't shrink the virtual disk by itself." if not linux else
                "Clear old packages and logs: sudo apt clean; sudo journalctl --vacuum-size=200M.")]


@rule
def connection_refused(cmd, out, code):
    if program(cmd) in ("ssh", "scp", "sftp"):
        return None                              # ssh_rules says it better
    m = re.search(r"Failed to connect to (\S+) port (\d+)[^\n]*(?:Connection refused|Couldn't connect)|"
                  r"actively refused it|ECONNREFUSED [\d.:]*?:(\d+)|TcpTestSucceeded\s*:\s*False", out, re.I)
    if not m:
        return None
    port = next((g for g in m.groups()[1:] if g), None) if m.lastindex else None
    return [fix("Nothing is listening there", "The machine answered, but no program is listening on that "
                "port (or a firewall rejected it). Start the server, or check the port number."
                + (f" This shows what listens on {port} here:" if port else ""),
                (f"netstat -ano | findstr :{port}" if WINDOWS else f"ss -ltnp | grep :{port}") if port else None)]


@rule
def ssh_password(cmd, out, code):
    if "Permission denied, please try again" not in out or program(cmd) not in ("ssh", "scp", "sftp", "ssh.exe"):
        return None
    root = re.search(r"\broot@", cmd)
    return [fix("Wrong password" + (", or root login is off" if root else ""),
                "The server rejected the password." + (" Most Linux servers and Kali refuse root over SSH "
                                                       "(PermitRootLogin); log in as your normal user, then use sudo."
                                                       if root else " Check the user name too: it's case-sensitive."))]


PATH_MISSING = [r"Cannot find path '([^']+)' because it does not exist",
                r"FileNotFoundError: \[Errno 2\] No such file or directory: '([^']+)'",
                r"can't open file '([^']+)': \[Errno 2\]",
                r"(?:cannot access|cannot stat) '([^']+)': No such file or directory",
                r"Could not find a part of the path '([^']+)'"]


@rule
def missing_path(cmd, out, code, cwd=None):
    for pat in PATH_MISSING:
        m = re.search(pat, out)
        if not m:
            continue
        missing = m.group(1)
        folder = os.path.dirname(missing) if os.path.isabs(missing) else (cwd or os.getcwd())
        name = os.path.basename(missing.rstrip("\\/"))
        try:
            names = os.listdir(folder)
        except OSError:
            names = []
        close = difflib.get_close_matches(name, names, n=1, cutoff=0.6)
        if close:
            return [fix(f"Did you mean {close[0]}?", f"'{name}' doesn't exist in {folder}, but "
                        f"'{close[0]}' does.", cmd.replace(name, close[0], 1) if name in cmd else None)]
        return [fix("Check where the file is", f"'{missing}' doesn't exist. List the folder to see "
                    "what's there.", f'Get-ChildItem "{folder}"' if WINDOWS else f'ls -la "{folder}"')]
    return None


PY_TIP = {
    "NameError": "a name is used before it's defined — usually a typo or a missing import.",
    "TypeError": "a value is the wrong type, or a function got the wrong number of arguments.",
    "AttributeError": "something is None or the wrong object (often a function that returned nothing).",
    "ValueError": "the value is the right type but not allowed here, like int('abc').",
    "KeyError": "that key isn't in the dictionary — check the name or use .get().",
    "IndexError": "a list or string index is out of range — the item isn't there.",
    "ZeroDivisionError": "something divided by zero — guard the divisor first.",
    "IndentationError": "the indentation is off — a wrong level, or tabs mixed with spaces.",
    "TabError": "tabs and spaces are mixed — pick one (spaces) throughout the file.",
    "SyntaxError": "the code isn't valid Python at that spot (a missing :, bracket or quote).",
    "RecursionError": "a function calls itself with no stop condition — add a base case or use a loop.",
}


@rule
def python_errors(cmd, out, code):
    m = None
    for m in re.finditer(r'File "([^"]+)", line (\d+)', out):
        pass
    kind = re.search(r"^(SyntaxError|IndentationError|TabError|NameError|TypeError|AttributeError|"
                     r"ValueError|KeyError|IndexError|ZeroDivisionError|RecursionError)\b.*$", out, re.M)
    if not (m and kind):
        return None
    path, line = m.group(1), m.group(2)
    if "site-packages" in path or "<frozen" in path:
        return None
    k = kind.group(1)
    base = os.path.basename(path)
    if "Missing parentheses in call to 'print'" in out:
        return [fix("That's Python 2 code", "This was written for Python 2. In Python 3 print is a "
                    "function — it needs parentheses: print(x). Jarvis can convert it; just ask.")]
    tip = PY_TIP.get(k, "")
    return [fix(f"{k} at line {line} of {base}",
                f"{kind.group(0).strip()[:140]} — {tip} Jarvis can fix it for you: say "
                f"“fix {base}”, or after saving a script run test_code to run and auto-fix it.")]


@rule
def python_runtime(cmd, out, code):
    """Common runtime tracebacks that aren't about syntax: file paths, permissions, encoding, imports."""
    fixes = []
    m = (re.search(r"FileNotFoundError:.*?['\"]([^'\"]+)['\"]", out)
         or re.search(r"\[Errno 2\] No such file or directory:?\s*['\"]([^'\"]+)['\"]", out))
    if m:
        fixes.append(fix("The file path is wrong or relative",
                         f"Python looked for '{m.group(1)}' and didn't find it. A relative path is read "
                         "from the folder you run in, not the script's folder. Use the full path, or build "
                         "it from the script: os.path.join(os.path.dirname(__file__), 'name')."))
    if re.search(r"PermissionError: \[(?:Errno 13|WinError 5)\]", out):
        fixes.append(fix("Permission denied on a file",
                         "The file is open in another program, is read-only, or sits in a protected "
                         "folder. Close anything using it and retry; only run Jarvis as administrator if "
                         "it's a system folder."))
    if "UnicodeDecodeError" in out:
        fixes.append(fix("Read the file as UTF-8",
                         "Python guessed the wrong text encoding. Open it with the encoding set: "
                         "open(path, encoding='utf-8') — add errors='replace' to skip odd bytes."))
    if re.search(r"UnicodeEncodeError:.*charmap|'charmap' codec can't encode", out):
        fixes.append(fix("Let the console print Unicode",
                         "The Windows console's default codepage can't show those characters. Switch "
                         "Python's output to UTF-8.", "$env:PYTHONIOENCODING = 'utf-8'; chcp 65001"))
    m = re.search(r"ImportError: cannot import name '(\w+)' from '([\w.]+)'", out)
    if m:
        fixes.append(fix(f"'{m.group(1)}' isn't in {m.group(2)}",
                         "Either the name is misspelled, it moved or was removed in a newer version of "
                         "the package, or two files import each other (a circular import). Check the "
                         "package's current docs for the right name."))
    if re.search(r"json\.decoder\.JSONDecodeError|JSONDecodeError", out):
        fixes.append(fix("The JSON is empty or malformed",
                         "json.loads got text that isn't valid JSON — often an empty file, a trailing "
                         "comma, or single quotes. Print what you're parsing and guard empty input first."))
    m = re.search(r"can't open file '([^']+)':.*\[Errno 2\]", out)
    if m:
        fixes.append(fix("Python can't find that script",
                         f"'{m.group(1)}' isn't in this folder. List the folder to check the name, or pass "
                         "the full path.", "Get-ChildItem *.py" if WINDOWS else "ls *.py"))
    return fixes or None


@rule
def node_npm(cmd, out, code):
    fixes = []
    m = re.search(r"(?:Cannot find module|Error: Cannot find module) '([^']+)'", out)
    if m and not m.group(1).startswith((".", "/", "\\")):
        pkg = m.group(1).split("/")[0] if not m.group(1).startswith("@") else "/".join(m.group(1).split("/")[:2])
        fixes.append(fix(f"Install the '{pkg}' package",
                         "Node can't find that module; install it into this project.", f"npm install {pkg}"))
    if re.search(r"ENOENT.*package\.json|Could not read package\.json|no such file or directory, open '.*package\.json'", out):
        fixes.append(fix("There's no package.json here",
                         "npm needs a project file. Create one, or move into the project folder first.",
                         "npm init -y"))
    if re.search(r"npm ERR! code EACCES|Error: EACCES", out):
        fixes.append(fix("npm hit a permission error",
                         "Avoid global installs that need admin. Install into the project (npm install "
                         "NAME). Only reopen Jarvis as administrator if a global tool really needs it."))
    if re.search(r"npm ERR! code (ELIFECYCLE|ERESOLVE|EINTEGRITY)", out):
        fixes.append(fix("Reinstall node_modules cleanly",
                         "A dependency clash or a half-finished install. Remove node_modules and install "
                         "again from scratch.",
                         "Remove-Item -Recurse -Force node_modules, package-lock.json; npm install" if WINDOWS
                         else "rm -rf node_modules package-lock.json && npm install"))
    return fixes or None


def _pip_target(cmd):
    toks = cmd.split()
    if "install" in toks:
        after = [t for t in toks[toks.index("install") + 1:] if not t.startswith("-")]
        return " ".join(after)
    return ""


@rule
def pip_ssl(cmd, out, code):
    if re.search(r"CERTIFICATE_VERIFY_FAILED|SSLCertVerificationError|SSLError.*certificate", out) \
            and ("pip" in cmd or "pip" in out):
        pkg = _pip_target(cmd) or "PACKAGE"
        return [fix("pip couldn't verify the HTTPS certificate",
                    "Usually a proxy or antivirus intercepting HTTPS, or the system clock being wrong. "
                    "First check the clock; as a one-off you can trust PyPI's own hosts.",
                    f"python -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org {pkg}")]
    return None


@rule
def timed_out(cmd, out, code):
    if "[timed out" in out or (code == -1 and not out.strip()):
        return [fix("It was probably waiting for you to type", "Commands in Jarvis have no "
                    "keyboard. Add the option that skips questions (like -y, --yes, or "
                    "--accept-package-agreements), or run it in a normal terminal.")]
    return None


_KNOWN = None
BASE_COMMANDS = ["nmap", "ncat", "git", "python", "py", "pip", "winget", "ollama", "ping", "ipconfig",
                 "tracert", "nslookup", "netstat", "curl", "ssh", "scp", "wsl", "node", "npm", "npx",
                 "code", "docker", "tshark", "hashcat", "java", "javac", "cargo", "go", "notepad",
                 "explorer", "whoami", "systeminfo", "tasklist", "taskkill", "netsh", "arp", "route",
                 "certutil", "Get-ChildItem", "Get-Process", "Stop-Process", "Get-Content", "Set-Location",
                 "Test-NetConnection", "Get-NetTCPConnection", "Resolve-DnsName", "Get-Command",
                 "Get-Service", "Start-Service", "Get-NetIPAddress", "Get-NetAdapter", "Get-FileHash",
                 "Invoke-WebRequest", "Expand-Archive", "Select-String", "Get-Help", "Get-Volume",
                 "Get-CimInstance", "Remove-Item", "Copy-Item", "Move-Item", "New-Item", "Get-Date",
                 "Clear-Host", "Write-Output", "Get-WinEvent", "Get-LocalUser", "Get-MpComputerStatus"]


def known_commands():
    global _KNOWN
    if _KNOWN is None:
        names = set(BASE_COMMANDS)
        for d in os.environ.get("PATH", "").split(os.pathsep)[:60]:
            try:
                for f in os.listdir(d):
                    stem, ext = os.path.splitext(f)
                    if ext.lower() in (".exe", ".cmd", ".bat") or (not WINDOWS and not ext):
                        names.add(stem)
            except OSError:
                continue
        _KNOWN = sorted(names)
    return _KNOWN


def suggest(command, output, code=1, cwd=None, limit=4):
    command, output = command or "", output or ""
    found, seen = [], set()
    for r in RULES:
        try:
            res = r(command, output, code, cwd) if r is missing_path else r(command, output, code)
        except Exception:  # noqa: BLE001 - a broken rule must never break Jarvis
            res = None
        for f in res or []:
            key = (f["title"], f.get("command"))
            if key in seen:
                continue
            seen.add(key)
            f["rule"] = r.__name__
            found.append(f)
    return found[:limit]


def as_text(fixes):
    """For the model: the offline fixes, so its explanation agrees with them."""
    if not fixes:
        return ""
    lines = ["Offline fixer suggestions (rule-based, usually right):"]
    for f in fixes:
        lines.append(f"- {f['title']}: {f['why']}" + (f"\n  Command: {f['command']}" if f.get("command") else ""))
    return "\n".join(lines)
