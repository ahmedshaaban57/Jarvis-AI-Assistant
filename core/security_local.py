"""Descriptions from existing local defensive data and fixed read-only checks."""

import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from . import secretscan


def file_type(path):
    from magika import Magika

    result = Magika().identify_path(Path(path))
    # Current versions expose prediction.output; older versions expose output.
    output = getattr(getattr(result, "prediction", result), "output", None)
    label = getattr(output, "label", "")
    return str(getattr(label, "value", label)).lower()


def attack_technique(path, query):
    unavailable = "Select an existing Enterprise ATT&CK STIX file in Settings."
    if not path:
        return unavailable
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file() or source.stat().st_size > 120 * 1024 * 1024:
            return unavailable
        objects = json.loads(source.read_text(encoding="utf-8-sig"))["objects"]
        wanted = query.strip().casefold()
        for item in objects:
            if item.get("type") != "attack-pattern" or item.get("revoked") or item.get("x_mitre_deprecated"):
                continue
            ref = next((r for r in item.get("external_references", [])
                        if r.get("source_name") == "mitre-attack" and re.fullmatch(
                            r"T\d{4}(?:\.\d{3})?", r.get("external_id", ""))), None)
            if not ref or wanted not in (ref["external_id"].lower(), item["name"].casefold()):
                continue
            tactics = ", ".join(x["phase_name"].replace("-", " ") for x in item.get("kill_chain_phases", []))
            relationships = {r.get("source_ref") for r in objects if r.get("relationship_type") == "mitigates"
                             and r.get("target_ref") == item["id"] and not r.get("revoked")}
            mitigations = [r["name"] for r in objects if r.get("id") in relationships
                           and r.get("type") == "course-of-action" and not r.get("revoked")]
            key = ref["external_id"].replace(".", "/")
            return (f"MITRE ATT&CK {ref['external_id']} — {item['name']}\n"
                    f"Tactics: {tactics or 'not listed'}\n"
                    f"Mitigations: {', '.join(mitigations[:12]) or 'not listed'}\n"
                    f"https://attack.mitre.org/techniques/{key}/")
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return "The local ATT&CK file could not be read."
    return "No exact match in the local ATT&CK data. Check the technique ID or name."


def laptop_check(folder):
    if not folder:
        return "Select the folder that contains Rya’s saved Check summaries."
    root = Path(folder)
    try:
        if not root.is_dir() or root.is_symlink():
            return "The saved Rya Check folder is unavailable."
        files = (p for p in root.iterdir() if p.is_file() and not p.is_symlink()
                 and p.suffix.lower() in {".txt", ".md"}
                 and re.search(r"summary|(?:^|[-_ ])check(?:[-_ ]|$)", p.stem, re.I))
        latest = max(files, key=lambda p: p.stat().st_mtime, default=None)
        if latest is None:
            return "No saved Rya Check summary was found."
        with latest.open(encoding="utf-8", errors="replace") as report:
            text = report.read(12000)
        stamp = dt.datetime.fromtimestamp(latest.stat().st_mtime).isoformat(timespec="minutes")
        return f"Rya Check summary ({stamp})\n{secretscan.redact(text)[0]}"
    except OSError:
        return "The saved Rya Check summary could not be read."


QUESTIONS = {
    "listening_ports": "SELECT address, port, protocol FROM listening_ports ORDER BY port LIMIT 80",
    "startup_items": "SELECT name, type, status FROM startup_items ORDER BY name LIMIT 80",
    "installed_programs": "SELECT name, version, install_date FROM programs ORDER BY install_date DESC LIMIT 40",
    "unsigned_processes": ("SELECT DISTINCT p.name, p.pid FROM processes p JOIN authenticode a ON a.path = p.path "
                           "WHERE a.result = 'missing' LIMIT 60"),
}


# The osquery MSI installs here and does not add itself to PATH.
OSQUERY_DEFAULT = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "osquery" / "osqueryi.exe"


def find_osqueryi():
    exe = shutil.which("osqueryi")
    if exe:
        return exe
    return str(OSQUERY_DEFAULT) if OSQUERY_DEFAULT.is_file() else None


def system_question(name, runner=subprocess.run):
    if name not in QUESTIONS:
        return "Choose a listed read-only system question."
    exe = find_osqueryi()
    if not exe or Path(exe).suffix.lower() not in (".exe", ""):
        return "osqueryi is unavailable. See the official osquery downloads at https://osquery.io/downloads/"
    try:
        out = runner([exe, "--json", QUESTIONS[name]], capture_output=True, text=True, encoding="utf-8",
                     errors="replace", check=True, timeout=12, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if len(out.stdout) > 80_000:
            return "The local osquery result exceeded the display limit."
        rows = json.loads(out.stdout)
        if not isinstance(rows, list):
            return "The local osquery result was unreadable."
        return f"Local osquery result ({name})\n" + secretscan.redact(json.dumps(rows, ensure_ascii=False)[:10000])[0]
    except (OSError, subprocess.SubprocessError, ValueError):
        return "The local osquery check could not be completed."
