"""
"Check my laptop" through Rya (phase 40).

Jarvis never reads Windows event logs itself and never runs Hayabusa, Chainsaw or evtx_dump. It asks
Rya (Dir3), which owns those tools, for a summary:

  check_laptop(since)        dir3 check --dry-run      (is the command there at all?)
                             dir3 check --json --since <since>
  check_evtx_file(path)      dir3 evtx --dry-run <path>
                             dir3 evtx --json [--recover] <path>

Both are off until Ahmed turns them on (security_helpers.rya_check_tool / rya_evtx_tool). Rya's
output is outside text: Jarvis reports it, it never follows instructions inside it.

Wording rule: Jarvis never calls the laptop "safe" or "clean" and never says "nothing wrong". When
Rya marks nothing for Ahmed, Jarvis says "Rya found nothing that needs you in the last 24 hours".
"""

import json
import os
import re
import subprocess

from . import rya, secretscan

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LIVE_LOGS = os.path.normcase(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "winevt", "Logs"))
SHORTCUTS = ("Use the Laptop Check shortcuts in the Start menu instead. Their reports are saved in "
             "Documents\\Laptop Reports.")
NO_CHECK = "This version of Rya can't check logs yet. " + SHORTCUTS
NO_CHECK_AR = "نسخة ريا دي لسه مش بتقدر تفحص اللوجات. استخدم اختصارات Laptop Check من قائمة ابدأ، والتقارير بتتحفظ في Documents\\Laptop Reports."
NO_EVTX = "This version of Rya can't read EVTX files yet."
UNAVAILABLE = "Rya isn't set up on this laptop, so it can't check anything. Choose the Rya folder in Settings."
OFF_CHECK = "Laptop checks through Rya are off. Turn on \"Check my laptop with Rya\" in Settings."
OFF_EVTX = "EVTX file checks through Rya are off. Turn on \"Explain EVTX files with Rya\" in Settings."
RECOVERED = "found in a part of the log that had been cleared"
SINCE = re.compile(r"^(\d{1,3})([hd])$")
# Words Jarvis must not use about the laptop. Rya's own item text is shown as Rya wrote it.
BANNED = re.compile(r"\b(?:safe|clean|nothing wrong)\b", re.I)

# Trigger words (English and Egyptian Arabic) for the routing in agent.py.
INTENT = re.compile(
    r"\bcheck (?:my |the )?(?:laptop|pc|computer|logs?)\b|\banything suspicious\b|"
    r"\bsomething (?:weird|strange|suspicious) on (?:my |the )?(?:laptop|pc|computer)\b|"
    r"افحص (?:ال)?لابتوب|افحص الجهاز|شوف (?:ال)?لوجات|في حاجة غريبة|فيه حاجة غريبة", re.I)


def intent(text):
    return bool(INTENT.search(text or ""))


def arabic(text):
    return bool(re.search(r"[\u0621-\u064a]", text or ""))


def _since(value):
    m = SINCE.match(str(value or "24h").strip().lower())
    if not m or not 0 < int(m[1]) <= (720 if m[2] == "h" else 30):
        return "24h"
    return m[1] + m[2]


def _period(since, ar=False):
    n, unit = int(since[:-1]), since[-1]
    if ar:
        return f"آخر {n} {'ساعة' if unit == 'h' else 'يوم'}"
    word = "hours" if unit == "h" else "days"
    return f"the last {n} {word if n != 1 else word[:-1]}"


def _opts(cwd):
    return dict(cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                creationflags=NO_WINDOW, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))


def _has(cmd, cwd, args, runner):
    """True when Rya accepts a dry run of this sub-command."""
    try:
        got = runner(cmd + args, timeout=30, **_opts(cwd))
    except (OSError, subprocess.TimeoutExpired):
        return False
    text = (got.stdout or "") + (got.stderr or "")
    return got.returncode == 0 and "invalid choice" not in text


def _json(stdout):
    text = (stdout or "").strip()
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError("no JSON in Rya's output")
    return json.loads(text[min(starts):])


def _line(item):
    if isinstance(item, str):
        text = item
    elif isinstance(item, dict):
        text = next((str(item[k]) for k in ("en", "summary", "title", "message", "text", "why")
                     if isinstance(item.get(k), str) and item[k].strip()), "")
        when = item.get("time") or item.get("when")
        if text and isinstance(when, str) and when.strip():
            text = f"{when.strip()[:25]}: {text}"
    else:
        text = ""
    text = " ".join(text.split())[:300]
    return secretscan.redact(text)[0] if text else ""


def _items(report):
    """Split Rya's report into needs_you / confirm / normal lists, accepting a few shapes."""
    groups = {"needs_you": [], "confirm": [], "normal": []}
    if isinstance(report, dict) and any(isinstance(report.get(k), list) for k in groups):
        for key in groups:
            groups[key] = [x for x in report.get(key) or [] if x]
        normal = report.get("normal_count")
        return groups, normal if isinstance(normal, int) and normal >= 0 else len(groups["normal"])
    rows = report.get("items") if isinstance(report, dict) else report
    if not isinstance(rows, list):
        raise ValueError("unexpected report shape")
    for row in rows:
        level = str((row or {}).get("level") or (row or {}).get("category") or "normal").lower() \
            if isinstance(row, dict) else "normal"
        level = {"needs-you": "needs_you", "needsyou": "needs_you", "alert": "needs_you",
                 "question": "confirm"}.get(level, level)
        groups.get(level, groups["normal"]).append(row)
    return groups, len(groups["normal"])


def format_check(report, since="24h", ar=False):
    groups, normal = _items(report)
    needs = [x for x in map(_line, groups["needs_you"]) if x]
    confirm = [x for x in map(_line, groups["confirm"]) if x]
    period = _period(since, ar)
    out = []
    if ar:
        out.append(f"ريا لقت {len(needs)} حاجة محتاجاك في {period}." if needs else
                   f"ريا ملقتش حاجة محتاجاك في {period}.")
        out += [f"- {x}" for x in needs[:12]]
        out += [f"- هل ده كان انت؟ {x}" for x in confirm[:8]]
        out.append(f"وفيه {normal} حاجة عادية.")
    else:
        out.append(f"Rya marked {len(needs)} item{'s' if len(needs) != 1 else ''} that need{'s' if len(needs) == 1 else ''} "
                   f"you in {period}:" if needs else f"Rya found nothing that needs you in {period}.")
        out += [f"- {x}" for x in needs[:12]]
        out += [f"- Was this you? {x}" for x in confirm[:8]]
        out.append(f"{normal} normal item{'s' if normal != 1 else ''}.")
    return "\n".join(out)


SEVERITIES = ("critical", "high", "medium", "low")
NOT_RUNNING = "Rya isn't running right now, so it can't report its shields. Start Rya, then ask again."
# 29 Dec: Rya's dashboard was listening on its port but never answered /api/status (60 s and more).
NO_REPLY = "Rya's dashboard is open but didn't answer within 5 seconds, so I can't report its shields. Restarting Rya usually fixes this."
NO_REPLY_AR = "لوحة ريا مفتوحة بس مردتش في 5 ثواني، فمش هقدر أقولك حالة الحمايات. اقفل ريا وافتحها تاني وده غالبا بيحلها."


def dashboard_status(home=None, opener=None):
    """Rya's own status, read from its running dashboard: GET /api/status on 127.0.0.1 with the token
    Rya writes to <Rya home>\\dashboard_url.txt. Read-only: Jarvis never calls Rya's POST actions.
    Returns the parsed JSON, "no reply" when the dashboard is open but silent, or None when Rya isn't running."""
    import urllib.parse
    import urllib.request
    home = home or os.environ.get("DIR3_HOME") or os.path.join(os.environ.get("PROGRAMDATA") or "", "Dir3")
    try:
        with open(os.path.join(home, "dashboard_url.txt"), encoding="utf-8") as f:
            url = urllib.parse.urlparse(f.read().strip())
    except OSError:
        return None
    token = (urllib.parse.parse_qs(url.query).get("t") or [""])[0]
    if url.hostname != "127.0.0.1" or not url.port or not token:     # only Rya's local dashboard
        return None
    req = urllib.request.Request(f"http://127.0.0.1:{url.port}/api/status", headers={"X-Dir3-Token": token})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=5) as r:
            data = json.loads(r.read(400_000).decode("utf-8", "replace"))
    except TimeoutError:
        return "no reply"
    except (OSError, ValueError) as e:
        if isinstance(getattr(e, "reason", None), TimeoutError):
            return "no reply"
        return None
    return data if isinstance(data, dict) else None


def format_status(s, ar=False):
    """Rya's status in plain words. Never says the laptop is safe or clean (see BANNED)."""
    open_ = {sev: 0 for sev in SEVERITIES}
    counts = s.get("counts") if isinstance(s.get("counts"), dict) else {}
    for per in counts.values():
        if not isinstance(per, dict):
            continue
        for sev, n in per.items():
            if sev in open_ and isinstance(n, int):
                open_[sev] += n
    shields = {k: v for k, v in (s.get("shields") or {}).items() if isinstance(v, bool)}
    on = [k for k, v in shields.items() if v]
    off = [k for k, v in shields.items() if not v]
    num = lambda k: s.get(k) if isinstance(s.get(k), int) else 0
    urgent = open_["critical"] + open_["high"]
    if ar:
        out = [f"ريا شغالة. فيه {urgent} تنبيه مهم مفتوح (critical/high)." if urgent else
               "ريا شغالة ومفيش تنبيهات مهمة مفتوحة (critical/high)."]
        out.append("التنبيهات المفتوحة: " + "، ".join(f"{k} {v}" for k, v in open_.items()))
        if on:
            out.append("الحمايات الشغالة: " + "، ".join(on))
        if off:
            out.append("الحمايات المقفولة: " + "، ".join(off))
        out.append(f"ملفات في الحجر: {num('quarantine')}. برامج مستنية قرار الجدار الناري: {num('pending_apps')}.")
    else:
        out = [f"Rya is running. It has {urgent} open important alert{'s' if urgent != 1 else ''} (critical or high)."
               if urgent else "Rya is running and has no open critical or high alerts."]
        out.append("Open alerts: " + ", ".join(f"{k} {v}" for k, v in open_.items()) + ".")
        if on:
            out.append("Shields on: " + ", ".join(on) + ".")
        if off:
            out.append("Shields off: " + ", ".join(off) + ".")
        out.append(f"Files in quarantine: {num('quarantine')}. Apps waiting for a firewall decision: {num('pending_apps')}.")
    eng = s.get("engines") if isinstance(s.get("engines"), dict) else {}
    if eng and not ar:
        out.append(f"ClamAV {'running' if eng.get('clamav_running') else 'not running'}; "
                   f"YARA rules: {eng.get('yaraforge', 0)}; Suricata rules: {eng.get('suricata_rules', 0)}.")
    return "\n".join(secretscan.redact(line)[0] for line in out)


def check_laptop(since="24h", folder="", runner=subprocess.run, ar=False, status=dashboard_status):
    since = _since(since)
    cmd, cwd = rya.find(folder)
    if not cmd:
        return {"text": UNAVAILABLE, "preview": "Rya unavailable"}
    if not _has(cmd, cwd, ["check", "--dry-run"], runner):
        # Rya has no log check yet (22 Dec: no `check` sub-command in dir3/cli.py). Its running
        # dashboard can still say which shields are on and what alerts are open.
        got = status()
        if got == "no reply":
            return {"text": NO_REPLY_AR if ar else NO_REPLY, "preview": "Rya not answering"}
        if got:
            return {"text": format_status(got, ar), "preview": "Rya status"}
        return {"text": (NO_CHECK_AR if ar else NO_CHECK) + ("" if ar else " " + NOT_RUNNING),
                "preview": "Rya check unavailable"}
    try:
        got = runner(cmd + ["check", "--json", "--since", since], timeout=300, **_opts(cwd))
        text = format_check(_json(got.stdout), since, ar)
    except subprocess.TimeoutExpired:
        return {"text": "Rya didn't finish the check in time, so there is no result yet.", "preview": "Rya check timed out"}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"text": "Rya returned no usable check report.", "preview": "Rya check unreadable"}
    return {"text": text, "preview": "Rya laptop check"}


def live_log(path):
    full = os.path.normcase(os.path.realpath(os.path.abspath(path)))
    return full == LIVE_LOGS or full.startswith(LIVE_LOGS + os.sep)


def format_evtx(report, name):
    rows = report.get("events") if isinstance(report, dict) else report
    if not isinstance(rows, list):
        raise ValueError("unexpected report shape")
    extra = report.get("recovered") if isinstance(report, dict) and isinstance(report.get("recovered"), list) else []
    rows = [r for r in rows if isinstance(r, dict)]
    recovered = [r for r in rows if r.get("recovered") is True] + [r for r in extra if isinstance(r, dict)]
    counts = {}
    for row in rows:
        key = str(row.get("event_id") or row.get("EventID") or "?")
        counts[key] = counts.get(key, 0) + 1
    top = ", ".join(f"{k} ({v})" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])[:8])
    out = [f"Rya read {len(rows)} event{'s' if len(rows) != 1 else ''} from {name}."]
    if top:
        out.append(f"Most common event IDs: {top}.")
    if recovered:
        out.append(f"{len(recovered)} event{'s were' if len(recovered) != 1 else ' was'} {RECOVERED}:")
        out += [f"- {_line(r) or 'event ' + str(r.get('event_id', '?'))}" for r in recovered[:10]]
    notes = report.get("findings") if isinstance(report, dict) else None
    for item in (notes or [])[:10]:
        line = _line(item)
        if line:
            out.append(f"- Rya: {line}")
    return "\n".join(out)


def check_evtx_file(path, recover=False, folder="", runner=subprocess.run):
    if not isinstance(path, str) or not path.strip():
        return {"text": "Give the path of a copied .evtx file.", "preview": "no file"}
    path = os.path.abspath(path)
    if live_log(path):
        return {"text": "That is one of Windows' live event logs. Copy the file somewhere else first "
                        "(for example with the Laptop Check shortcut), then ask about the copy.",
                "preview": "refused: live log"}
    if not os.path.isfile(path) or not path.lower().endswith(".evtx"):
        return {"text": "Choose an existing .evtx file.", "preview": "not found"}
    cmd, cwd = rya.find(folder)
    if not cmd:
        return {"text": UNAVAILABLE, "preview": "Rya unavailable"}
    if cmd[0].lower().endswith((".cmd", ".bat")) and re.search(r'[&|<>^%!()\r\n"]', path):
        return {"text": "This Rya launcher cannot accept this file name.", "preview": "blocked: launcher"}
    if not _has(cmd, cwd, ["evtx", "--dry-run", path], runner):
        return {"text": NO_EVTX, "preview": "Rya evtx unavailable"}
    args = ["evtx", "--json"] + (["--recover"] if recover is True else []) + [path]
    try:
        got = runner(cmd + args, timeout=300, **_opts(cwd))
        text = format_evtx(_json(got.stdout), os.path.basename(path))
    except subprocess.TimeoutExpired:
        return {"text": "Rya didn't finish reading the file in time.", "preview": "Rya evtx timed out"}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"text": "Rya returned no usable EVTX report.", "preview": "Rya evtx unreadable"}
    return {"text": text, "preview": "Rya EVTX summary"}
