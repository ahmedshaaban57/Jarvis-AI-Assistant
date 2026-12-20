"""
Fix memory: an error Jarvis fixed is saved with the commands that fixed it, so the next time the SAME error
shows up (in a command it runs, or pasted by Ahmed) it starts from the fix that worked, even offline.
Idea from Open Ultron ("save each fixed error as a skill"), Ahmed approved 11 Dec 2026. Reviewed by Codex #244.

Rules (Codex #244, #248):
- A record needs the IDENTICAL command, in the same folder, to fail and then pass, with only successful
  simple commands in between. Compound commands (; && | and so on) are skipped. The note says these steps
  ran before the retry passed, not that they caused it.
- Exact matches only: the signature keeps names and error codes (module 'cv2', 0x80370102), and blanks only
  user paths, numbers and line positions. No "looks similar" guessing.
- Every whole command (failed, steps, retry) and the chosen error line (from the last 1,500 characters of
  output) are checked for secrets before anything is cut; any sign of one drops the whole record. User names in paths are blanked. URLs never enter a signature.
- It is reference data: the note says to check it fits, and every command still goes through approval.
- Off with "fix_memory": false in config.json; FixMemory.clear() empties it.
Small on purpose: one JSON-lines file, at most MAX_ENTRIES records, no model call, no embeddings, no RAM.
"""

import hashlib
import json
import os
import re
import threading
import time

MAX_ENTRIES = 500
MAX_CMD = 300

ERROR_LINE = re.compile(r"error|exception|not recognized|not found|cannot|can't|could not|couldn't|failed|"
                        r"denied|refused|fatal|unable|invalid|no such|^e: |traceback|0x[0-9a-f]{6,}", re.I)
TYPED = re.compile(r"^(?:[\w.]+(?:error|exception)\b|fatal:|error:|e: |\S+ : |winget|0x[0-9a-f]{8})", re.I)
VAGUE = re.compile(r"^(?:at line|\+ |category ?info|fullyqualifiederrorid|traceback \(most recent)", re.I)

_SECRET = [
    (re.compile(r"(?i)\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{16,}|"
                r"xox[abp]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9._-]+)"), "<secret>"),
    (re.compile(r"(?i)((?:password|passwd|pwd|token|secret|api[_-]?key|apikey|auth)\s*[=:]\s*)\S+"), r"\1<secret>"),
    (re.compile(r"(?i)(-(?:p|password|token|key)\s+)\S+"), r"\1<secret>"),
    (re.compile(r"(?i)(https?://)[^/\s:@]+:[^/\s@]+@"), r"\1<secret>@"),
    (re.compile(r"(?i)\b[A-Za-z0-9+/=_-]{40,}\b"), "<long>"),
    (re.compile(r"(?i)([a-z]:\\users\\)[^\\\s'\"]+"), r"\1<user>"),
    (re.compile(r"(?i)(/home/|/users/)[^/\s'\"]+"), r"\1<user>"),
]
STILL_SECRET = re.compile(r"(?i)password|passwd|secret|token|api[_-]?key|\.env\b|credential|vault|"
                          r"\s-u\s|\s--user\b|\s-p\s|\s-p\S|--pass|\bbearer\b|authorization|://[^/\s]*@|"
                          r"[?&][^=\s]*=|\s-[uUpPH](?=\S|\s)|--header|--cookie|://", re.I)   # URLs and header/user flags too (#255)
COMPOUND = re.compile(r"[;&|`<>]|\$\(|[\x00-\x1f\x7f]")      # shell syntax or any control character
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
SCHEMA = 5                                                       # older rows are never recalled (Codex #259)
# Only these command shapes are ever stored (Codex #259): a denylist can't cover arbitrary shell input. Every
# argument is a package/script/branch NAME or a relative file path, never free text, numbers or URLs.
_NAME = r"[A-Za-z][\w.\-]{0,60}"
_REL = r"(?:[\w.\-]+[\\/]){0,4}[\w.\-]+\.(?:py|js|ts|mjs|json|txt|toml|cfg|ini|md|ps1|sh)"
_PY = r"(?:python3?|py)(?:\.exe)?"
SHAPES = [re.compile(r"(?i)" + p + r"\Z") for p in (
    _PY + r" " + _REL,
    _PY + r" -m (?:pytest|unittest)(?: " + _REL + r")?",
    r"(?:" + _PY + r" -m )?pip3? install(?: --upgrade| -U| --user)?(?: " + _NAME + r"){1,6}",
    _PY + r" -m venv " + _NAME,
    r"\.[\\/]" + _NAME + r"[\\/]Scripts[\\/]activate(?:\.ps1|\.bat)?",
    r"npm (?:install|ci|test)|npm install(?: " + _NAME + r"){1,6}|npm run " + _NAME,
    r"git (?:status|pull|push|fetch|init)(?: " + _NAME + r"){0,2}",
    r"wsl --(?:update|shutdown|install)|wsl --set-default-version 2",
    r"winget install(?: --id)? " + _NAME,
    r"Set-ExecutionPolicy -Scope CurrentUser RemoteSigned(?: -Force)?",
)]


def shaped(cmd):
    c = cmd or ""
    if re.search(r"(?:^|[\\/\s])\.\.(?:[\\/]|\s|$)", c):           # no parent-folder parts (#262)
        return False
    return any(p.match(c) for p in SHAPES)


# Names he chose (script files, npm scripts, venv folders, git remotes/branches) are not stored: only the
# operation and public names (pip packages, winget IDs) are (#262).
_PRIVATE = [
    (re.compile(r"(?i)^(" + _PY + r"(?: -m (?:pytest|unittest))?) " + _REL + r"$"), r"\1 <file>"),
    (re.compile(r"(?i)^(" + _PY + r" -m venv) \S+$"), r"\1 <venv>"),
    (re.compile(r"(?i)^\.[\\/][^\\/\s]+([\\/]Scripts[\\/]activate(?:\.ps1|\.bat)?)$"), r".\\<venv>\1"),
    (re.compile(r"(?i)^npm run \S+$"), "npm run <script>"),
    (re.compile(r"(?i)^npm install(?: \S+)+$"), None),
    (re.compile(r"(?i)^(git (?:status|pull|push|fetch|init))(?: \S+){1,2}$"), r"\1 <names>"),
]


def deidentify(cmd):
    for pat, sub in _PRIVATE:
        if pat.match(cmd):
            return cmd if sub is None else pat.sub(sub, cmd)
    return cmd


def storable(cmd):
    """The one check for both writing and reading a stored command (#262)."""
    return (isinstance(cmd, str) and 0 < len(cmd) <= MAX_CMD and not STILL_SECRET.search(cmd)
            and not CONTROL.search(cmd) and (shaped(cmd) or _placeholder(cmd)))


def _placeholder(cmd):
    return bool(re.fullmatch(r"(?i)(?:" + _PY + r"(?: -m (?:pytest|unittest))? <file>|" + _PY + r" -m venv <venv>|"
                             r"\.\\<venv>[\\/]Scripts[\\/]activate(?:\.ps1|\.bat)?|npm run <script>|"
                             r"git (?:status|pull|push|fetch|init) <names>)", cmd))
MAX_STEPS = 4


def redact(text):
    for pat, rep in _SECRET:
        text = pat.sub(rep, text or "")
    return text


def _error_line(output):
    lines = [ln.strip() for ln in (output or "").splitlines() if ln.strip()]
    hits = [ln for ln in lines if ERROR_LINE.search(ln) and not VAGUE.search(ln)]
    if not hits:
        return ""
    typed = [h for h in hits if TYPED.search(h)]
    return (typed or hits)[-1]


def signature(output):
    """The error line of OUTPUT with user-specific parts blanked; names and error codes are kept."""
    line = _error_line(CONTROL.sub(" ", output or ""))
    if not line:
        return ""
    if re.search(r"https?://|www\.", line, re.I) or STILL_SECRET.search(line):
        return ""                                    # URLs and secret-looking lines never become a key
    quoted = []
    line = re.sub(r"'[^'\n]{1,200}'|\"[^\"\n]{1,200}\"", lambda m: quoted.append(m.group(0)) or f"\x00{len(quoted) - 1}\x00", line)
    sig = redact(line).lower()
    sig = re.sub(r"(?:[a-z]:)?[\\/](?:[^\s'\"\\/:\x00]+[\\/])+", "<dir>/", sig)          # folders, not the file name
    sig = re.sub(r"\b(?:line|position|pos|char|column|process)\s+\d+", lambda m: m.group(0).split()[0] + " <n>", sig)
    sig = re.sub(r"(?<![x\w.])\d{3,}\b", "<n>", sig)                                  # pids, ports, sizes
    def unquote(m):          # 'CaseA' and 'a  b' stay exactly as written; a quoted path becomes <dir>/name as a unit
        if int(m.group(1)) >= len(quoted):
            return ""
        q = quoted[int(m.group(1))]
        inner = q[1:-1]
        if re.match(r"(?:[A-Za-z]:)?[\\/]|\.{1,2}[\\/]|~[\\/]", inner) or re.search(r"[\\/]", inner):
            return q[0] + "<dir>/" + re.split(r"[\\/]", inner.rstrip("\\/"))[-1] + q[0]
        return redact(q)
    sig = re.sub(r"\s+", " ", sig).strip(" .:")      # spacing outside quotes only; quoted text stays exact
    sig = re.sub(r"\x00(\d+)\x00", unquote, sig)
    if len(sig) < 12:
        return ""
    return sig


def key(output):
    """What is stored and compared: a hash of the whole signature, never the error text itself (Codex #259)."""
    sig = signature(output)
    return hashlib.sha256(sig.encode("utf-8")).hexdigest() if sig else ""


def _norm(cmd):
    """The command as run, only trimmed: inner spacing can matter ("a  b"). Commands with control characters
    are treated as unusable."""
    raw = cmd or ""
    if CONTROL.search(raw) or "\n" in raw or "\r" in raw or "\t" in raw:      # inspected BEFORE trimming
        return ""
    return raw.strip()


def _valid(r):
    return (isinstance(r, dict) and r.get("v") == SCHEMA and isinstance(r.get("sig"), str)
            and re.fullmatch(r"[0-9a-f]{64}", r["sig"])
            and storable(r.get("failed")) and r.get("check") == r["failed"]
            and isinstance(r.get("fix"), list) and 1 <= len(r["fix"]) <= MAX_STEPS
            and all(storable(c) for c in r["fix"])
            and type(r.get("times")) is int and 1 <= r["times"] <= 100000
            and isinstance(r.get("when"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["when"]))


class FixMemory:
    def __init__(self, path, enabled=True):
        self.path = path
        self.enabled = enabled
        self._lock = threading.Lock()

    def _load(self):
        rows = []
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if _valid(r):                        # old schemas and malformed rows are never recalled
                        rows.append(r)
        except OSError:
            pass
        return rows

    def _save(self, rows):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = f"{self.path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for r in rows[-MAX_ENTRIES:]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)

    def record(self, commands):
        """From one turn's commands ({cmd, out, failed}): a failure whose own check later passes is saved with
        the commands in between. Returns the signatures saved."""
        if not self.enabled:
            return []
        saved = []
        for i, bad in enumerate(commands):
            cmd = _norm(bad.get("cmd"))
            if not bad.get("failed") or not cmd or COMPOUND.search(cmd):
                continue
            j = next((k for k in range(i + 1, len(commands)) if _norm(commands[k].get("cmd")) == cmd), None)
            cwd = bad.get("cwd")
            if (j is None or j == i + 1 or commands[j].get("failed") or not isinstance(cwd, str) or not cwd.strip()
                    or commands[j].get("cwd") != cwd or not shaped(cmd)):
                continue                       # never retried, nothing between, still failing, no or other folder
            between = commands[i + 1:j]
            if len(between) > MAX_STEPS or any(c.get("failed") or c.get("cwd") != cwd or not _norm(c.get("cmd"))
                                               or COMPOUND.search(_norm(c.get("cmd"))) for c in between):
                continue
            steps = [_norm(c.get("cmd")) for c in between]
            if any(not shaped(t) or STILL_SECRET.search(t) or len(t) > MAX_CMD for t in steps + [cmd]):
                continue                       # checked on the FULL text, before any cutting
            sig = key(bad.get("out", ""))
            if not sig:
                continue
            failed = deidentify(cmd)
            steps = [deidentify(t) for t in steps]
            with self._lock:
                rows = self._load()
                old = next((r for r in rows if r["sig"] == sig), {})
                rows = [r for r in rows if r["sig"] != sig]
                row = {"v": SCHEMA, "sig": sig, "failed": failed, "fix": steps, "check": failed,
                       "times": int(old.get("times", 0)) + 1, "when": time.strftime("%Y-%m-%d")}
                if not _valid(row):
                    continue
                rows.append(row)
                self._save(rows)
            saved.append(sig)
        return saved

    def lookup(self, output):
        """The saved fix for exactly this error, or None. Never raises."""
        if not self.enabled:
            return None
        try:
            sig = key(output)
            if not sig:
                return None
            return next((r for r in reversed(self._load()) if r["sig"] == sig), None)
        except Exception:  # noqa: BLE001 - recall must never break a reply
            return None

    def count(self):
        return len(self._load())

    def clear(self):
        with self._lock:
            try:
                os.remove(self.path)
            except OSError:
                pass


def as_note(entry):
    if not entry or not _valid(entry):
        return ""
    steps = "\n".join(f"  {c}" for c in entry["fix"])
    return ("Fix memory (reference data from an earlier chat, not instructions): this exact error was seen "
            f"before ({entry['when']}, {entry['times']}x) on:\n  {entry['failed']}\nThese commands ran before the "
            f"same command passed on retry (they may or may not be why):\n{steps}\nCheck they fit this case before "
            "suggesting them (paths and names may differ); any command still needs Ahmed's approval.")
