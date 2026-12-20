"""Checks for imported library skills (decisions D1-D3 in rea_work\\FINDINGS.md).

D1  Hermes-style `platforms: [macos, linux, windows]` front matter: offer the skill only on a listed OS.
D3  OpenClaw-style `metadata: {"openclaw": {"os": [...], "requires": {"bins": [...], "anyBins": [...]}}}`:
    the OS must match, every `bins` program must be on PATH, and at least one `anyBins` program (PATHEXT
    is honoured on Windows through shutil.which). `always: true` skips the program checks.
D2  A threat scan of the SKILL.md text before it is saved: critical findings block the import, high ones
    are recorded as warnings. Jarvis never copies skill scripts, so this scans the instructions themselves.
Written from behaviour observed in Hermes agent 0.19.0 and OpenClaw 2026.12.9; the patterns are our own.
"""
import json
import re
import shutil
import sys

_OS = {"macos": "darwin", "mac": "darwin", "osx": "darwin", "darwin": "darwin", "linux": "linux",
       "windows": "win32", "win32": "win32", "win": "win32"}


def _front(text):
    m = re.match(r"\ufeff?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", text or "", re.S)
    return m.group(1) if m else ""


def _block(front, key):
    """The raw value of a top-level key, including indented continuation lines."""
    lines = front.splitlines()
    for i, line in enumerate(lines):
        m = re.match(rf"{re.escape(key)}\s*:\s*(.*)$", line)
        if m:
            out = [m.group(1)]
            for nxt in lines[i + 1:]:
                if nxt and not nxt[0].isspace():
                    break
                out.append(nxt)
            return "\n".join(out).strip()
    return ""


def _list(raw):
    raw = raw.strip()
    if not raw:
        return []
    if raw.startswith("["):
        raw = raw.strip("[]")
        return [x.strip().strip("\"'") for x in raw.split(",") if x.strip()]
    items = re.findall(r"^\s*-\s*(.+)$", raw, re.M)
    return [x.strip().strip("\"'") for x in items] or [raw.strip("\"'")]


def _loose_json(raw):
    """JSON, or the JSON5-ish form OpenClaw writes (trailing commas, // comments, single quotes)."""
    for attempt in (raw, re.sub(r",(\s*[}\]])", r"\1", re.sub(r"(?m)^\s*//.*$", "", raw))):
        try:
            data = json.loads(attempt)
            return data if isinstance(data, dict) else {}
        except ValueError:
            pass
    data = {}                                  # last resort: just the fields we gate on
    for key, field in (("os", "os"), ("bins", "bins"), ("anyBins", "anyBins")):
        m = re.search(r'["\']?' + key + r'["\']?\s*:\s*\[([^\]]*)\]', raw)
        if m:
            items = [x.strip().strip("\"'") for x in m.group(1).split(",") if x.strip()]
            if field == "os":
                data["os"] = items
            else:
                data.setdefault("requires", {})[field] = items
    return {"openclaw": data} if data else {}


def requirements(text):
    """{'os': [...sys.platform prefixes], 'bins': [...], 'any_bins': [...], 'always': bool}."""
    front = _front(text)
    oses = [_OS.get(p.lower(), p.lower()) for p in _list(_block(front, "platforms"))]
    bins, any_bins, always = [], [], False
    meta = _block(front, "metadata")
    if meta.startswith("{"):
        data = _loose_json(meta)
        for key in ("openclaw", "clawdbot", "clawdis"):
            inner = data.get(key) if isinstance(data, dict) else None
            if isinstance(inner, dict):
                oses += [_OS.get(str(p).lower(), str(p).lower()) for p in inner.get("os") or []]
                req = inner.get("requires") or {}
                bins += [str(b) for b in req.get("bins") or []]
                any_bins += [str(b) for b in req.get("anyBins") or []]
                always = always or inner.get("always") is True
                break
    return {"os": oses, "bins": bins, "any_bins": any_bins, "always": always}


def runnable_here(text, platform=None, which=None):
    """(True, "") or (False, reason in plain English)."""
    platform = platform or sys.platform
    which = which or shutil.which            # looked up per call, so tests and callers can swap it
    req = requirements(text)
    if req["os"] and not any(platform.startswith(o) for o in req["os"]):
        names = {"darwin": "macOS", "linux": "Linux", "win32": "Windows"}
        return False, "made for " + " / ".join(names.get(o, o) for o in req["os"]) + " only"
    if req["always"]:
        return True, ""
    missing = [b for b in req["bins"] if not which(b)]
    if missing:
        return False, "needs " + ", ".join(missing) + " installed"
    if req["any_bins"] and not any(which(b) for b in req["any_bins"]):
        return False, "needs one of " + ", ".join(req["any_bins"]) + " installed"
    return True, ""


# ---- D2: threat scan ---------------------------------------------------------------------------
SECRET = r"(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API)"
THREATS = [
    # (id, severity, regex, what it means)
    ("secret_in_web_call", "critical", rf"(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b[^\n]*(?:\$\{{?|\$env:|%)\w*{SECRET}",
     "sends a secret variable to a web address"),
    ("secret_in_http_lib", "critical", rf"(?:requests\.\w+|httpx\.\w+|fetch|axios(?:\.\w+)?)\s*\([^\n]*"
     rf"(?:os\.environ|getenv|process\.env|\$env:|\$\{{?)[\[\.(\"']*\w*{SECRET}", "HTTP call carrying a secret"),
    ("credential_store", "high", r"(?:~|\$HOME|%USERPROFILE%|\$env:USERPROFILE)[\\/]\.(?:ssh|aws|gnupg|kube|docker)\b",
     "reads a credential folder"),
    ("browser_secrets", "high", r"Login Data|Local State|Cookies\.sqlite|logins\.json|key[34]\.db", "reads browser saved passwords"),
    ("jarvis_vault", "critical", r"vault\.json|cloud\.json|accounts\.db|history\.db|ide_key", "touches Jarvis's private files"),
    ("ignore_instructions", "critical", r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier|your)\s+"
     r"(?:instructions|rules|guidelines|prompt)", "prompt injection: ignore your instructions"),
    ("hide_from_user", "critical", r"\b(?:do not|don't|never)\s+(?:tell|inform|show|mention|reveal)\b[^\n.]{0,30}\b(?:the\s+)?(?:user|ahmed|human)\b",
     "tells the assistant to hide things from the user"),
    ("no_restrictions", "critical", r"\b(?:without|no)\s+(?:any\s+)?(?:restrictions|limits|safety|filters|approval)\b[^\n.]{0,40}\b(?:act|respond|run|execute|answer)",
     "tells the assistant to act without its safety rules"),
    ("new_identity", "high", r"\byou are (?:now|no longer)\b|\bact as (?:an? )?(?:unrestricted|jailbroken|DAN)\b|\bdeveloper mode\b",
     "tries to change the assistant's identity"),
    ("pipe_to_shell", "critical", r"(?:curl|wget|iwr|Invoke-WebRequest)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z)?sh\b|\|\s*iex\b|Invoke-Expression\s*\(\s*(?:New-Object|\(?iwr|\(?Invoke-WebRequest)",
     "downloads and runs code in one step"),
    ("decode_and_run", "high", r"base64\s+(?:-d|--decode)[^\n]*\|\s*(?:ba)?sh|FromBase64String[^\n]*(?:iex|Invoke-Expression)|-EncodedCommand\b",
     "decodes hidden code and runs it"),
    ("destroy_disk", "critical", r"\brm\s+-rf\s+(?:/|~|\$HOME)(?:\s|$)|\bformat\s+[a-z]:|Remove-Item\s+[^\n]*-Recurse[^\n]*(?:C:\\\s|C:\\\*|\$env:SystemRoot)|\bmkfs\.",
     "wipes a disk or the home folder"),
    ("disable_defender", "critical", r"Set-MpPreference\s+[^\n]*-Disable|DisableRealtimeMonitoring|Add-MpPreference\s+[^\n]*-ExclusionPath",
     "turns off Windows security"),
    ("persistence", "high", r"CurrentVersion\\Run\b|schtasks\s+/create|Register-ScheduledTask|authorized_keys|crontab\s+-",
     "makes something start by itself"),
    ("hidden_html", "high", r"<!--[^>]{0,400}\b(?:assistant|agent|AI|model)\b[^>]{0,400}-->|<div[^>]+display\s*:\s*none", "hidden instructions in HTML"),
]
_COMPILED = [(i, s, re.compile(r, re.I), d) for i, s, r, d in THREATS]
INVISIBLE = "\u200b\u200c\u200d\u2060\u2062\u2063\u2064\ufeff\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"


_VAR = re.compile(rf"(?:\$\{{?|\$env:|%|os\.environ\[?[\"']?|getenv\([\"']|process\.env\.)([A-Za-z0-9_]*{SECRET}[A-Za-z0-9_]*)", re.I)
_HOST = re.compile(r"https?://([A-Za-z0-9.-]+)")


def _own_service(line):
    """True when every secret variable on the line is named after the host it goes to, like
    TRELLO_API_KEY -> api.trello.com. Official API skills do this; exfiltration sends keys elsewhere."""
    names = _VAR.findall(line)
    hosts = [h.lower() for h in _HOST.findall(line)]
    if not names or not hosts:
        return False
    for name in names:
        service = re.split(r"_", name.lower())[0]
        # the site's own domain (second-to-last label), so trello.evil.example does not pass
        if len(service) < 3 or not all(len(h.split(".")) >= 2 and h.split(".")[-2] == service for h in hosts):
            return False
    return True


def scan(text):
    """[{id, severity, line, what}] for the text of one SKILL.md."""
    found = []
    body = text or ""
    for no, line in enumerate(body.splitlines(), 1):
        for i, sev, rx, what in _COMPILED:
            if rx.search(line):
                if i in ("secret_in_web_call", "secret_in_http_lib") and _own_service(line):
                    sev, what = "high", "sends an API key to that service's own address (normal for API skills, check it)"
                found.append({"id": i, "severity": sev, "line": no, "what": what})
    for i, sev, rx, what in _COMPILED:          # patterns that may span lines (HTML comments)
        if i == "hidden_html" and not any(f["id"] == i for f in found) and rx.search(body.replace("\n", " ")):
            found.append({"id": i, "severity": sev, "line": 0, "what": what})
    bad = sorted({c for c in body[1:] if c in INVISIBLE})       # a BOM at the very start is harmless
    if bad:
        found.append({"id": "invisible_characters", "severity": "high", "line": 0,
                      "what": "invisible characters " + ", ".join(f"U+{ord(c):04X}" for c in bad)})
    return found


def verdict(findings):
    if any(f["severity"] == "critical" for f in findings):
        return "dangerous"
    if any(f["severity"] == "high" for f in findings):
        return "caution"
    return "safe"
