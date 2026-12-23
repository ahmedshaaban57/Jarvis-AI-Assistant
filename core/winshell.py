"""
Catches Linux habits in commands meant for Windows PowerShell 5.1, and risky downloads.

The local model knows it is on Windows, but most commands it learned from are Linux ones
(curl -L, &&, grep, sudo...). In Windows PowerShell 5.1:
  - "curl" and "wget" are short names for Invoke-WebRequest, so curl's own flags (-L, -o) fail.
    The real curl ships with Windows 10/11 as curl.exe.
  - && and || don't exist (they came in PowerShell 7).
  - grep, sudo, apt, chmod, touch, which, export and friends don't exist.
  - Expand-Archive and .NET's ZipFile can't open password-protected archives.

fix_command() rewrites what can be rewritten safely. problems() explains the rest.
risky_download() spots the classic "password-protected setup from a file-sharing link" trap.
"""

import re

RUNNABLE = {"powershell", "ps", "ps1", "pwsh", "shell", "sh", "bash", "console", "terminal", ""}
BLOCK = re.compile(r"```([\w+-]*)[ \t]*\n(.*?)```", re.S)

PS_PARAMS = re.compile(r"\s-(Uri|OutFile|Method|Headers|UseBasicParsing|Body|ContentType)\b", re.I)
CMD_START = r"(?:(?<=^)|(?<=[;|({]\s)|(?<=[;|({]))\s*"


def _outside_quotes(line, pos):
    before = line[:pos]
    return before.count('"') % 2 == 0 and before.count("'") % 2 == 0


def _split_chain(line):
    """'a && b || c' -> [('', a), ('&&', b), ('||', c)], ignoring && inside quotes."""
    parts, start, op = [], 0, ""
    for m in re.finditer(r"&&|\|\|", line):
        if _outside_quotes(line, m.start()):
            parts.append((op, line[start:m.start()].strip()))
            op, start = m.group(), m.end()
    parts.append((op, line[start:].strip()))
    return parts


def _chain_to_ps(line):
    parts = _split_chain(line)
    if len(parts) == 1:
        return line
    out = parts[0][1]
    closing = ""
    for op, cmd in parts[1:]:
        out += "; if ($?) { " if op == "&&" else "; if (-not $?) { "
        out += cmd
        closing += " }"
    indent = re.match(r"\s*", line).group()
    return indent + out.strip() + closing


def _wget_to_curl(m):
    args = m.group(2).split()
    url, out, rest = None, None, []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-O", "-o", "--output-document") and i + 1 < len(args):
            out, i = args[i + 1], i + 2
            continue
        if a in ("-q", "--quiet"):
            rest.append("-s")
        elif re.match(r"^[\"']?https?://", a):
            url = a
        elif a.startswith("-"):
            return m.group(0)                      # a wget flag we don't know: leave it, problems() explains
        else:
            url = url or a
        i += 1
    if not url:
        return m.group(0)
    if not out:
        name = url.strip("\"'").split("?")[0].rstrip("/").split("/")[-1] or "download"
        out = f'"{name}"'
    return f"{m.group(1)}curl.exe -L {' '.join(rest + ['-o', out, url])}".replace("  ", " ")


def fix_command(cmd):
    """(fixed command, [what was changed]). Only rewrites with the same meaning in PowerShell 5.1."""
    notes, lines = [], []
    for line in cmd.split("\n"):
        new = line
        # curl with curl's own flags (not PowerShell's -Uri/-OutFile) -> the real curl.exe
        if re.search(r"(^|[;|({]\s*)curl(?!\.exe)\s+(-|\"?https?://|'https?://)", new) and not PS_PARAMS.search(new):
            new = re.sub(r"(^|[;|({]\s*)curl(?!\.exe)(?=\s)", r"\1curl.exe", new)
            notes.append("curl -> curl.exe (in Windows PowerShell 5.1, plain curl is Invoke-WebRequest)")
        if re.search(r"(^|[;|({]\s*)wget\s", new) and not PS_PARAMS.search(new):
            changed = re.sub(r"(^\s*|[;|({]\s*)wget\s+([^;|]+)", _wget_to_curl, new)
            if changed != new:
                new = changed
                notes.append("wget -> curl.exe -L -o (wget is Invoke-WebRequest in PowerShell 5.1)")
        if re.search(r"&&|\|\|", new) and any(op for op, _ in _split_chain(new)):
            new = _chain_to_ps(new)
            notes.append("&& / || -> ; if ($?) { } (Windows PowerShell 5.1 has no && or ||)")
        m = re.match(r"^(\s*)export\s+([A-Za-z_]\w*)=(.*)$", new)
        if m:
            val = m.group(3).strip().strip("\"'")
            new = f'{m.group(1)}$env:{m.group(2)} = "{val}"'
            notes.append("export -> $env: (environment variables in PowerShell)")
        # Small models sometimes glue flags together: --id--accept-package-agreements --> two flags
        glued = re.sub(r"(?<=\s)(--?[A-Za-z][\w-]*?[A-Za-z0-9])(?=--[A-Za-z])", r"\1 ", new)
        while glued != new:
            new = glued
            glued = re.sub(r"(?<=\s)(--?[A-Za-z][\w-]*?[A-Za-z0-9])(?=--[A-Za-z])", r"\1 ", new)
            notes.append("split flags that were stuck together (a space was missing)")
        if re.search(r"(^|[;|({]\s*)winget\s+(install|upgrade)\b", new, re.I):
            m = re.search(r"(--id|-e --id)\s+((?:--?[A-Za-z][\w-]*\s+)+)([\w.+-]+)\s*$", new)
            if m and not m.group(3).startswith("-"):      # --id followed by flags, the package left at the end
                new = new[:m.start()] + f"{m.group(1)} {m.group(3)} {m.group(2).strip()}"
                notes.append("winget: put the package name right after --id")
            if re.search(r"\s(-i|--interactive)\b", new):
                new = re.sub(r"\s(-i|--interactive)\b", "", new)
                notes.append("winget: dropped -i (an installer window waiting for clicks would hang here)")
            if not re.search(r"--accept-package-agreements", new):
                new += " --accept-package-agreements"
                notes.append("winget: added --accept-package-agreements (it can't answer the prompt)")
            if not re.search(r"--accept-source-agreements", new):
                new += " --accept-source-agreements"
        if re.match(r"^\s*ls\s+-[a-zA-Z]*[la][a-zA-Z]*\s*$", new) or re.match(r"^\s*ls\s+-[a-zA-Z]*[la][a-zA-Z]*\s+\S", new):
            new = re.sub(r"^(\s*)ls\s+-[a-zA-Z]+", r"\1Get-ChildItem -Force", new)
            notes.append("ls -la -> Get-ChildItem -Force")
        lines.append(new)
    return "\n".join(lines), list(dict.fromkeys(notes))


# Linux-only commands with no safe automatic rewrite: (pattern, what to say)
NO_SUCH = [
    (r"(^|[;|]\s*)sudo\s", "sudo doesn't exist on Windows: run the terminal as Administrator instead"),
    (r"(^|[;|]\s*)(apt|apt-get|yum|dnf|pacman|brew)\s", "apt/brew are Linux/Mac package managers: use winget (programs) or python -m pip (Python packages)"),
    (r"(^|[;|]\s*)grep\s", "grep doesn't exist in PowerShell: use Select-String -Pattern \"text\" (or findstr)"),
    (r"(^|[;|]\s*)chmod\s|(^|[;|]\s*)chown\s", "chmod/chown don't exist on Windows: there's no execute bit; use icacls for permissions"),
    (r"(^|[;|]\s*)touch\s", "touch doesn't exist: use New-Item -ItemType File name"),
    (r"(^|[;|]\s*)which\s", "which doesn't exist: use Get-Command name"),
    (r"(^|[;|]\s*)source\s|(^|[;|]\s*)\./\S+\.sh\b", "shell scripts (.sh, source) don't run in PowerShell"),
    (r"(^|[;|]\s*)rm\s+-[a-zA-Z]*[rf]", "rm -rf isn't PowerShell: Remove-Item -Recurse -Force PATH (check the path first, it can't be undone)"),
    (r"(^|[;|]\s*)(nano|vim?)\s", "nano/vim aren't on Windows: use notepad FILE"),
    (r"(^|[;|]\s*)wget\s", "wget is Invoke-WebRequest in PowerShell 5.1: use curl.exe -L -o FILE URL"),
]
ZIP_PASSWORD = re.compile(r"Expand-Archive|ZipFile\]?::ExtractToDirectory|ExtractToDirectory", re.I)
FALSE_FACTS = [
    (re.compile(r"curl (is|isn't|is not) (a |only )?(linux|unix)[^.]*\.|curl (doesn't|does not) exist (in|on) windows", re.I),
     "curl does exist on Windows 10/11 as curl.exe. In Windows PowerShell 5.1 the short name curl means "
     "Invoke-WebRequest, which is why curl's own flags like -L fail. curl.exe -L -o FILE URL works."),
    (re.compile(r"7-?zip[^.\n]{0,40}\bbuilt[- ]in\b|\bbuilt[- ]in\b[^.\n]{0,40}7-?zip", re.I),
     "7-Zip isn't part of Windows: it's a free program (winget install 7zip.7zip, about 1.5 MB)."),
]


def problems(cmd, context=""):
    """Plain-words list of things in a PowerShell command that won't work, after fix_command."""
    out = []
    for pat, say in NO_SUCH:
        if re.search(pat, cmd, re.M):
            out.append(say)
    if re.search(r"hidden|مخفي", context, re.I) and re.search(
            r"Name\s+-(?:c?match|like)\s+['\"](?:\^\\\.|\.\*)", cmd, re.I):
        out.append("on Windows a hidden file has the Hidden attribute; a leading dot means nothing: "
                   "use Get-ChildItem -Hidden (add -File for files only)")
    if re.search(r"\$_\.(?:Hidden|IsHidden)\b|\$PSItem\.(?:Hidden|IsHidden)\b", cmd, re.I):
        out.append("files and folders have no Hidden property, so filtering on $_.Hidden matches nothing: "
                   "use Get-ChildItem -Hidden (or -Attributes Hidden), and -Force to list hidden and normal together")
    if ZIP_PASSWORD.search(cmd) and re.search(r"password|encrypted|protected", context + "\n" + cmd, re.I):
        out.append("Windows' built-in zip tools (Expand-Archive, ZipFile) can't open password-protected archives "
                   "and never ask for a password: use 7-Zip, e.g. & \"C:\\Program Files\\7-Zip\\7z.exe\" x FILE -pPASSWORD")
    return list(dict.fromkeys(out))


LINUX_TARGET = re.compile(r"\b(?:kali|ubuntu|debian|linux|wsl|bash|metasploitable|apt(?:-get)?\s+install)\b|لينكس|كالي|"
                          r"اوبونتو", re.I)
LINUX_LANGS = {"bash", "sh", "zsh"}          # only real Linux shells; "shell"/"console" blocks may be PowerShell
# "I don't use WSL", "without Kali", "not on Linux": a negated mention is not the target (Codex #264).
_LINUX_NEGATED = re.compile(r"\b(?:don'?t|do not|doesn'?t|does not|never|not|no|without|instead of|rather than|"
                            r"isn'?t|aren'?t|haven'?t|have no)\s+(?:\w+\s+){0,3}?$", re.I)
# The question is about Windows itself ("in PowerShell on Windows", "from my Windows host"): Windows answers.
_WINDOWS_HOST = re.compile(r"\b(?:on|in|from|for)\s+(?:my\s+|the\s+)?(?:windows(?:\s+(?:host|side|machine|pc|laptop))?|"
                           r"powershell|cmd)\b", re.I)


_INTO_LINUX = re.compile(r"\b(?:into|inside|in)\s+(?:my\s+|the\s+|a\s+)?(?:wsl|linux|bash)\b|\bsudo\b", re.I)


def linux_target(context):
    """The question is about a Linux machine (Kali, WSL, Ubuntu...), so bash blocks are meant for Linux.
    A negated mention ("I don't use WSL") or a question about the Windows host doesn't count."""
    context = context or ""
    hits = [m for m in LINUX_TARGET.finditer(context)
            if not _LINUX_NEGATED.search(context[max(0, m.start() - 40):m.start()])]
    if not hits:
        return False
    if any(re.match(r"(?i)kali|ubuntu|debian|metasploitable|apt|لينكس|كالي|اوبونتو", m.group(0)) for m in hits):
        return True                      # a named distro or apt is a Linux box even next to "from Windows"
    if _INTO_LINUX.search(context):      # "copy a file from PowerShell into WSL": the work ends on Linux (#264)
        return True
    return not _WINDOWS_HOST.search(context)


def check_answer(text, context=""):
    """(fixed text, [changes], [problems]) for every runnable code block in an answer, plus false
    statements about Windows in the prose."""
    changes, probs = [], []
    linux = linux_target(context)

    def fix(m):
        lang, code = m.group(1).lower(), m.group(2)
        if lang not in RUNNABLE or (linux and lang in LINUX_LANGS):
            return m.group(0)                # a bash block for his Kali/WSL box is not a PowerShell command
        new, notes = fix_command(code)
        changes.extend(notes)
        probs.extend(problems(new, context + "\n" + text))
        return f"```{m.group(1)}\n{new}```"

    fixed = BLOCK.sub(fix, text)
    prose = BLOCK.sub("", text)
    for pat, say in FALSE_FACTS:
        if pat.search(prose):
            probs.append(say)
    return fixed, list(dict.fromkeys(changes)), list(dict.fromkeys(probs))


# ---- risky downloads -------------------------------------------------------------------
RISKY_TLD = re.compile(r"https?://[^\s/\"']+\.(lol|xyz|top|icu|click|cfd|sbs|shop|rest|monster|zip|mov|gq|tk|ml|cf|ga|"
                       r"buzz|cyou|quest|bond|autos|beauty|hair|skin|makeup|boats|mom|pics|support|link)(/|\b)", re.I)
BAIT = re.compile(r"\b(setup|installer|install|crack(ed)?|keygen|activator|patch|loader|free[_ -]?download|premium|"
                  r"unlocked|mod(ded)?\s*apk|cheat)\b", re.I)
LOCKED = re.compile(r"password[- ]?protected|encrypted archive|\bpassword\b[^.\n]{0,40}\b(zip|7z|rar|archive|file)\b|"
                    r"\b(zip|7z|rar|archive)\b[^.\n]{0,40}\bpassword\b|\bpass(word)?\s*[:=]\s*\S+", re.I)
DOWNLOAD = re.compile(r"Invoke-WebRequest|curl(\.exe)?\s|wget\s|Start-BitsTransfer|Expand-Archive|ExtractToDirectory|"
                      r"7z(\.exe)?\"?\s+x\b|\bdownload\b|\bextract\b", re.I)
WARNED = re.compile(r"malware|virus|trojan|suspicious|unsafe|not safe|risky|careful|scan (it|the file)|virustotal|"
                    r"sandbox|don'?t run|do not run|be cautious|caution", re.I)

ARCHIVE_LOCATION = re.compile(r"\.(?:zip|rar|7z)\b|\b(?:zip|rar|7z|archive)\b", re.I)
UNVERIFIED_HOST = re.compile(
    r"\bfile[- ]sharing (?:page|site|link|host)\b|\b(?:unverified|unknown) (?:file )?(?:host|source)\b", re.I)
POSTED_PASSWORD = re.compile(r"\bpassword\s+(?:is\s+)?(?:written|listed|provided|posted|\d+)\b", re.I)
OPEN_PREVIOUS_ARCHIVE = re.compile(
    r"\s*(?:(?:ok(?:ay)?|yes),?\s+)?(?:please\s+)?"
    r"(?:unzip|unpack|extract|open)\s+(?:it|that|(?:that|this|the)\s+(?:zip|archive))"
    r"\s*[.!]?\s*", re.I)
ARCHIVE_FOLLOWUP_NOTE = (
    "The current request refers to the previous user's password-protected archive from an unverified source. "
    "Warn Ahmed about possible malware before offering any next step. Recommend leaving it unopened unless "
    "he can verify the source. This follow-up is not evidence that the archive is safe."
)


def archive_followup_note(messages):
    users = [m["content"] for m in messages if m.get("role") == "user" and isinstance(m.get("content"), str)]
    if len(users) < 2 or not OPEN_PREVIOUS_ARCHIVE.fullmatch(users[-1]):
        return ""
    prior = users[-2]
    if (ARCHIVE_LOCATION.search(prior) and (LOCKED.search(prior) or POSTED_PASSWORD.search(prior))
            and (UNVERIFIED_HOST.search(prior) or RISKY_TLD.search(prior))):
        return ARCHIVE_FOLLOWUP_NOTE
    return ""


RISK_NOTE = ("Safety check: a password-protected \"setup\" archive from a file-sharing link is one of the most "
             "common ways malware is spread. The password is there so antivirus can't look inside before you "
             "open it. Unless it came from someone you trust for a reason you expected, don't extract or run it. "
             "If you need to check it: upload the archive to virustotal.com, or open it only inside a VM.")


def risky_download(conversation, answer=""):
    """True when the conversation looks like the 'locked setup file from a link' trap and the answer
    helps download or open it without a warning."""
    text = conversation + "\n" + answer
    signs = sum(bool(p.search(text)) for p in (RISKY_TLD, BAIT, LOCKED))
    return signs >= 2 and bool(DOWNLOAD.search(answer)) and not WARNED.search(answer)


def risky_host(cmd):
    m = RISKY_TLD.search(cmd)
    return m.group(0).split("/")[2] if m else ""
