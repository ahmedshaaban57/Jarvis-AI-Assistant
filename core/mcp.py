"""
MCP client: plug in any Model Context Protocol server and its tools become Jarvis tools.

MCP is the open standard used by Claude, Goose, Hermes Agent, isair/jarvis and thousands of
ready-made servers (files, GitHub, browsers, databases, security tools...). Add one to mcp.json:

    {"servers": {
        "fetch": {"command": "uvx", "args": ["mcp-server-fetch"], "enabled": true}
    }}

Tools from MCP servers always ask for your approval before running, unless you set
"trusted": true for that server. This client speaks the stdio transport (one JSON message per line).

Pick the tools a server may offer (same keys as Hermes Agent's mcp_servers config):

    "tools": {"include": ["binary_session", "open_binary"]}     # only these
    "tools": {"exclude": ["delete_everything"]}                  # all but these
    "tools": {"include": ["read_*"]}                             # * and ? wildcards work in both

An include name the server doesn't offer is reported in the sidebar status ("warnings").

Environment (REA audit F2, as OpenClaw does it): a server starts with a minimal environment (PATH, the
Windows system and profile folders, temp, locale), NOT Jarvis's whole environment, so API keys and tokens
set for Jarvis never reach a third-party server. Give a server more only by name:

    "passEnv": ["GITHUB_TOKEN"]          # copied from Jarvis's environment if set
    "env": {"MODE": "read-only"}         # fixed values

Tool names for the model are mcp__<server, max 30 chars>__<tool>, at most 64 characters; a name that
had to be shortened, or that would collide with another, gets a short hash so every tool stays reachable.

Every tool schema costs prompt space on an 8 GB model, so a server offering more than MAX_TOOLS tools
with no include list is not connected until you pick them (REA alone offers 285, about 97k tokens).
A tool whose description tries to steer the assistant (skillcheck: "dangerous") is never offered.
"""

import fnmatch
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import threading

from core import skillcheck

PROTOCOL = "2025-06-18"
MAX_TOOLS = 24
MAX_NAME, MAX_SERVER_PART = 64, 30
# What a program needs to start on Windows (and Linux, for the tests); nothing secret.
BASE_ENV = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
            "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH", "USERNAME", "USER", "APPDATA", "LOCALAPPDATA",
            "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES",
            "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "LANG", "LC_ALL", "LC_CTYPE",
            "PYTHONIOENCODING", "PYTHONUTF8")
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_()]*$")
_UNSAFE_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")


def server_env(cfg, environ=None):
    """The environment one MCP server starts with: BASE_ENV, plus passEnv names, plus fixed env values.
    Names compare case-insensitively (Windows)."""
    environ = os.environ if environ is None else environ
    upper = {k.upper(): k for k in environ}
    wanted = list(BASE_ENV) + [str(n) for n in (cfg.get("passEnv") or []) if _ENV_NAME.match(str(n))]
    env = {}
    for name in wanted:
        real = upper.get(name.upper())
        if real is not None:
            env[real] = environ[real]
    for k, v in (cfg.get("env") or {}).items():
        if _ENV_NAME.match(str(k)):
            env[str(k)] = str(v)
    return env


KNOWN_KEYS = {"command": str, "args": list, "env": dict, "passEnv": list, "cwd": str, "tools": (dict, list),
              "enabled": bool, "trusted": bool}


def check_config(cfg):
    """(problems that stop the server, warnings) for one mcp.json server entry. Keys starting with _ are notes."""
    problems, warnings = [], []
    if not isinstance(cfg, dict):
        return ["the entry is not an object"], []
    for key, value in cfg.items():
        if key.startswith("_"):
            continue
        want = KNOWN_KEYS.get(key)
        if want is None:
            warnings.append(f"unknown key '{key}' is ignored")
        elif not isinstance(value, want):
            problems.append(f"'{key}' has the wrong type")
    if not isinstance(cfg.get("command"), str) or not cfg.get("command", "").strip():
        problems.append("'command' is missing")
    if any(not isinstance(a, (str, int, float)) for a in cfg.get("args") or [] if isinstance(cfg.get("args"), list)):
        problems.append("every entry in 'args' must be text")
    for name in cfg.get("passEnv") or [] if isinstance(cfg.get("passEnv"), list) else []:
        if not _ENV_NAME.match(str(name)):
            warnings.append(f"passEnv name '{name}' is not a variable name and is ignored")
    tools = cfg.get("tools")
    if isinstance(tools, dict):
        for k in tools:
            if k not in ("include", "exclude"):
                warnings.append(f"tools key '{k}' is ignored (use include or exclude)")
    lists = [("tools", tools)] if isinstance(tools, list) else \
        [(f"tools.{k}", tools.get(k)) for k in ("include", "exclude") if k in tools] if isinstance(tools, dict) else []
    for label, pats in lists:          # a string here would be read letter by letter as patterns (Codex phase 18)
        if not isinstance(pats, list) or any(not isinstance(x, str) or not x.strip() for x in pats):
            problems.append(f"'{label}' must be a list of tool names or patterns")
    if cfg.get("trusted") is True and not (isinstance(tools, list) or (isinstance(tools, dict) and tools.get("include"))):
        warnings.append("trusted without an include list: every tool it offers runs without asking")
    return problems, warnings


def clean_text(text, limit=600):
    """Tool metadata from a server, safe to show the model: no control or invisible characters."""
    return _UNSAFE_TEXT.sub("", str(text or ""))[:limit]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class MCPError(Exception):
    pass


class Server:
    def __init__(self, name, cfg):
        self.name, self.cfg = name, cfg
        self.proc, self.tools, self.error = None, [], None
        self.pending, self.ids, self.lock = {}, itertools.count(1), threading.Lock()
        self.trusted = bool(cfg.get("trusted"))
        self.offered = 0             # tools the server listed, before the filter
        self.blocked = []            # tools refused because their description is a prompt injection
        self.warnings = []           # e.g. an include name the server doesn't offer

    def start(self, timeout=60):
        cmd = self.cfg.get("command")
        exe = shutil.which(cmd) or cmd
        env = server_env(self.cfg)              # never Jarvis's whole environment (REA audit F2)
        try:
            self.proc = subprocess.Popen([exe] + list(self.cfg.get("args") or []), stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                                         cwd=self.cfg.get("cwd") or None, text=True, encoding="utf-8",
                                         errors="replace", bufsize=1, creationflags=NO_WINDOW)
        except OSError as exc:
            raise MCPError(f"couldn't start '{cmd}': {exc}") from exc
        threading.Thread(target=self._reader, daemon=True).start()
        self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                    "clientInfo": {"name": "jarvis-studio", "version": "3.0"}}, timeout)
        self.notify("notifications/initialized")
        tools, cursor = [], None
        while True:
            res = self.request("tools/list", {"cursor": cursor} if cursor else {}, timeout)
            tools += res.get("tools", [])
            cursor = res.get("nextCursor")
            if not cursor:
                break
        self.offered = len(tools)
        self.tools = self._pick(tools)

    def _pick(self, tools):
        """Apply tools.include / tools.exclude, refuse injected descriptions, cap the count."""
        f = self.cfg.get("tools") or {}
        if isinstance(f, list):
            f = {"include": f}
        inc, exc = f.get("include") or [], f.get("exclude") or []
        if not isinstance(inc, list) or not isinstance(exc, list):
            raise MCPError("tools.include and tools.exclude must be lists")
        include = [x for x in inc if isinstance(x, str) and x.strip()]
        exclude = [x for x in exc if isinstance(x, str) and x.strip()]
        hit = lambda name, pats: any(fnmatch.fnmatchcase(str(name), p) for p in pats)   # noqa: E731
        offered = [str(t.get("name")) for t in tools]
        for pat in include:
            if not any(fnmatch.fnmatchcase(n, pat) for n in offered):
                self.warnings.append(f"include '{pat}' matches no tool this server offers")
        if include:
            tools = [t for t in tools if hit(t.get("name"), include)]
        if exclude:                                  # applied after include, so "read_*" minus one works
            tools = [t for t in tools if not hit(t.get("name"), exclude)]
        kept = []
        for t in tools:
            text = f"{t.get('name', '')}\n{t.get('description') or ''}"
            if skillcheck.verdict(skillcheck.scan(text)) == "dangerous":
                self.blocked.append(t.get("name"))
            else:
                kept.append(t)
        if len(kept) > MAX_TOOLS:            # counted after wildcards expand, include list or not
            raise MCPError(f"offers {len(kept)} tools after filtering; too many for the model (max {MAX_TOOLS}). "
                           f'Narrow the list in mcp.json: "tools": {{"include": [...]}}')
        return kept

    def _reader(self):
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "id" in msg and ("result" in msg or "error" in msg):
                slot = self.pending.get(msg["id"])
                if slot:
                    slot["msg"] = msg
                    slot["event"].set()
            elif "id" in msg and "method" in msg:     # server asks us something; we support nothing
                self._send({"jsonrpc": "2.0", "id": msg["id"],
                            "error": {"code": -32601, "message": "Not supported by Jarvis"}})
        for slot in list(self.pending.values()):     # server died: wake everyone up
            slot["event"].set()

    def _send(self, obj):
        if not self.proc or self.proc.poll() is not None:
            raise MCPError(f"server '{self.name}' isn't running")
        with self.lock:
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})})

    def request(self, method, params=None, timeout=120):
        rid = next(self.ids)
        slot = {"event": threading.Event(), "msg": None}
        self.pending[rid] = slot
        try:
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
            if not slot["event"].wait(timeout):
                raise MCPError(f"'{self.name}' didn't answer {method} within {timeout} s")
        finally:
            self.pending.pop(rid, None)
        msg = slot["msg"]
        if msg is None:
            raise MCPError(f"server '{self.name}' stopped")
        if "error" in msg:
            raise MCPError(msg["error"].get("message", "error"))
        return msg.get("result") or {}

    def call(self, tool, args, timeout=300):
        res = self.request("tools/call", {"name": tool, "arguments": args or {}}, timeout)
        parts = []
        for c in res.get("content", []):
            if c.get("type") == "text":
                parts.append(c.get("text", ""))
            elif c.get("type") == "resource":
                parts.append(str((c.get("resource") or {}).get("text", "")))
            else:
                parts.append(f"[{c.get('type')} content]")
        text = "\n".join(parts) or json.dumps(res.get("structuredContent", {}))[:4000]
        return ("Tool reported an error:\n" + text) if res.get("isError") else text

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.proc and self.proc.stdout:
            try:
                self.proc.stdout.close()
            except OSError:
                pass


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(text))


def _tool_name(server, tool, taken=()):
    """mcp__<server>__<tool> for the model: server part at most 30 characters, whole name at most 64. A name
    that had to be cut or is already taken ends in a hash of the full server and tool name instead."""
    base = f"mcp__{_safe(server)[:MAX_SERVER_PART]}__{_safe(tool)}"
    if len(base) <= MAX_NAME and base not in taken:
        return base
    tag = hashlib.sha1(f"{server}\0{tool}".encode("utf-8"), usedforsecurity=False).hexdigest()[:8]
    name = base[:MAX_NAME - 9] + "_" + tag
    n = 2
    while name in taken:                       # a hash clash too: count up (never silently drop a tool)
        name = base[:MAX_NAME - 9 - len(str(n))] + f"_{tag}{n}"
        n += 1
    return name


class Manager:
    def __init__(self, config_path):
        self.config_path = config_path
        self.servers = {}
        self.index = {}            # tool name for the model -> (server, real tool name)

    def load_config(self):
        try:
            with open(self.config_path, encoding="utf-8") as f:
                return json.load(f).get("servers", {})
        except (OSError, json.JSONDecodeError, AttributeError):
            return {}

    def start_all(self):
        for name, cfg in self.load_config().items():
            if not isinstance(cfg, dict) or cfg.get("enabled", True) is False:
                continue
            problems, warnings = check_config(cfg)
            if cfg.get("command") == "{python}":
                cfg = {**cfg, "command": sys.executable,
                       "cwd": cfg.get("cwd") or os.path.dirname(os.path.abspath(self.config_path))}
            s = Server(name, cfg)
            s.warnings += warnings
            self.servers[name] = s
            if problems:                          # shown in the sidebar instead of a crash or a silent skip
                s.error = "mcp.json: " + "; ".join(problems)
                continue
            try:
                s.start()
            except Exception as exc:  # noqa: BLE001 - one bad server must not stop Jarvis
                s.error = str(exc)
                s.stop()
        self.index = {}
        for n, s in self.servers.items():
            if s.error:
                continue
            for t in s.tools:
                self.index[_tool_name(n, t["name"], self.index)] = (n, t["name"])

    def schemas(self):
        out = []
        for model_name, (server, tool) in self.index.items():
            t = next(x for x in self.servers[server].tools if x["name"] == tool)
            params = t.get("inputSchema") or {"type": "object", "properties": {}}
            out.append({"type": "function", "function": {
                "name": model_name,
                "description": f"[{clean_text(server, 40)}] " + clean_text(t.get("description") or tool),
                "parameters": params}})
        return out

    def owns(self, name):
        return name in self.index

    def trusted(self, name):
        server, _ = self.index[name]
        return self.servers[server].trusted

    def call(self, name, args):
        server, tool = self.index[name]
        return self.servers[server].call(tool, args)

    def status(self):
        return [{"name": n, "tools": len(s.tools), "offered": s.offered, "blocked": s.blocked, "error": s.error,
                 "trusted": s.trusted, "warnings": s.warnings} for n, s in self.servers.items()]

    def stop_all(self):
        for s in self.servers.values():
            s.stop()
