"""
Checks why online AIs can't be reached from this laptop, and writes diagnose-online.txt.
The report never contains a key: only its length and whether it has the right shape.
Run it with diagnose-online.bat, then send the report (or ask Claude to read it).
"""

import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from core import online  # noqa: E402

OUT = os.path.join(HERE, "diagnose-online.txt")
lines = []


def say(text=""):
    print(text)
    lines.append(text)


def hide(text, keys):
    text = online.SECRET.sub("[key]", text or "")
    for k in keys:
        if k:
            text = text.replace(k, "[key]")
    return " ".join(text.split())[:160]


class Chain(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        req.chain = getattr(req, "chain", []) + [f"{code} -> {newurl.split('?')[0]}"]
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.chain = req.chain
        return new


def call(url, key=None, payload=None, headers=None, use_proxy=True, keys=()):
    h = {"User-Agent": "JarvisStudio/3", "Content-Type": "application/json"}
    if key:
        h["Authorization"] = "Bearer " + key
    h.update(headers or {})
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data else "GET")
    handlers = [Chain()] + ([] if use_proxy else [urllib.request.ProxyHandler({})])
    opener = urllib.request.build_opener(*handlers)
    t = time.time()
    try:
        with opener.open(req, timeout=60) as r:
            body = r.read().decode("utf-8", "replace")
            code, server, ctype = r.status, r.headers.get("Server", "?"), r.headers.get("Content-Type", "?")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        code, server, ctype = e.code, e.headers.get("Server", "?"), e.headers.get("Content-Type", "?")
    except Exception as e:  # noqa: BLE001
        return f"FAILED after {time.time() - t:.1f}s: {type(e).__name__}: {hide(str(e), keys)}"
    chain = "; redirected " + ", ".join(getattr(req, "chain", [])) if getattr(req, "chain", None) else ""
    return f"HTTP {code} in {time.time() - t:.1f}s, server={server}, type={ctype.split(';')[0]}{chain}\n      body: {hide(body, keys)}"


def main():
    say("Jarvis online check, " + time.strftime("%Y-%m-%d %H:%M"))
    say(f"Python {sys.version.split()[0]} on {sys.platform}")
    proxies = {k: v for k, v in urllib.request.getproxies().items() if k in ("http", "https", "all")}
    say("Proxy settings Python sees: " + (", ".join(f"{k}={v.split('@')[-1]}" for k, v in proxies.items()) or "none"))
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"):
        if os.environ.get(var) or os.environ.get(var.lower()):
            say(f"  environment {var} is set")
    cfg = online.load(os.path.join(HERE, "cloud.json"))
    keys = [v.get("key", "") for v in cfg["providers"].values()]

    say("\n== Address lookups (DNS)")
    hosts = sorted({spec["base"].split("/")[2] for spec in online.PROVIDERS.values()} |
                   {"www.google.com"})
    for host in hosts:
        try:
            ips = sorted({a[4][0] for a in socket.getaddrinfo(host, 443)})
            odd = [ip for ip in ips if ip.startswith(("0.", "127.", "10.", "192.168.", "::1")) or ip == "::"]
            say(f"  {host}: {', '.join(ips[:4])}" + ("   <-- points inside this laptop/network: blocked by a DNS filter?" if odd else ""))
        except OSError as e:
            say(f"  {host}: LOOKUP FAILED ({e})")

    say("\n== Each service")
    for pid, spec in online.PROVIDERS.items():
        entry = cfg["providers"].get(pid, {})
        key = entry.get("key", "")
        say(f"\n[{spec['name']}]  " + (online.describe_key(pid, key) if key else "no key saved"))
        murl = spec.get("models_url") or spec["base"] + "/models"
        say("  list models: " + call(murl, key or None, headers=spec.get("headers"), keys=keys))
        if not key:
            continue
        model = entry.get("picked") or (spec.get("fallback") or [""])[0]
        if not model:
            try:
                model = online.choose(online._list_models(pid, dict(entry)), spec["prefer"]) or ""
            except Exception as e:  # noqa: BLE001
                say(f"  (couldn't pick a model: {hide(str(e), keys)})")
        if model:
            body = online._payload(pid, model, [{"role": "user", "content": "Reply with the single word: ready"}], 800)
            say(f"  ask {model}: " + call(spec["base"] + "/chat/completions", key, body, spec.get("headers"), keys=keys))
            if proxies:
                say(f"  ask again WITHOUT the proxy: " + call(spec["base"] + "/chat/completions", key, body,
                                                               spec.get("headers"), use_proxy=False, keys=keys))
        time.sleep(1.2)                       # Mistral's free plan allows about one request a second

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nSaved: {OUT}\nNo keys are in it. Tell Claude 'check the diagnose report'.")


if __name__ == "__main__":
    main()
