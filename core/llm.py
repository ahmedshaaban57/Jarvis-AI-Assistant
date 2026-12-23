"""
Talking to Ollama with tools (function calling), streamed piece by piece.

chat_stream() yields:
    ("think", text)        the model's private reasoning (only when think=True)
    ("text", text)         part of the visible answer
    ("tool_calls", list)   the model wants to use tools: [{"name": ..., "arguments": {...}}]
    ("error", text)        something went wrong; nothing more follows
"""

import ast
import os
import hashlib
import json
import re
import urllib.error
import urllib.request

NO_TOOLS = "does not support tools"


CTX_CAP = 32768                        # never request more context than this
LAST_STATS = {}                        # Ollama's numbers for the last finished reply (speed tests read this)


def _fit(messages, tools, floor):
    """num_ctx must hold the whole prompt or Ollama refuses it. Start from the floor (small and fast)
    and grow in fixed steps only as far as the messages, any screenshots and the tool schemas need."""
    chars = sum(len(m.get("content") or "") for m in messages)
    chars += 1200 * sum(len(m.get("images") or []) for m in messages)
    if tools:
        chars += len(json.dumps(tools))
    need = chars // 3 + 2048
    c = max(int(floor or 8192), 4096)
    while c < need and c < CTX_CAP:
        c += 4096
    return min(c, CTX_CAP)


def rescue_json(raw):
    """Turn a tool call's arguments string into a dict, repairing the usual small-model slips:
    code fences, trailing commas, Python-style quotes/True/None, and missing closing brackets.
    Falls back to {"input": raw} so the call still reaches the tool and can be refused there."""
    text = (raw or "").strip()
    text = re.sub(r"^```[\w-]*\s*|\s*```$", "", text).strip()
    tries = [text]
    fixed = re.sub(r",\s*([}\]])", r"\1", text)
    tries.append(fixed)
    opened = fixed.count("{") - fixed.count("}"), fixed.count("[") - fixed.count("]")
    if opened[0] > 0 or opened[1] > 0:
        tries.append(fixed + "]" * max(opened[1], 0) + "}" * max(opened[0], 0))
    for cand in tries:
        try:
            val = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if isinstance(val, dict):
            return val
    try:                                   # {'path': 'a.txt', 'force': True}
        val = ast.literal_eval(tries[-1])
        if isinstance(val, dict):
            return {str(k): v for k, v in val.items()}
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        pass
    return {"input": raw}


def _open_chat(base, payload, timeout):
    while True:
        req = urllib.request.Request(base.rstrip("/") + "/api/chat",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req, timeout=timeout), ""
        except urllib.error.HTTPError as exc:
            with exc:
                body = exc.read().decode("utf-8", "replace")
            try:
                body = json.loads(body).get("error", body)
            except (json.JSONDecodeError, AttributeError):
                pass
            if ("format" not in payload or exc.code not in (400, 422)
                    or not re.search(r"\b(?:format|json schema)\b", str(body), re.I)):
                return None, f"Ollama said: {body}"
            # Older Ollama accepts plain text but rejects an object in format.
            del payload["format"]


KEEP_ALIVE = "30m"        # how long Ollama keeps a model in the GPU after a request; set from config.json


# Extra Ollama options for every chat model, set by server.py: {"num_gpu": 99} keeps the whole model on the
# graphics card (all_on_gpu). Without it, a model that loads right after another one is split onto the CPU.
GPU_OPTIONS = {}


def chat_stream(base, model, messages, tools=None, think=False, ctx=16384, timeout=900, keep_alive=None,
                *, schema=None):
    payload = {"model": model, "messages": messages, "stream": True, "think": bool(think) and schema is None,
               "options": {"num_ctx": _fit(messages, tools, ctx), **GPU_OPTIONS}, "keep_alive": keep_alive or KEEP_ALIVE}
    if schema is not None:
        payload["format"] = schema
    # Test runs only: vary sampling so repeated benchmark runs are independent (unset = model defaults).
    if os.environ.get("JARVIS_SEED"):
        payload["options"]["seed"] = int(os.environ["JARVIS_SEED"])
    if os.environ.get("JARVIS_TEMP"):
        payload["options"]["temperature"] = float(os.environ["JARVIS_TEMP"])
    if tools:
        payload["tools"] = tools
    calls = []
    try:
        response, error = _open_chat(base, payload, timeout)
        if error:
            yield ("error", error)
            return
        with response as resp:
            for raw in resp:
                if not raw.strip():
                    continue
                try:
                    chunk = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    continue
                if "error" in chunk:
                    yield ("error", str(chunk["error"]))
                    return
                msg = chunk.get("message") or {}
                if msg.get("thinking"):
                    yield ("think", msg["thinking"])
                if msg.get("content"):
                    yield ("text", msg["content"])
                for call in msg.get("tool_calls") or []:
                    fn = call.get("function") or {}
                    args = fn.get("arguments")
                    if args is None:
                        args = {}
                    if isinstance(args, str):          # some models send a JSON string
                        args = rescue_json(args)
                    if fn.get("name"):
                        calls.append({"name": fn["name"], "arguments": args})
                if chunk.get("done"):
                    stats = {key: chunk.get(key) for key in (
                        "prompt_eval_count", "prompt_eval_cached_count", "prompt_eval_duration", "eval_count",
                        "eval_duration", "load_duration", "total_duration")}
                    LAST_STATS.clear()
                    LAST_STATS.update(stats)
                    log = os.environ.get("JARVIS_STATS_LOG")
                    if log:
                        try:
                            schema_json = json.dumps(tools or [], sort_keys=True, separators=(",", ":"))
                            record = {**stats, "model": model, "think": payload["think"],
                                      "num_ctx": payload["options"]["num_ctx"], "tools": len(tools or ()),
                                      "tool_schema_sha": hashlib.sha256(schema_json.encode("utf-8")).hexdigest()[:16]}
                            with open(log, "a", encoding="utf-8") as f:
                                f.write(json.dumps(record) + "\n")
                        except OSError:
                            pass
                    break
    except urllib.error.URLError as exc:
        yield ("error", f"Can't reach Ollama at {base} ({exc.reason}). "
                        "Is it running? Look for the llama icon near the clock.")
        return
    except (TimeoutError, ConnectionError) as exc:
        yield ("error", f"Ollama stopped answering ({exc}).")
        return
    if calls:
        yield ("tool_calls", calls)


def ask(base, model, prompt, system="", think=False, ctx=16384, *, schema=None, timeout=900):
    """One question, one complete answer. Raises RuntimeError on failure."""
    messages = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
    parts = []
    for kind, value in chat_stream(base, model, messages, think=think, ctx=ctx, schema=schema, timeout=timeout):
        if kind == "error":
            raise RuntimeError(value)
        if kind == "text":
            parts.append(value)
    return "".join(parts)


def _same_model(a, b):
    a, b = (a or "").removesuffix(":latest"), (b or "").removesuffix(":latest")
    return bool(a) and a == b


def _runner_alive():
    """True while one of Ollama's model runner processes is still running (Windows only; elsewhere False)."""
    if os.name != "nt":
        return False
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq llama-server.exe", "/NH"], capture_output=True,
                             text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "llama-server" in out.lower()


def make_room(base, model, wait=10.0, opener=None, sleep=None, alive=None):
    """Unloads every other model from the graphics card before `model` loads, and waits until they are gone.
    When Ollama swaps models itself, it measures free memory before the old model has let go of it, so the
    new one loads partly onto the processor at half speed and stays that way (22 Dec: shosho went from
    56 to 22 words-pieces a second after one question to the small model). Best effort: returns the names
    it unloaded, and [] when Ollama can't be reached."""
    import time
    opener = opener or urllib.request.urlopen
    sleep = sleep or time.sleep
    runner_alive = alive or _runner_alive
    def running():
        with opener(base.rstrip("/") + "/api/ps", timeout=5) as r:
            return [m.get("name") or m.get("model") or "" for m in json.loads(r.read()).get("models", [])]

    try:
        others = [name for name in running() if name and not _same_model(name, model)]
        for name in others:
            req = urllib.request.Request(base.rstrip("/") + "/api/generate",
                                         data=json.dumps({"model": name, "keep_alive": 0}).encode(),
                                         headers={"Content-Type": "application/json"})
            opener(req, timeout=10).close()
        waited = 0.0
        while others and waited < wait and any(n in others for n in running()):
            sleep(0.5)
            waited += 0.5
        # Ollama counts the old runner's memory as used until its process has exited (about 5 s after the
        # unload on this laptop), even though the card already shows the memory free.
        while others and waited < wait + 8 and runner_alive():
            sleep(0.5)
            waited += 0.5
        return others
    except (OSError, ValueError):
        return []

def tool(name, description, properties=None, required=None):
    """Builds one tool definition in the format Ollama expects."""
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {},
                       "required": required or []}}}
