"""
Rya (Dir3, Ahmed's antivirus) checks what Jarvis downloads before anything opens or runs it.

Jarvis calls `dir3 scan --json <path>` after every download (a file or a GitHub repo) and when the
agent asks for a scan. A malicious or suspicious result is remembered, and a command that would
run that file then needs Ahmed's explicit yes, with Rya's reason shown on the card.

Honesty rules: a file Rya couldn't scan is never called safe. If Rya isn't installed, couldn't
check every engine, or timed out, Jarvis says exactly that.

Where Rya lives: config "rya_folder" (the Dir3 folder, or dir3.bat itself). If that's empty, Jarvis
looks for a dir3 command on PATH and for a Dir3 folder in the usual places.
"""

import re
import json
import os
import shutil
import subprocess
import threading
from urllib.parse import urlsplit

TIMEOUT = 180                       # seconds; a big repo can take a while
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FLAGGED = {}                        # normcased path -> {"verdict", "score", "why"} for this run of Jarvis
_LOCK = threading.Lock()


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _from_folder(c):
    """(command, cwd) for a Dir3 folder or launcher, or None."""
    if os.path.isfile(c) and c.lower().endswith((".bat", ".cmd", ".exe")):
        return [c], os.path.dirname(c) or None
    if os.path.isdir(c) and os.path.isdir(os.path.join(c, "dir3")):
        py = os.path.join(c, ".venv", "Scripts", "python.exe")
        if os.path.isfile(py):          # the signed venv Python, as dir3.bat does (Smart App Control)
            return [py, "-m", "dir3"], c
        bat = os.path.join(c, "dir3.bat")
        if os.path.isfile(bat):
            return [bat], c
    return None


def candidates(home=None):
    home = home or os.path.expanduser("~")
    bases = [home, os.path.join(home, "Desktop"), os.path.join(home, "OneDrive", "Desktop"),
             os.path.join(home, "Documents"), os.path.join(home, "OneDrive", "Documents"), "C:\\"]
    subs = ["dir3", "Dir3", os.path.join("AI", "dir3"), os.path.join("AI", "Dir3"),
            os.path.join("Projects", "dir3"), os.path.join("Dir3 Antivirus-Firewall", "Dir3")]
    return [os.path.join(b, s) for b in bases for s in subs]


def find(folder=""):
    """(command list, cwd) to run Dir3, or (None, None) when it isn't on this laptop."""
    if folder:
        got = _from_folder(os.path.expandvars(os.path.expanduser(folder)))
        if got:
            return got
    exe = shutil.which("dir3")
    if exe:
        return [exe], None
    for c in candidates():
        got = _from_folder(c)
        if got:
            return got
    return None, None


def _parse(stdout):
    start = stdout.find("[")
    if start < 0:
        raise ValueError("no JSON in Rya's output")
    return json.loads(stdout[start:stdout.rfind("]") + 1])


def scan(path, folder="", timeout=TIMEOUT, runner=subprocess.run):
    """Scan a file or folder. Returns a dict:
       status: malicious | suspicious | clean | partial | not_scanned
       score, files, flagged (list of {path, verdict, score, why}), note (plain words)."""
    path = os.path.abspath(path)
    cmd, cwd = find(folder)
    if not cmd:
        return {"status": "not_scanned", "score": 0, "files": 0, "flagged": [],
                "note": "Rya (Dir3) isn't set up on this laptop, so this wasn't scanned. Set rya_folder in "
                        "Jarvis's settings to the Dir3 folder."}
    try:
        out = runner(cmd + ["scan", "--json", path], cwd=cwd, capture_output=True, text=True,
                     encoding="utf-8", errors="replace", timeout=timeout, creationflags=NO_WINDOW)
        results = _parse(out.stdout or "")
    except subprocess.TimeoutExpired:
        return {"status": "not_scanned", "score": 0, "files": 0, "flagged": [],
                "note": f"Rya didn't finish within {timeout} seconds, so this wasn't fully scanned."}
    except (OSError, ValueError) as exc:
        return {"status": "not_scanned", "score": 0, "files": 0, "flagged": [],
                "note": f"Rya couldn't scan it ({type(exc).__name__}: {str(exc)[:160]})."}
    if not results:
        return {"status": "not_scanned", "score": 0, "files": 0, "flagged": [],
                "note": "Rya found no files to scan there."}
    flagged, gaps, worst, off = [], 0, 0, set()
    for r in results:
        worst = max(worst, int(r.get("score") or 0))
        if r.get("error") or not r.get("complete", True):
            gaps += 1
        for eng, how in (r.get("coverage") or {}).items():
            if how != "full":
                off.add(eng)
        if r.get("verdict") in ("malicious", "suspicious"):
            why = "; ".join(f.get("en", "") for f in r.get("findings", [])
                            if f.get("source") != "coverage" and f.get("en"))[:400]
            item = {"path": r.get("path", ""), "verdict": r["verdict"], "score": int(r.get("score") or 0),
                    "why": why or "no reason given"}
            flagged.append(item)
            with _LOCK:
                FLAGGED[_norm(item["path"])] = item
    status = ("malicious" if any(f["verdict"] == "malicious" for f in flagged) else
              "suspicious" if flagged else "partial" if gaps else "clean")
    return {"status": status, "score": worst, "files": len(results), "flagged": flagged,
            "note": describe(status, flagged, len(results), gaps, sorted(off)), "off": sorted(off)}


def describe(status, flagged, files, gaps, off=()):
    n = f"{files} file{'s' if files != 1 else ''}"
    if status == "malicious" or status == "suspicious":
        lines = [f"- {os.path.basename(f['path'])}: {f['verdict'].upper()} (score {f['score']}): {f['why']}"
                 for f in flagged[:8]]
        head = ("⚠ Rya (Dir3) flagged this download as MALICIOUS. Don't open, extract or run it, and tell Ahmed "
                "plainly. He can quarantine it in Rya." if status == "malicious" else
                "Rya (Dir3) rated part of this download suspicious. Tell Ahmed before opening or running it.")
        return head + f" Scanned {n}.\n" + "\n".join(lines)
    if status == "partial":
        which = f" ({', '.join(off)} didn't run)" if off else ""
        return (f"Rya (Dir3) scanned {n} and found no threats, but couldn't check {gaps} of them with every "
                f"engine{which}. Say it wasn't fully scanned; don't call it safe.")
    return f"Rya (Dir3) scanned {n}: no threats found. (A clean scan is not a guarantee.)"


def flagged_in(command):
    """The flagged files a command mentions (by full path or by file name), or []."""
    low = (command or "").lower()
    with _LOCK:
        items = list(FLAGGED.values())
    return [f for f in items if f["path"] and (f["path"].lower() in low or
                                               os.path.basename(f["path"]).lower() in low)]


def was_flagged(path):
    with _LOCK:
        return _norm(path) in FLAGGED


def explain_with_rya(path, folder="", runner=subprocess.run):
    """Return a local report. Older Dir3 releases default to a remote AI with --rea."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        return {"text": "Choose an existing file.", "preview": "not found"}
    cmd, cwd = find(folder)
    if not cmd:
        return {"text": "Select the Rya installation in Settings.", "preview": "not available"}
    if cmd[0].lower().endswith((".cmd", ".bat")) and re.search(r'[&|<>^%!\r\n"]', path):
        return {"text": "This launcher cannot accept this file name.", "preview": "blocked: launcher"}
    opts = dict(cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                creationflags=NO_WINDOW, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    try:
        help_run = runner(cmd + ["analyze", "--help"], timeout=15, **opts)
        help_text = help_run.stdout or ""
        choices = re.search(r"--agent\s+\{([^}]+)\}", help_text)
        local = help_run.returncode == 0 and choices and "local" in {
            name.strip() for name in choices[1].split(",")}
        flags = ["--rea", "--agent", "local"] if local else ["--no-rea"]
        report = runner(cmd + ["analyze", path] + flags, timeout=300, **opts)
    except subprocess.TimeoutExpired:
        return {"text": "Rya timed out. No explanation is available.", "preview": "failed"}
    except OSError:
        return {"text": "Could not start Rya. Check the selected folder.", "preview": "failed"}
    prefix = "" if local else "The local AI explanation needs a newer Rya. This is the non-AI report.\n"
    if report.returncode or not (report.stdout or "").strip():
        return {"text": prefix + "Rya returned no usable report.", "preview": "failed"}
    return {"text": prefix + report.stdout.strip()[:16000],
            "preview": "Rya local AI" if local else "Rya report without AI"}

# url-check is a separate reputation command. It never visits the URL on behalf of Jarvis.
LINK_SECOND_OPINION = "For a second opinion, ask Claude to check it."
LINK_UNAVAILABLE = "This version of Rya can’t check links yet."
LINK_DISABLED = "Link reputation checks are off. Turn on Check links with Rya in Settings."
LINK_NO_THREAT = "Rya found no known threat for this link"


def valid_link(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 2048
            or re.search(r'[\x00-\x20\x7f<>"\\]|\s', value)):
        return False
    try:
        parsed = urlsplit(value)
        return (parsed.scheme in ("http", "https") and bool(parsed.hostname) and parsed.username is None
                and parsed.port != 0)
    except ValueError:
        return False


def links_in(text):
    links = (m.rstrip(".,!،؟)]}") for m in re.findall(r"https?://[^\s<>\"']+", text or "", re.I))
    return tuple(dict.fromkeys(url for url in links if valid_link(url)))


def link_result(note, preview):
    return {"text": f"{note}\n{LINK_SECOND_OPINION}", "preview": preview}


def _link_report(value):
    """Accept only an explicit verdict or an affirmative reputation result."""
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    if not isinstance(value, dict) or value.get("error") or value.get("complete") is False:
        return link_result("Rya could not complete this link check.", "link check incomplete")
    verdict = str(value.get("verdict") or value.get("status") or "").lower()
    if verdict in ("malicious", "suspicious", "phishing") or value.get("found") is True:
        findings = value.get("findings")
        reasons = [f.get("en") for f in findings if isinstance(f, dict)] if isinstance(findings, list) else []
        reasons += [value.get("reason"), value.get("why")]
        reason = " ".join(" ".join(s.split()) for s in reasons if isinstance(s, str))[:600]
        label = verdict if verdict in ("malicious", "suspicious", "phishing") else "a known threat"
        return link_result(f"Rya flagged this link as {label}." + (f" {reason}" if reason else ""),
                           f"Rya link result: {label}")
    if verdict in ("clean", "no_known_threat", "not_found") or (not verdict and value.get("found") is False):
        return link_result(LINK_NO_THREAT + ".", LINK_NO_THREAT)
    return link_result("Rya returned no usable link verdict.", "link check unavailable")


def check_link(url, folder="", runner=subprocess.run):
    if not valid_link(url):
        return link_result("Give a complete HTTP or HTTPS link without login details.", "invalid link")
    cmd, cwd = find(folder)
    if not cmd:
        return link_result("Rya isn't available on this laptop, so Jarvis can’t check links yet.", "Rya unavailable")
    if cmd[0].lower().endswith((".cmd", ".bat")) and re.search(r"[&|<>^%!()]", url):
        return link_result("This Rya launcher cannot accept this link.", "link refused by launcher")
    opts = dict(cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                creationflags=NO_WINDOW, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    try:
        help_run = runner(cmd + ["url-check", "--help"], timeout=15, **opts)
        if help_run.returncode or "--json" not in (help_run.stdout or ""):
            return link_result(LINK_UNAVAILABLE, "Rya link check unavailable")
        report = runner(cmd + ["url-check", "--json", url], timeout=30, **opts)
        result = _link_report(json.loads(report.stdout))
    except subprocess.TimeoutExpired:
        return link_result("Rya did not finish checking this link.", "link check timed out")
    except (OSError, ValueError, TypeError):
        return link_result("Rya returned no usable link verdict.", "link check unavailable")
    if report.returncode and result["preview"] == LINK_NO_THREAT:
        return link_result("Rya could not complete this link check.", "link check incomplete")
    return result

def file_facts(path, folder="", runner=subprocess.run):
    """Ask the installed Rya scanner for read-only facts on one file."""
    from . import secretscan, security_local

    if not os.path.isfile(path):
        return "Choose one existing file for Rya to identify."
    cmd, cwd = find(folder)
    if not cmd:
        try:
            label = security_local.file_type(path)
        except (ImportError, OSError, RuntimeError, ValueError):
            label = ""
        detail = f" Magika identifies the file type as {label}." if label else ""
        return "Rya is unavailable." + detail
    if cmd[0].lower().endswith((".bat", ".cmd")) and re.search(r'[&|<>^%!()\r\n"]', path):
        return "This Rya launcher cannot accept the file name."
    try:
        result = runner(cmd + ["scan", "--json", path], cwd=cwd, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=40, creationflags=NO_WINDOW,
                        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        records = _parse(result.stdout or "")
        row = next((r for r in records if isinstance(r, dict) and _norm(r.get("path") or ".") == _norm(path)), None)
        if row is None or row.get("error"):
            return "Rya could not complete the file check."
        coverage = row.get("coverage") or {}
        engines = re.compile(r"(?i)^(?:die|detect[ _-]?it[ _-]?easy|lief|yara(?:[-_]?x)?|capa)\b")
        notes = [f"{k}: {v}" for k, v in coverage.items() if engines.search(k)]
        findings = [f"{f.get('source')}: {f.get('en', '')}" for f in row.get("findings", [])
                    if isinstance(f, dict) and engines.search(str(f.get("source", "")))]
        details = "\n".join((notes + findings)[:14]) or "This Rya version returned no details from the requested engines."
        return secretscan.redact(f"Rya’s file result ({row.get('verdict', 'unavailable')})\n{details}"[:2200])[0]
    except subprocess.TimeoutExpired:
        return "Rya did not finish the file check."
    except (OSError, ValueError, AttributeError, TypeError):
        return "Rya is unavailable or returned an unreadable report."
