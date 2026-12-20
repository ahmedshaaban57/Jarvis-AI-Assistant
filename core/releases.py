"""Local release facts. Only the chat delivery path acknowledges a release."""
import json
import os
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "CHANGELOG.md"
LOCK = threading.Lock()


def releases():
    rows = {}
    version = None
    for line in LOG.read_text(encoding="utf-8").splitlines():
        if re.fullmatch(r"## \d+\.\d+\.\d+", line):
            version = line[3:]
            rows[version] = []
        elif version and line.startswith("- "):
            rows[version].append(line[2:])
    return rows


VERSION = next(iter(releases()))


def last(data):
    try:
        return (Path(data) / "last_release.txt").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def acknowledge(data):
    with LOCK:
        p = Path(data) / "last_release.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(VERSION, encoding="utf-8")
        os.replace(tmp, p)


def changes(since=""):
    rows = releases()
    key = str(since or "").strip().lstrip("vV")
    if not key:
        return rows[VERSION]
    if re.fullmatch(r"\d+\.\d+", key):
        key += ".0"
    if key not in rows:
        return None
    return [item for v in list(rows)[:list(rows).index(key)] for item in rows[v]]


def note(data):
    seen = last(data)
    if seen == VERSION:
        return ""
    items = changes(seen) or changes()
    return "\n".join([f"Since we last spoke (Jarvis {VERSION}, mention only if asked):"]
                     + ["- " + item for item in items[:4]])


def whats_new(since=""):
    items = changes(since)
    if items is None:
        return "I don't recognize that version. Available versions are " + ", ".join(releases()) + "."
    if not items:
        return f"No newer documented changes since Jarvis {VERSION}."
    return f"Jarvis {VERSION}\n" + "\n".join("- " + item for item in items)


def score(root=ROOT):
    reports = []
    for name in ("selftest-report.json", "benchmark-report.json"):
        try:
            p = Path(root) / name
            rows = json.loads(p.read_text(encoding="utf-8"))["results"]
            states = [r["status"] for r in rows]
            passed, failed = states.count("PASS"), states.count("FAIL")
            if passed + failed:
                reports.append((p.stat().st_mtime, f"{name.split('-')[0]}: {passed}/{passed + failed} passed, "
                                f"{states.count('SKIP')} skipped"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return max(reports)[1] if reports else "No local test score available."


def about_me(state, engine, rya):
    models = ", ".join(str(x or "unset") for x in (engine.MODEL, engine.FAST_MODEL, engine.VISION_MODEL))
    return (f"Jarvis {VERSION}\nConfigured models (main, fast, vision): {models}\n"
            f"{len(state.skills.all())} skills, {len(state.plugins)} plugins, "
            f"{len(state.mcp.status())} MCP servers, {len(state.knowledge.folders())} knowledge folders.\n"
            f"Rya {'found' if rya['rya_found'] else 'not found'}, download scans "
            f"{'enabled' if rya['rya_scan'] else 'disabled'}.\n{score()}")


def intent(question):
    q = question.casefold().strip(" ?!.\n؟")
    if len(q) > 210 or "\n" in q:
        return ""
    if re.fullmatch(r"(?:jarvis[, ]+)?(?:about_me(?:\(\))?|about jarvis|tell me about yourself|"
                    r"what (?:version|models) (?:are you|do you use)|what is your version|your setup)", q):
        return "about_me"
    if re.fullmatch(r"(?:jarvis[, ]+)?(?:what(?:'s| is| has)? (?:new|changed|improved)|do you feel (?:any )?changes|"
                    r"have you changed|are you better|how (?:are you|have you gotten) better|whats_new|ايه الجديد|إيه الجديد|اتغيرت)"
                    r"(?: (?:in (?:you|jarvis)|with you|about you|recently|now|lately|than before|in yourself))?"
                    r"(?: (?:from|since) (?:the )?(?:last time(?: we spoke)?|we last spoke|our last chat|v?\d+\.\d+(?:\.\d+)?))?", q):
        return "whats_new"
    return ""


def answer(question, data, about):
    name = intent(question)
    if name == "about_me":
        return about(), False
    if not name:
        return "", False
    version = re.search(r"\d+\.\d+(?:\.\d+)?", question)
    since = version[0] if version else last(data)
    if not version and changes(since) is None:
        since = ""
    text = whats_new(since)
    if re.search("better|improved", question, re.I):
        text += "\nLatest measured result: " + score() + " A single score cannot establish improvement."
    return text, not version and since != VERSION
