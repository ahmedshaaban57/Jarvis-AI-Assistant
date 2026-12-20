"""
Ask other AI models, only after Ahmed says yes, and bring back the best answer.

Several free services (Google Gemini, Groq, OpenRouter, NVIDIA, Mistral) all
speak the same OpenAI-style API, so one small client talks to all of them. Jarvis asks every one
he has set up at the same time, then the strongest of them compares the answers and writes the
single most accurate one, saying where they agreed and where they didn't.

Model names change every few months, so nothing is hard-coded: each service is asked for its
current list and the best match is picked (and remembered for a week). If that model is retired,
isn't on the free tier, or gives an empty answer, the next best one is tried automatically and the
bad one is skipped for a week.

Privacy: free tiers may use prompts to train their models. Before anything is sent, the text is
screened: keys, tokens, passwords and e-mail addresses are removed, and words like "exam" or
"EgyptAir" raise a warning in the approval window, which shows exactly what will be sent.
"""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import secretscan

PROVIDERS = {
    "gemini": {"name": "Google Gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai",
               "key_url": "https://aistudio.google.com/apikey",
               "how": "Sign in with Google, press Create API key, copy it. Free (Flash models), no card.",
               # Pro models left the free tier, so only Flash / Flash-Lite / Gemma are used
               "prefer": [r"^gemini-[\d.]+-flash(-latest)?$", r"^gemini-[\d.]+-flash-preview(-[\d-]+)?$",
                          r"^gemma-\d+-(27|31)b", r"^gemini-[\d.]+-flash-lite(-latest)?$", r"^gemini-flash-latest$"]},
    "groq": {"name": "Groq", "base": "https://api.groq.com/openai/v1", "key_url": "https://console.groq.com/keys",
             "how": "Sign up, open API Keys, Create API Key. Free, no card. Very fast.",
             "prefer": [r"gpt-oss-120b$", r"llama-?[\d.]+-70b", r"kimi-k\d", r"qwen.*-3\db", r"70b"]},
    "openrouter": {"name": "OpenRouter (free models)", "base": "https://openrouter.ai/api/v1",
                   "key_url": "https://openrouter.ai/keys",
                   "how": "Sign up, open Keys, Create Key. Only models marked :free are used, so it costs nothing.",
                   "prefer": [r"nemotron-3-ultra.*:free$", r"nemotron-3\.5-super.*:free$", r"deepseek.*(r1|v3|v4|chat).*:free$",
                              r"qwen3.*(235b|coder|max).*:free$", r"gpt-oss-120b:free$", r"gemma-4-31b.*:free$",
                              r"llama.*(70b|405b|maverick).*:free$"]},
    "nvidia": {"name": "NVIDIA (free)", "base": "https://integrate.api.nvidia.com/v1",
               "key_url": "https://build.nvidia.com/settings/api-keys",
               "how": "Sign in, verify your phone once, press Generate API Key (starts with nvapi-). Free, 40 requests a minute, no card.",
               "prefer": [r"^deepseek-ai/deepseek-v\d[\d.]*-pro", r"^deepseek-ai/deepseek-v\d", r"^moonshotai/kimi-k\d",
                          r"^z-ai/glm-?\d", r"^qwen/qwen3[\d.]*-(235b|397b|480b|coder)", r"^nvidia/.*nemotron.*ultra",
                          r"^openai/gpt-oss-120b$", r"^meta/llama-[\d.]+-(405b|70b)-instruct$"]},
    "mistral": {"name": "Mistral", "base": "https://api.mistral.ai/v1", "key_url": "https://console.mistral.ai/api-keys",
                "how": "Sign up, choose the free Experiment plan, create an API key.",
                "prefer": [r"^mistral-large-latest$", r"^mistral-medium-latest$", r"^magistral-medium-latest$",
                           r"^mistral-small-latest$"]},
    # Free plan: 10,000 "neurons" a day (about 100 short answers on the 70B model), resets 00:00 UTC.
    # Its OpenAI-style address includes the account ID, so the key is saved as ACCOUNT_ID:TOKEN.
    "cloudflare": {"name": "Cloudflare Workers AI", "base": "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1",
                   "key_url": "https://dash.cloudflare.com/profile/api-tokens",
                   "how": "Free account, no card. Copy your Account ID (Workers AI page), then create an API token "
                          "with the Workers AI template. Paste them as ACCOUNT_ID:TOKEN (with a colon between).",
                   "fallback": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"], "no_list": True,
                   "prefer": [r"llama-3\.3-70b-instruct-fp8-fast$"]},
}
JUDGE_ORDER = ["gemini", "nvidia", "mistral", "groq", "cloudflare", "openrouter"]   # GitHub Models was retired in July 2026
REPICK_SECONDS = 7 * 24 * 3600
LAT_KEEP = 10                     # answer times remembered per provider, for the picker's "typical time"
SYSTEM = ("You are an expert assistant. Answer accurately and concretely. Prefer facts you are sure of; say "
          "clearly when something is uncertain or depends on versions. Use short paragraphs and code blocks "
          "for commands and code.")
JUDGE = """Several AI models answered the same question. Check their answers against each other and against
what you know. Write the single best answer: keep what is correct and useful, fix or drop what is wrong,
and don't mention the models in that part. Then add one final line starting with "Agreement:" that
says in one sentence whether they agreed, and if not, who was wrong about what."""

# ---- privacy screen -----------------------------------------------------------------------
SECRET = re.compile(r"(?i)\b(sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|AIza[0-9a-z_-]{30,}|"
                    r"xox[abp]-[a-z0-9-]{10,}|nvapi-[a-z0-9_-]{20,}|eyJ[a-z0-9_-]{10,}\.[a-z0-9_-]{10,}\.[a-z0-9_-]{10,}|"
                    r"[a-f0-9]{32,}|AKIA[0-9A-Z]{16})\b")
PASSWORD = re.compile(r"(?i)\b(password|passwd|pwd|pass|كلمة السر|الباسورد)\s*[:=]?\s*\S+")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
HOME = re.compile(r"(?i)\b([a-z]:\\users\\)[^\\\s\"']+")
WARN_WORDS = {
    "exam": "it mentions an exam: exam answers shouldn't go to an online AI",
    "quiz": "it mentions a quiz: answers to graded work shouldn't go online",
    "midterm": "it mentions a midterm: exam answers shouldn't go online",
    "امتحان": "it mentions an exam (امتحان): exam answers shouldn't go online",
    "egyptair": "it mentions EgyptAir: work data shouldn't go to free online AIs",
    "client": "it mentions a client: client data shouldn't go to free online AIs",
    "confidential": "it's marked confidential",
    "internal": "it may be internal work data",
}


def private_block(text):
    """A reason to keep this on the LOCAL model instead of sending it to a free online AI, or None.
    Secrets and e-mails are redacted by screen(), but graded-work answers and work/client data must
    never leave the laptop at all, so an automatic route is cancelled when one is present."""
    low = (text or "").lower()
    for word, why in WARN_WORDS.items():
        if re.search(rf"\b{re.escape(word)}\b" if word.isascii() else re.escape(word), low):
            return why
    return None


def screen(text):
    """(text that is safe to send, [warnings]). Secrets are removed, not just flagged."""
    clean, warnings = text or "", []
    clean, n = secretscan.redact(clean)
    n2 = len(SECRET.findall(clean))          # the old key list, in case it knows a shape the new one doesn't
    clean = SECRET.sub("[removed key]", clean)
    n += n2
    if n:
        warnings.append(f"removed {n} key/password{'s' if n > 1 else ''} from the text")
    if EMAIL.search(clean):
        clean = EMAIL.sub("[email]", clean)
        warnings.append("replaced e-mail addresses with [email]")
    clean = HOME.sub(r"\1[you]", clean)
    low = clean.lower()
    for word, why in WARN_WORDS.items():
        if re.search(rf"\b{re.escape(word)}\b" if word.isascii() else re.escape(word), low):
            warnings.append(why)
    return clean, warnings


# ---- keys -------------------------------------------------------------------------------
# What a real key looks like, to explain a refused key without ever showing it.
KEY_SHAPE = {
    "openrouter": (r"^sk-or-v1-[0-9a-f]{64}$", "sk-or-v1- followed by 64 letters and numbers (73 in total)"),
    "groq": (r"^gsk_[A-Za-z0-9]{40,60}$", "gsk_ followed by about 52 letters and numbers"),
    "nvidia": (r"^nvapi-[A-Za-z0-9_-]{40,}$", "nvapi- followed by about 64 letters and numbers"),
    "gemini": (r"^[A-Za-z0-9._-]{30,}$", "about 39 characters, usually starting AIza"),
    "mistral": (r"^[A-Za-z0-9_-]{32,64}$", "32 or more letters and numbers"),
}
INVISIBLE = re.compile(r"[\s\u200b-\u200f\u202a-\u202e\u2060\ufeff]+")


def clean_key(pid, key):
    """(key, problem). Removes what often comes along when copying: quotes, 'Bearer', 'Authorization:',
    spaces, line breaks and invisible characters. `problem` explains a key that can't be right."""
    k = INVISIBLE.sub("", key or "")
    k = re.sub(r"(?i)^(authorization:|api[_-]?key[:=]|[A-Z_]*API_KEY=)", "", k).strip("\"'`,;")
    k = re.sub(r"(?i)^bearer", "", k).strip("\"'`,;")
    if not k:
        return "", "the key is empty"
    if "..." in k or "…" in k or "•" in k or "***" in k:
        return k, ("that's the shortened key from the list, not the key itself. The full key is shown only once, "
                   "when you create it: make a new key and copy it straight away")
    if not k.isascii():
        return k, "the key has letters that can't be in a key (maybe Arabic or symbols were copied with it); copy it again"
    if pid == "cloudflare" and not re.match(r"^[a-f0-9]{32}:[A-Za-z0-9_-]{20,}$", k, re.I):
        return k, ("Cloudflare needs two things, pasted as ACCOUNT_ID:TOKEN: the 32-character Account ID, "
                   "a colon, then the API token")
    return k, ""


def token(entry):
    """The secret sent as 'Bearer'. For Cloudflare the saved key is ACCOUNT_ID:TOKEN, so only the token."""
    key = (entry or {}).get("key", "")
    return key.split(":", 1)[1] if ":" in key else key


def describe_key(pid, key):
    """A safe description of a saved key: its length and whether it has the right shape. Never the key itself."""
    shape = KEY_SHAPE.get(pid)
    if not shape:
        return f"the saved key is {len(key)} characters"
    name = info(pid)["name"].split(" (")[0]
    if re.match(shape[0], key):
        return f"the saved key is {len(key)} characters and has the right shape"
    return (f"the saved key is {len(key)} characters and doesn't look right: "
            f"{'an' if name[0] in 'AEIOU' else 'a'} {name} key is {shape[1]}. Copy it again from the site")


# ---- settings -----------------------------------------------------------------------------
def load(path):
    """Settings from cloud.json. The old single-service format is understood too."""
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    provs = cfg.get("providers")
    if not isinstance(provs, dict):
        provs = {}
        key = cfg.get("api_key") or ""
        if key and "PASTE" not in key:                          # the old cloud.json
            base = (cfg.get("base_url") or "").rstrip("/")
            pid = next((p for p, v in PROVIDERS.items() if v["base"].split("/")[2] in base), "custom")
            provs[pid] = {"key": key, "enabled": bool(cfg.get("enabled", True))}
            if pid == "custom":
                provs[pid].update(base=base, name=cfg.get("name", "Online AI"), model=cfg.get("model", ""))
    provs = {k: v for k, v in provs.items() if isinstance(v, dict) and (k in PROVIDERS or v.get("base"))}
    for k, v in provs.items():
        if v.get("key"):
            v["key"] = clean_key(k, v["key"])[0]          # fixes keys saved with "Bearer", quotes or spaces
    return {"providers": provs}


def save(path, cfg):
    # A provider still answering in the background (ask_race) may add a key while this runs, so the text
    # is built first, retrying if the dict changed under it, and only then written.
    for _ in range(5):
        try:
            text = json.dumps({"_help": "Jarvis's online AI keys. Private: never upload this file (it's in .gitignore).",
                               "providers": cfg["providers"]}, indent=2)
            break
        except RuntimeError:
            time.sleep(0.01)
    else:
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def ready(cfg):
    """[provider ids] that are switched on and have a key."""
    return [p for p, v in cfg["providers"].items()
            if v.get("enabled", True) and v.get("key") and "PASTE" not in v.get("key", "")]


def info(pid, entry=None):
    spec = dict(PROVIDERS.get(pid) or {"name": (entry or {}).get("name", pid), "base": (entry or {}).get("base", ""),
                                        "prefer": [], "key_url": "", "how": ""})
    if "{account}" in spec["base"]:
        key = (entry or {}).get("key", "")
        spec["base"] = spec["base"].format(account=key.split(":", 1)[0] if ":" in key else "")
    return spec


# ---- talking to a service -----------------------------------------------------------------
RETRY_WAIT = 2.5                       # seconds to wait after "too many requests" before one retry
GONE = re.compile(r"(?i)no longer available|limit: ?0\b|not available (for|on|in) (the )?free|free[_ ]tier.*(not|0)|"
                  r"does not exist|model[_ ]not[_ ]found|not found|unknown model|invalid model|no endpoints found(?! matching your data policy)|"
                  r"is not supported|unsupported model|not have access to (the )?model|deprecated")


class ServiceError(RuntimeError):
    """A failed call. `fatal`: no other model will help (bad key, offline, account setting).
    `gone`: this model can't be used on this key (retired / not free): skip it for a week."""

    def __init__(self, message, code=None, body="", fatal=False):
        super().__init__(message)
        self.code, self.body = code, body or ""
        self.fatal = fatal
        self.gone = not fatal and (code == 404 or bool(GONE.search(self.body)))


def _request(url, key, payload=None, timeout=90, extra=None):
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json",
               "User-Agent": "JarvisStudio/3", "HTTP-Referer": "https://github.com/ahmedshaaban57", "X-Title": "Jarvis"}
    headers.update(extra or {})
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    host = url.split("/")[2]
    try:
        with urllib.request.urlopen(req, timeout=max(2, timeout)) as r:
            raw = r.read().decode("utf-8", "replace")
            server = r.headers.get("Server", "") or "unknown"
            landed = r.geturl().split("/")[2] if r.geturl() else host
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:400]
        if "data policy" in body:
            raise ServiceError("OpenRouter's privacy setting blocks the free models: open openrouter.ai/settings/privacy "
                               "and allow free model endpoints, then Test again", exc.code, body, fatal=True) from exc
        msg = {401: "the key was refused", 403: "the key isn't allowed to use this",
               429: "too many requests or the free limit is used up for now", 404: "model not found"}.get(exc.code, f"error {exc.code}")
        raise ServiceError(f"{msg}: {body[:250]}", exc.code, body, fatal=exc.code == 401) from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, OSError)) and "timed out" in str(exc.reason):
            raise ServiceError("it took too long to answer") from exc
        if "getaddrinfo" in str(exc.reason) or "Name or service not known" in str(exc.reason):
            raise ServiceError(f"couldn't find {host} on the internet (the address lookup failed). If other sites open, "
                               "a VPN, DNS filter or antivirus may be blocking it; otherwise the connection dropped: Test again",
                               fatal=True) from exc
        raise ServiceError(f"can't reach it ({exc.reason})", fatal=True) from exc
    except (TimeoutError, OSError) as exc:                  # timed out while reading the answer
        raise ServiceError("the connection dropped or took too long") from exc
    try:
        return json.loads(raw)
    except ValueError:
        sample = " ".join(raw.split())[:60]
        where = f" (server: {server}" + (f", sent on to {landed}" if landed != host else "") + ")"
        raise ServiceError(f"something other than {host} answered" + where + (f": '{sample}'" if sample else ": an empty page") +
                           ". Usually a VPN, antivirus web protection, DNS filter or proxy on this laptop or network. "
                           "Run diagnose-online.bat and send Claude the report", body=raw[:400], fatal=True) from None


def _vkey(name):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name)]


SKIP_WORDS = re.compile(r"embed|tts|whisper|guard|image|vision-only|audio|moderation|rerank|span-\d|fish|nano-omni|"
                        r"lightning|reward|retriever|safety|parse|ocr|translate|-base$|live", re.I)


def ranked(ids, prefer):
    """Every usable model, best first: by preference pattern, newest version first within a pattern.
    Models that match no pattern are left out: better no model than a wrong (or paid) one."""
    ids = [i for i in ids if i and not SKIP_WORDS.search(i)]
    out = []
    for pat in prefer:
        for i in sorted((i for i in ids if re.search(pat, i, re.I)), key=_vkey, reverse=True):
            if i not in out:
                out.append(i)
    return out


def choose(ids, prefer):
    """The single best model, or None."""
    best = ranked(ids, prefer)
    return best[0] if best else None


def _list_models(pid, entry, timeout=30):
    spec = info(pid, entry)
    if spec.get("no_list"):                              # a fixed, free-plan model: nothing to look up
        return list(spec["fallback"])
    try:
        data = _request(spec.get("models_url") or spec["base"] + "/models", token(entry), timeout=timeout,
                        extra=spec.get("headers"))
    except ServiceError as exc:
        if spec.get("fallback") and not exc.fatal:      # the list failed but chatting may still work
            return list(spec["fallback"])
        raise
    items = data.get("data") if isinstance(data, dict) else data
    ids = []
    for m in items or []:
        mid = (m.get("id") or m.get("name") or "") if isinstance(m, dict) else str(m)
        ids.append(mid.split("models/", 1)[-1])
    if not ids and spec.get("fallback"):
        return list(spec["fallback"])
    return ids


def _skipped(entry, now):
    return {m for m, t in (entry.get("skip") or {}).items() if now - t < REPICK_SECONDS}


def _models_to_try(pid, entry, now=None):
    """The remembered model first, then the rest of the service's list, best first."""
    now = now or time.time()
    if entry.get("model") and entry.get("model") != "auto":
        yield entry["model"]
        return
    skip = _skipped(entry, now)
    picked = entry.get("picked")
    if picked and now - entry.get("picked_at", 0) < REPICK_SECONDS and picked not in skip:
        yield picked
    found = False
    for m in ranked(_list_models(pid, entry), info(pid, entry)["prefer"]):
        if m not in skip:
            found = True
            yield m
    if not found and not picked:
        raise ServiceError("no suitable free model found in its list", fatal=True)


def pick_model(pid, entry, now=None):
    """The best model this service offers today. Remembered in the entry for a week."""
    now = now or time.time()
    model = next(_models_to_try(pid, entry, now))
    if entry.get("picked") != model and not (entry.get("model") and entry["model"] != "auto"):
        entry["picked"], entry["picked_at"] = model, now
    return model


THINKS_OPENAI = re.compile(r"(^|/)(gpt-5|o\d)(\b|-)", re.I)


def _payload(pid, model, messages, max_tokens):
    """The request. Thinking models (Nemotron, Gemini, DeepSeek...) spend part of max_tokens thinking
    first, so the limit is generous; on OpenRouter the thinking text is left out of the reply.
    OpenAI's thinking models (GPT-5, o3...) want max_completion_tokens and no temperature."""
    body = {"model": model, "messages": messages}
    if THINKS_OPENAI.search(model):
        body["max_completion_tokens"] = max_tokens
    else:
        body.update(temperature=0.3, max_tokens=max_tokens)
    if pid == "openrouter":
        body["reasoning"] = {"exclude": True}
    return body


def _text(data):
    choice = (data.get("choices") or [{}])[0] if isinstance(data, dict) else {}
    content = (choice.get("message") or {}).get("content") or ""
    if isinstance(content, list):                                  # some services send parts
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    content = re.sub(r"<think>.*?(</think>|$)", "", content, flags=re.S).strip()
    return content, choice.get("finish_reason") or ""


def _chat(pid, entry, model, messages, max_tokens, timeout):
    spec = info(pid, entry)
    for attempt in range(2):
        try:
            data = _request(spec["base"] + "/chat/completions", token(entry),
                            _payload(pid, model, messages, max_tokens), timeout=timeout, extra=spec.get("headers"))
            break
        except ServiceError as exc:
            if exc.code == 429 and not exc.gone and attempt == 0:    # usually "too fast": wait and retry once
                time.sleep(RETRY_WAIT)
                continue
            raise
    text, why = _text(data)
    if not text:
        raise ServiceError(f"{model} sent back an empty answer" +
                           (" (it ran out of room while thinking)" if why == "length" else f" (finish: {why or 'none'})"))
    return text


def _hint(pid, errors):
    if pid == "mistral" and errors and all("too many requests" in e for e in errors):
        return (" Mistral refuses every model, so it's the account, not speed: open admin.mistral.ai/plateforme/limits, "
                "make sure the free plan is active (phone verified, data-sharing accepted for the free tier), then Test again")
    return ""


def ask_one(pid, entry, messages, max_tokens=6000, timeout=120, tries=4, per_model=None, record=True):
    """Asks one service. If its model is retired, not free, busy, too slow or answers empty, the next best
    model is tried (up to `tries`, within `timeout` seconds overall, at most `per_model` seconds each)."""
    spec = info(pid, entry)
    start = time.time()
    tried, errors = [], []
    for model in _models_to_try(pid, entry, start):
        if model in tried:
            continue
        left = timeout - (time.time() - start)
        if len(tried) >= tries or (tried and left < 10):
            break
        tried.append(model)
        try:
            text = _chat(pid, entry, model, messages, max_tokens, min(left, per_model or left))
        except ServiceError as exc:
            if exc.fatal:
                raise
            errors.append(f"{model}: {exc}")
            if exc.gone:
                entry.setdefault("skip", {})[model] = time.time()
            if entry.get("picked") == model:
                entry.pop("picked", None)
            continue
        if entry.get("picked") != model and not (entry.get("model") and entry["model"] != "auto"):
            entry["picked"], entry["picked_at"] = model, time.time()
        secs = round(time.time() - start, 1)
        if record:                                   # the picker shows a measured typical time, not a guess
            entry["lat"] = (entry.get("lat") or [])[-(LAT_KEEP - 1):] + [secs]
        return {"id": pid, "name": spec["name"], "model": model, "answer": text, "seconds": secs}
    if errors:
        raise ServiceError((errors[0] if len(errors) == 1 else
                            f"tried {len(errors)} models, none worked. First: {errors[0][:160]}  Last: {errors[-1][:160]}")
                           + _hint(pid, errors))
    raise ServiceError("no suitable free model found in its list")


def ask_all(cfg, question, ids=None, timeout=90):
    """Asks every ready service at once. Returns (answers, failures)."""
    ids = ids or ready(cfg)
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    answers, failures, lock = [], [], threading.Lock()

    def worker(pid):
        try:
            res = ask_one(pid, cfg["providers"][pid], msgs, timeout=timeout)
            with lock:
                answers.append(res)
        except Exception as exc:  # noqa: BLE001 - one service failing doesn't stop the others
            with lock:
                failures.append({"id": pid, "name": info(pid, cfg["providers"][pid])["name"], "error": str(exc)[:200]})

    threads = [threading.Thread(target=worker, args=(p,), daemon=True) for p in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout + 30)
    order = {p: i for i, p in enumerate(JUDGE_ORDER)}
    answers.sort(key=lambda a: order.get(a["id"], 99))
    return answers, failures


def ask_race(cfg, question, ids, grace=8.0, timeout=90, prefer=None, deadline=None):
    """Asks `ids` at once, but doesn't wait for the slowest. When the first answer arrives, it waits up to
    `grace` more seconds for the others (grace=None: no early stop), and never longer than `deadline`
    seconds in all, then returns what has answered (best first by `prefer`, else JUDGE_ORDER). Stragglers
    keep running in the background and are ignored. Returns (answers, failures); a provider still running
    when the wait ends is listed in neither."""
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    answers, failures = [], []
    cond = threading.Condition()
    # Each worker gets its own copy of its settings; only the ones that finished in time are copied back,
    # so a straggler can never change the live config (or the results) after this returns.
    own = {p: json.loads(json.dumps(cfg["providers"][p])) for p in ids}
    done = set()

    def worker(pid):
        try:
            res = ask_one(pid, own[pid], msgs, timeout=timeout)
            with cond:
                answers.append(res)
                done.add(pid)
                cond.notify_all()
        except Exception as exc:  # noqa: BLE001 - one service failing doesn't stop the others
            with cond:
                failures.append({"id": pid, "name": info(pid, own[pid])["name"], "error": str(exc)[:200]})
                done.add(pid)
                cond.notify_all()

    for p in ids:
        threading.Thread(target=worker, args=(p,), daemon=True).start()
    end = time.monotonic() + min(timeout + 30, deadline or float("inf"))
    graced = grace is None
    with cond:
        while len(answers) + len(failures) < len(ids):
            if answers and not graced:               # the first answer is in: the others get `grace` seconds
                end, graced = min(end, time.monotonic() + grace), True
            left = end - time.monotonic()
            if left <= 0:
                break
            cond.wait(left)
        got, bad, finished = list(answers), list(failures), set(done)
    for p in finished:                               # learned model picks, skips and times, from those in time
        cfg["providers"][p] = own[p]
    order = {p: i for i, p in enumerate(prefer or JUDGE_ORDER)}
    got.sort(key=lambda a: order.get(a["id"], 99))
    return got, bad


def best_answer(cfg, question, answers, local=None, judge=None, budget=None):
    """One answer from several. The strongest service that answered compares them; if that fails,
    `local(messages)` (Jarvis's own model) does it. Returns (text, judged_by). `judge` overrides the
    default comparison instructions (used for source-grounded answers, where the judge must trust the
    web pages over its own older training). `budget`: at most this many seconds for judging in all; when
    it runs out, the strongest single answer is returned as it is (judged_by None)."""
    if not answers:
        return "", None
    if len(answers) == 1:
        return answers[0]["answer"], answers[0]["name"]
    listing = "\n\n".join(f"### Answer {i} ({a['name']})\n{a['answer'][:6000]}" for i, a in enumerate(answers, 1))
    msgs = [{"role": "system", "content": judge or JUDGE},
            {"role": "user", "content": f"Question:\n{question}\n\n{listing}"}]
    stop = time.monotonic() + budget if budget else None
    for a in answers:                                          # already sorted strongest first
        left = (stop - time.monotonic()) if stop else 120
        if left < 5:
            return answers[0]["answer"], None
        try:
            return ask_one(a["id"], cfg["providers"][a["id"]], msgs, max_tokens=6000, record=False,
                           timeout=left, tries=2 if stop else 4)["answer"], a["name"]
        except Exception:  # noqa: BLE001 - try the next one
            continue
    if stop:                                                   # no time for the slow local model
        return answers[0]["answer"], None
    if local:
        try:
            return local(msgs), "Jarvis (offline)"
        except Exception:  # noqa: BLE001
            pass
    return answers[0]["answer"], answers[0]["name"]


def test(cfg, pid):
    """Checks a key: picks the model and asks for a one-word reply."""
    entry = cfg["providers"][pid]
    entry.pop("picked", None)
    entry.pop("skip", None)                     # a fresh test gives every model another chance
    try:
        # each model gets 25 s: a busy or queued one is passed over, and the one that answers is remembered
        res = ask_one(pid, entry, [{"role": "user", "content": "Reply with the single word: ready"}],
                      max_tokens=1500, timeout=110, tries=5, per_model=25)
    except ServiceError as exc:
        if exc.code in (401, 403) and entry.get("key"):
            about = describe_key(pid, entry["key"])
            if "right shape" in about:
                about += ", so it may have been deleted or disabled on the website. Make a new key"
            raise ServiceError(f"{str(exc)[:160]}  ->  {about}", exc.code, exc.body, True) from exc
        raise
    return {"model": res["model"], "seconds": res["seconds"], "reply": res["answer"][:40]}
