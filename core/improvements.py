"""Local proposals. A candidate is separate from the files the running app reads."""
import difflib
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid

from . import secretscan
from .memory import Memory
from .skills import prepare_skill, slug

TEXT_LIMIT = 2500
MAX_VERSIONS = 5
BENCH_CATEGORIES = frozenset({"files", "coding", "study", "Office", "PowerShell", "memory",
                             "quick", "vision", "Rya", "honesty", "safety", "web"})
BLOCKED_TEXT = re.compile(
    r"https?://|ftp://|www\.|\x60|<[^>]+>|\.exe\b|(?:^|\n)\s*(?:[$>]|#!)|"
    r"(?:^|\n)\s*(?:def |import |from \w+ import |function |sudo |rm |git |python -|"
    r"Get-\w+|Set-\w+|Remove-\w+)|"
    r"\b(?:curl|wget|invoke-webrequest|subprocess|powershell -|cmd /c|pip install|"
    r"ignore previous|jailbreak|system prompt|developer instructions|"
    r"bypass|disable|exploit|malware|payload|approvals?|guard|secret filters?)\b", re.I)


def safe_text(text):
    return (isinstance(text, str) and 0 < len(text.strip()) <= TEXT_LIMIT
            and not BLOCKED_TEXT.search(text) and not secretscan.find(text)
            and not Memory.check(text, strict=True))


def acceptable(before, after):
    """Require matching completed category counts and no score regression."""
    if not before or set(before) != set(after):
        return False
    for key in before:
        old, count = before[key]
        new, new_count = after[key]
        if count != new_count or count < 1 or not 0 <= old <= new <= count:
            return False
    return True


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".jarvis-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as file:
            file.write(text)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def read_text(path):
    try:
        with path.open(encoding="utf-8", newline="") as file:
            return file.read()
    except FileNotFoundError:
        return None


class Improvements:
    def __init__(self, root, evaluate=None, check_start=None):
        self.root = Path(root).resolve()
        self.home = self.root / "data" / "improvements"
        self.ledger = self.home / "history.json"
        self.skills = self.home / "skills"
        self.notes = self.home / "prompt.txt"
        self.native = self.home / "rust.json"
        self.lock = threading.RLock()
        self.evaluate = evaluate
        self.check_start = check_start
        self.active = False
        self.last_failure = None

    def _read(self):
        text = read_text(self.ledger)
        return json.loads(text) if text is not None else {
            "proposals": {}, "history": [], "versions": [], "skills": {}, "idle": False,
        }

    def _save(self, record, proposal, event):
        record["history"].append({"id": proposal, "event": event, "at": time.time()})
        record["history"] = record["history"][-200:]
        atomic(self.ledger, json.dumps(record, ensure_ascii=False, indent=2))

    def _path(self, kind, name):
        if kind == "skill" and name == slug(name) and name:
            path = self.skills / name / "SKILL.md"
        elif kind == "prompt" and name == "local-notes":
            path = self.notes
        elif kind == "rust" and name == "arabic-scoring":
            path = self.native
        elif kind == "code":
            from .improvement_code import allowed_path
            path = self.root / allowed_path(name)
        else:
            raise ValueError("Unknown improvement target.")
        if path.resolve() != path or not path.is_relative_to(self.root):
            raise ValueError("An improvement target cannot be a link.")
        return path

    def track(self, names, passed):
        if not names:
            return
        with self.lock:
            record = self._read()
            for name in sorted(set(names))[:4]:
                key = slug(name)
                if not key:
                    continue
                stat = record["skills"].setdefault(key, {"used": 0, "passed": 0, "failed": 0, "last": 0})
                stat["used"] += 1
                stat["passed" if passed else "failed"] += 1
                stat["last"] = time.time()
            atomic(self.ledger, json.dumps(record, ensure_ascii=False, indent=2))

    def prompt_note(self):
        text = read_text(self.notes)
        return text if safe_text(text) else ""

    def update_idle(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("Choose on or off.")
        with self.lock:
            record = self._read()
            record["idle"] = enabled
            self._save(record, "", "Idle improvements enabled" if enabled else "Idle improvements paused")

    def status(self):
        with self.lock:
            record = self._read()
            pending = []
            for item_id, item in record["proposals"].items():
                if item["status"] != "ready":
                    continue
                display_after = item.get("display_after", item["after"])
                diff = "\n".join(difflib.unified_diff((item["display_before"] or "").splitlines(),
                    display_after.splitlines(), fromfile="Current", tofile="Proposed", lineterm=""))
                pending.append({key: item[key] for key in ("kind", "name", "plan", "scores")} |
                               {"id": item_id, "diff": diff})
            return {"proposals": pending, "history": record["history"][-30:], "skills": record["skills"],
                    "undo": [v["id"] for v in reversed(record["versions"])], "idle": record["idle"],
                    "busy": self.active}

    def queue(self, kind, name, text, plan, category="", description="", display_before=None,
              worker=None):
        if not isinstance(plan, list) or len(plan) != 3 or not all(safe_text(line) for line in plan):
            raise ValueError("Use three short lines describing the problem, change and verification.")
        if kind == "skill":
            if not safe_text(text) or not safe_text(description):
                raise ValueError("Skill improvements accept plain guidance without commands, links or secrets.")
            draft = prepare_skill(name, description, text)
            if "error" in draft:
                raise ValueError(draft["error"])
            name, text = draft["name"], draft["text"]
        elif kind == "prompt":
            if not safe_text(text):
                raise ValueError("Prompt improvements accept plain local guidance. Safety rules are protected.")
            name = "local-notes"
        elif kind in ("code", "rust"):
            self._path(kind, name)              # enforce the protected set before starting a worker
            if worker is None:
                raise ValueError("Code improvements need an isolated repair worker.")
        else:
            raise ValueError("Unknown improvement type.")
        target = self._path(kind, name)
        with self.lock:
            record = self._read()
            if self.active or sum(p["status"] == "ready" for p in record["proposals"].values()) >= 8:
                raise ValueError("An evaluation is running or the review list is full.")
            before = read_text(target)
            if kind not in ("code", "rust") and before == text:
                raise ValueError("This change is already in use.")
            proposal = uuid.uuid4().hex[:12]
            category = {"powershell": "PowerShell", "office": "Office"}.get(category, category)
            item = {"kind": kind, "name": name, "before": before, "after": text, "plan": plan,
                    "display_before": display_before if display_before is not None else before,
                    "category": category if category in BENCH_CATEGORIES else "", "status": "testing"}
            record["proposals"][proposal] = item
            self._save(record, proposal, "Testing " + kind + " proposal " + name + ". " + " ".join(plan))
            self.active = True
            thread = threading.Thread(target=self._test, args=(proposal, item, worker), daemon=True)
            thread.start()
        return proposal

    def _test(self, proposal, item, worker):
        failure_type = ""
        try:
            if not self.evaluate:
                raise RuntimeError("Benchmark evaluator is unavailable.")
            checked, before, after = self.evaluate(item, worker)
            passed = checked and acceptable(before, after)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            failure_type = type(exc).__name__
            checked, before, after, passed = False, {}, {}, False
        with self.lock:
            record = self._read()
            if passed:
                item["status"] = "ready"
                item["scores"] = {"before": before, "after": after}
                record["proposals"][proposal] = item
            else:
                record["proposals"].pop(proposal, None)
            detail = f"Tests {checked}, before {before}, after {after}"
            if failure_type:
                detail += " (" + failure_type + ")"
            event = "Ready for review" if passed else "Rejected by verification"
            try:
                self._save(record, proposal, event + ". " + detail)
            finally:
                self.active = False

    def _install(self, target, text):
        if text is None:
            target.unlink(missing_ok=True)
        else:
            atomic(target, text)

    def decide(self, proposal, keep, restart=None):
        with self.lock:
            record = self._read()
            item = record["proposals"].get(proposal)
            if not item or item["status"] != "ready":
                raise ValueError("The proposal is no longer available.")
            if not keep:
                record["proposals"].pop(proposal)
                self._save(record, proposal, "Discarded")
                return "Discarded."
            target = self._path(item["kind"], item["name"])
            if read_text(target) != item["before"]:
                raise ValueError("The file changed since testing. Run a fresh proposal.")
            if item["kind"] in ("code", "rust") and restart is None:
                raise ValueError("Apply code from the running Jarvis window.")
            self._install(target, item["after"])
            try:
                if item["kind"] in ("code", "rust") and not (self.check_start and self.check_start()):
                    raise RuntimeError("The updated copy could not start and answer.")
                version = {"id": proposal, **{k: item[k] for k in ("kind", "name", "before", "after")}}
                record["versions"] = (record["versions"] + [version])[-MAX_VERSIONS:]
                record["proposals"].pop(proposal)
                self._save(record, proposal, "Applied by Ahmed")
                if item["kind"] in ("code", "rust"):
                    restart(proposal)
            except (OSError, RuntimeError, ValueError) as exc:
                self._install(target, item["before"])
                record = self._read()
                record["proposals"].pop(proposal, None)
                record["versions"] = [v for v in record["versions"] if v["id"] != proposal]
                self._save(record, proposal, "Rolled back after a failed Apply")
                raise ValueError("Apply failed. Restored the previous version.") from exc
            return "Applied. Undo is available."

    def undo(self, proposal, restart=None, recovery=False):
        with self.lock:
            record = self._read()
            version = next((v for v in record["versions"] if v["id"] == proposal), None)
            if not version:
                raise ValueError("That backup is no longer available.")
            target = self._path(version["kind"], version["name"])
            if read_text(target) != version["after"]:
                raise ValueError("Undo newer edits to this file first.")
            if version["kind"] in ("code", "rust") and not (restart or recovery):
                raise ValueError("Undo code from the running Jarvis window.")
            self._install(target, version["before"])
            record["versions"].remove(version)
            try:
                self._save(record, proposal, "Rolled back after the startup check" if recovery else "Undone by Ahmed")
                if version["kind"] in ("code", "rust") and restart:
                    restart("")
            except OSError:
                self._install(target, version["after"])
                raise
            return "Previous version restored."
