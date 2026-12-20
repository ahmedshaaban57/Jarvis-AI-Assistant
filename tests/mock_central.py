"""A pretend Central + Wellness, for the tests. Behaves like the real ones where it matters:
Central only answers a known key and hands out a single-use sign-in link; Wellness turns that
link into a session cookie, keeps one JSON document per person, and refuses a write made on an
old copy (409)."""
import hashlib
import http.server
import json
import threading
import urllib.parse
import uuid

KEYS = {"cj_" + "a" * 43: "ahmed", "cj_" + "b" * 43: "friend"}
TOKENS, SESSIONS = {}, {}
DOCS = {"ahmed": {}, "friend": {}}
PLAN = {str(d): [] for d in range(7)}
CALLS = []
STATE = {"conflict_once": False, "expire_sessions": False, "wrong_link": False, "plan_view": True}


def reset():
    TOKENS.clear(); SESSIONS.clear(); CALLS.clear()
    DOCS["ahmed"], DOCS["friend"] = {}, {}
    STATE.update(conflict_once=False, expire_sessions=False, wrong_link=False, plan_view=True)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj, headers=None):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _who(self):
        cookie = self.headers.get("Cookie") or ""
        for part in cookie.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "wellness_session" and v in SESSIONS:
                if STATE["expire_sessions"]:
                    SESSIONS.pop(v)
                    STATE["expire_sessions"] = False
                    return None
                return SESSIONS[v]
        return None

    def do_POST(self):
        CALLS.append(("POST", self.path))
        if self.path == "/api/jarvis":
            m = (self.headers.get("Authorization") or "").replace("Bearer ", "")
            who = KEYS.get(m)
            if not who:
                return self._json(401, {"error": "This Jarvis key isn't valid (it may have been revoked)."})
            b = self._body()
            base = f"http://127.0.0.1:{self.server.server_port}"
            if b.get("action") == "whoami":
                return self._json(200, {"username": who, "name": who.title(),
                                        "apps": [{"key": "wellness", "name": "Wellness", "url": base + "/w"}]})
            if b.get("action") == "sso":
                t = uuid.uuid4().hex
                TOKENS[t] = who
                host = "http://evil.example" if STATE["wrong_link"] else base
                return self._json(200, {"url": f"{host}/w/api/sso?token={t}&to=/"})
            return self._json(400, {"error": "unknown action"})
        self._json(404, {"error": "no"})

    def do_GET(self):
        CALLS.append(("GET", self.path))
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/w/api/sso":
            who = TOKENS.pop((q.get("token") or [""])[0], None)       # single use
            if not who:
                self.send_response(302); self.send_header("Location", "/?central=expired"); self.end_headers()
                return
            sid = uuid.uuid4().hex
            SESSIONS[sid] = who
            self.send_response(302)
            self.send_header("Set-Cookie", f"wellness_session={sid}; Path=/; HttpOnly")
            self.send_header("Location", "/")
            self.end_headers()
            return
        if u.path == "/w/api/data":
            who = self._who()
            if not who:
                return self._json(401, {"error": "Sign in first."})
            if q.get("view") == ["plan"] and STATE["plan_view"]:
                vs = json.loads(DOCS[who].get("vitasched_v1") or "{}")
                custom = vs.get("customSchedule") or {}
                sched = {str(d): custom.get(str(d), PLAN[str(d)] if who == "ahmed" else []) for d in range(7)}
                return self._json(200, {"primary": who == "ahmed", "schedule": sched})
            return self._json(200, dict(DOCS[who]))
        self._json(404, {"error": "no"})

    def do_PUT(self):
        CALLS.append(("PUT", self.path))
        if self.path != "/w/api/data":
            return self._json(404, {"error": "no"})
        who = self._who()
        if not who:
            return self._json(401, {"error": "Sign in first."})
        b = self._body()
        cur = DOCS[who].get(b["key"])
        cur_hash = sha(cur) if isinstance(cur, str) else "none"
        if STATE["conflict_once"]:
            STATE["conflict_once"] = False
            DOCS[who][b["key"]] = json.dumps({"days": {}, "changed": "elsewhere"})   # the phone saved meanwhile
            return self._json(409, {"error": "This was changed on another device.", "conflict": True})
        if b.get("base") and b["base"] != cur_hash:
            return self._json(409, {"error": "This was changed on another device.", "conflict": True})
        DOCS[who][b["key"]] = b["value"]
        self._json(200, {"ok": True})


def start():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"
