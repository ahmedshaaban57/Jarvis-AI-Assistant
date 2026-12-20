"""Optional external policy hook for skill imports (REA audit F1, modelled on OpenClaw's install policy).

Off by default. The built-in scan (core/skillcheck.py) always runs first; this adds a second opinion from a
program Ahmed chooses, for example a company scanner. Turn it on in config.json:

    "skill_policy": {
        "command": ["C:\\\\Tools\\\\scanner\\\\policy.exe", "--json"],
        "trustedDirs": ["C:\\\\Tools\\\\scanner"],     # optional: the program must live in one of these
        "passEnv": ["SCANNER_LICENSE"],                # optional: the only variables it gets beyond the basics
        "timeout": 10
    }

Protocol: the program gets one JSON object on stdin,
    {"protocolVersion": 1, "targetType": "skill", "sourcePath": "<folder with SKILL.md>"}
and prints one JSON object:
    {"decision": "allow" | "warn" | "block", "reason": "...",
     "findings": [{"ruleId": "...", "severity": "...", "message": "...", "file": "...", "line": 1}]}

Fail-closed: a missing program, a link or group/world-writable path, a program outside trustedDirs, a crash,
a timeout (the whole process tree is killed), output over 1 MB, or anything but that JSON means "block".
"warn" findings are fingerprinted, so Ahmed approves each one once (approvals are kept in a JSON file).
"""
import hashlib
import json
import os
import re
import signal
import stat
import subprocess
import sys
import threading
import time

PROTOCOL_VERSION = 1
TIMEOUT = 10
MAX_OUTPUT = 1024 * 1024
MAX_REQUEST = 256 * 1024
MAX_FINDINGS = 100
DECISIONS = ("allow", "warn", "block")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _block(reason, findings=()):
    return {"decision": "block", "reason": reason, "findings": list(findings)}


def _unsafe_path(path):
    """Why this program path can't be trusted, or ""."""
    try:
        if os.path.islink(path):
            return "it is a link"
        st = os.stat(path)
    except OSError as exc:
        return f"it can't be read ({exc.__class__.__name__})"
    if os.name != "nt" and st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        # POSIX permission bits; on Windows, ACLs decide, so trustedDirs is the check that counts there
        return "other users can change it"
    return ""


def _inside(path, folder):
    path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _kill_tree(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=NO_WINDOW, timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def _clean(value, limit):
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(value if value is not None else ""))[:limit]


def parse_output(raw):
    """The program's answer, normalised; anything unexpected becomes a block."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return _block("the policy program didn't answer with JSON")
    if not isinstance(data, dict) or data.get("decision") not in DECISIONS:
        return _block("the policy program gave no valid decision")
    raw_findings = data.get("findings")
    if raw_findings is None:
        raw_findings = []
    if not isinstance(raw_findings, list):            # Codex phase 18: a string or number here is malformed
        return _block("the policy program's findings are not a list")
    findings = []
    for f in raw_findings[:MAX_FINDINGS]:
        if not isinstance(f, dict) or not all(isinstance(f.get(k), str) for k in ("ruleId", "severity", "message")):
            return _block("the policy program gave a malformed finding")
        line = f.get("line")
        findings.append({"ruleId": _clean(f.get("ruleId"), 80), "severity": _clean(f.get("severity"), 20),
                         "message": _clean(f.get("message"), 300), "file": _clean(f.get("file"), 200),
                         "line": line if isinstance(line, int) and not isinstance(line, bool) else None})
    return {"decision": data["decision"], "reason": _clean(data.get("reason"), 300), "findings": findings}


def run(cfg, target_type, source_path, environ=None):
    """Ask the policy program about one import. Always returns {decision, reason, findings}."""
    from core.mcp import server_env           # the same minimal environment MCP servers get
    command = cfg.get("command")
    if isinstance(command, str):
        command = [command]
    if not command or not all(isinstance(c, str) and c for c in command):
        return _block("skill_policy.command is missing")
    exe = command[0]
    if not os.path.isabs(exe):
        return _block("skill_policy.command must start with the program's full path")
    problem = _unsafe_path(exe)
    if problem:
        return _block(f"the policy program can't be trusted: {problem}")
    trusted = cfg.get("trustedDirs") or []
    if trusted and not any(_inside(exe, d) for d in trusted):
        return _block("the policy program is outside skill_policy.trustedDirs")
    request = json.dumps({"protocolVersion": PROTOCOL_VERSION, "targetType": str(target_type),
                          "sourcePath": os.path.abspath(source_path)})
    if len(request.encode("utf-8")) > MAX_REQUEST:
        return _block("the request is too big")
    timeout = min(float(cfg.get("timeout") or TIMEOUT), 60.0)
    try:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env=server_env({"passEnv": cfg.get("passEnv") or []}, environ),
                                creationflags=NO_WINDOW | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                                start_new_session=os.name != "nt")
    except OSError as exc:
        return _block(f"the policy program didn't start ({exc.__class__.__name__})")
    out, too_big = bytearray(), [False]

    def reader():
        while True:
            chunk = proc.stdout.read(65536)
            if not chunk:
                return
            if len(out) + len(chunk) > MAX_OUTPUT:
                too_big[0] = True
                _kill_tree(proc)
                return
            out.extend(chunk)

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    try:
        return _finish(proc, t, out, too_big, request, timeout)
    finally:
        try:
            proc.stdout.close()
        except OSError:
            pass


def _finish(proc, t, out, too_big, request, timeout):
    deadline = time.monotonic() + timeout          # one deadline for writing, waiting and reading (phase 18)

    def writer():
        try:
            proc.stdin.write(request.encode("utf-8"))
            proc.stdin.close()
        except (OSError, ValueError):
            pass
    w = threading.Thread(target=writer, daemon=True)
    w.start()
    try:
        proc.wait(max(0.0, deadline - time.monotonic()))
        w.join(max(0.0, deadline - time.monotonic()))
        t.join(max(0.0, deadline - time.monotonic()))
        if w.is_alive() or t.is_alive():
            raise subprocess.TimeoutExpired(proc.args, timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            pass
        t.join(2)
        return _block(f"the policy program took longer than {timeout:.0f} s")
    if too_big[0]:
        return _block("the policy program's answer was over 1 MB")
    if proc.returncode != 0:
        return _block(f"the policy program failed (exit code {proc.returncode})")
    return parse_output(out.decode("utf-8", "replace"))


def fingerprint(finding):
    key = "\0".join(str(finding.get(k) or "") for k in ("ruleId", "file", "line", "message"))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


class Approvals:
    """Fingerprints of warn findings Ahmed already accepted."""
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return {str(x) for x in data} if isinstance(data, list) else set()
        except (OSError, ValueError):
            return set()

    def add(self, fingerprints):
        merged = sorted(self.load() | set(fingerprints))
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merged, f)
        os.replace(tmp, self.path)


class Policy:
    """check(folder, approve) -> None when the import may go ahead, else raises ValueError with the reason.
    approve(list of findings) -> bool asks Ahmed about warn findings he hasn't accepted before."""
    def __init__(self, cfg, approvals_path):
        self.cfg, self.approvals = dict(cfg), Approvals(approvals_path)

    def check(self, folder, approve=None, target_type="skill"):
        verdict = run(self.cfg, target_type, folder)
        if verdict["decision"] == "block":
            raise ValueError("The skill policy blocked this import: " + (verdict["reason"] or "no reason given")
                             + "".join(f"; {f['message']}" for f in verdict["findings"][:3]))
        if verdict["decision"] == "warn":
            seen = self.approvals.load()
            new = [f for f in verdict["findings"] if fingerprint(f) not in seen]
            if new or not verdict["findings"]:
                if not approve or not approve(new or [{"message": verdict["reason"] or "warning"}]):
                    raise ValueError("The skill policy warned about this import and it wasn't approved: "
                                     + ("; ".join(f["message"] for f in new[:3]) if new else verdict["reason"]))
                self.approvals.add(fingerprint(f) for f in new)
        return verdict


def from_config(cfg, data_dir):
    """A Policy when config.json has skill_policy with a command; None (off) otherwise."""
    if not isinstance(cfg, dict) or not cfg.get("command") or cfg.get("enabled") is False:
        return None
    return Policy(cfg, os.path.join(data_dir, "skill_policy_approvals.json"))


if __name__ == "__main__" and len(sys.argv) > 2:      # python -m core.skillpolicy <config.json> <folder>
    with open(sys.argv[1], encoding="utf-8") as f:
        print(json.dumps(run(json.load(f).get("skill_policy") or {}, "skill", sys.argv[2]), indent=1))
