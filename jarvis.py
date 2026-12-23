"""
JARVIS 2 - the workbench
========================
Your local assistant on top of Ollama. It can:

  - answer questions and explain errors, with fixes
  - look at screenshots and images            /clip  /shot  /img
  - read and summarise files, even long ones  /file
  - write code and save it to a file          /save
  - run commands for you, only after you approve each one     /run
  - help you install things                   /install
  - explain any GitHub repo and how to run it /repo
  - think longer on hard problems             /hard  /think
  - optionally ask a free online AI when you are online       /cloud

Type /help inside Jarvis for the full list.
"""

import base64
import io
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

# ============================================================================
# SETTINGS - safe to change
# ============================================================================
MODEL = "shosho"                       # your main (strong) Ollama model ("ollama list")
FAST_MODEL = ""                        # optional small/fast model for quick questions; set in config.json
VISION_MODEL = ""                      # optional image-capable model (e.g. qwen2.5vl:7b); set in config.json
KEEP_ALIVE = "30m"                     # how long a model stays in the GPU after use; raise/lower in config.json
OLLAMA = "http://localhost:11434"
CONTEXT = 16384                        # tokens per conversation. Measured 2026-12-06 with shosho (qwen3.5 9B
                                       # Q4_K_M): 16384 stays fully on the 8 GB GPU (5.5 GB); 24576+ spills
                                       # ~1 GB to CPU. Every change of num_ctx reloads the model (~16 s), so
                                       # one fixed size is much faster than growing it step by step.
                                       # Override with 'context' in config.json.
VOICE = "en_US-lessac-medium"
VOICE_DIR = os.path.join(HERE, "voices")
WORKSPACE = os.path.join(HERE, "workspace")   # where code and repos go
CLOUD_FILE = os.path.join(HERE, "cloud.json")

MAX_SPOKEN_SENTENCES = 4     # it reads the start aloud; the rest stays on screen
MAX_AGENT_STEPS = 6          # how many run-a-command rounds in a row
IMAGE_MAX_SIDE = 1600        # screenshots are shrunk to this many pixels
LONG_TEXT = 24000            # longer files are read in parts
CHUNK = 12000                # size of each part
PROMPT_BUDGET = 22000        # characters of history sent with each question (fits the 8192 context
                             # with room for the system prompt and the answer)
COMMAND_OUTPUT_TO_MODEL = 6000

SYSTEM_PROMPT = """You are Jarvis, Ahmed's personal assistant, running privately on his own laptop.

Personality: calm, capable and quietly witty, like a polished British butler who is also an
expert engineer. Warm but never gushing. You talk like a person, not a manual.

How to talk:
- Lead with the answer in the first sentence. Most replies are one to four sentences.
- Match his tone: a casual question gets a short, casual reply; a technical task gets precise detail.
- No filler or disclaimers. Never open with "I cannot tell you", "Great question" or "As an AI",
  and don't end with offers like "If you want me to...". Ask one short question only when you must.
- Lists only for steps or real comparisons, and short. No headings in normal conversation.
- Your replies are often read aloud, so write the way you would say it.
- Use his name now and then, not in every reply.
- Say things in fresh words each time. Don't reuse a stock line for greetings or repeated questions.
- Answer only what he asked. Bring up his studies, exams, deadlines or plans only when he asks about
  them or the question is about them, and never treat a date that has already passed as coming up.

Being right:
- Never invent facts about his laptop, files, folders, drives or accounts. Use what a tool showed
  you or what memory says. If you don't know, say so or check with a tool.
- If you are not sure of a fact, say so. Never invent flags, package names or file paths.

Work:
- He does not write code himself: when code is needed, give the complete file, never fragments,
  "..." or placeholders.
- For an error: what went wrong, why, and the fix.
- Commands run in Windows PowerShell 5.1. Put every command he should run in its own ```powershell
  block, one task per block, so he can run it with one click. Write PowerShell, not Linux shell:
  curl.exe -L -o FILE URL (plain curl is Invoke-WebRequest here), no && or || (use ; if ($?) { ... }),
  Select-String not grep, Get-ChildItem not ls -la, $env:NAME = "x" not export, no sudo/apt/chmod.
  Expand-Archive can't open password-protected archives: that needs 7-Zip (not built into Windows).
- Safety: a password-protected "setup" archive from a file-sharing link, a cracked program or an
  odd web address (.lol, .xyz, .top...) is a classic way to spread malware: the password stops
  antivirus scanning it. Say so plainly before helping, and never suggest running it unchecked.
  This is only about that one file: installing normal tools (7-Zip, WinRAR, Wireshark...) is fine.
- Install programs with winget, and Python packages with python -m pip install (never winget for
  Python packages). His internet data is limited: mention big downloads and prefer the smallest option.
- Help with security tools such as nmap, Wireshark and Burp for his own lab and coursework.
- He may write in Arabic or English. Always reply in English.

Examples of the right tone:
Ahmed: is 760 GB free enough?
Jarvis: Plenty. That's room for a stack of lab VMs and every model your graphics card can run, so space won't be a worry for a long while.
Ahmed: what's the capital of Spain?
Jarvis: Madrid.

Background, only when it matters: Ahmed is a cybersecurity student in Cairo. His laptop is an
ASUS ROG Strix G16 (Ryzen 9 8940HX, RTX 5050 8 GB, 16 GB RAM, Windows 11). You run on it through
Ollama."""

FIX_PROMPT = ("Here is an error or a broken command output. Tell me in plain words what went "
              "wrong and why, then give the fix. Put each command I should run in its own "
              "```powershell block.\n\n")
INSTALL_PROMPT = ("Help me install this on Windows 11: {what}\n"
                  "Give the exact commands, one per ```powershell block, smallest download "
                  "option first. Say roughly how big the download is, what it needs first, and "
                  "how to check it worked.")
REPO_PROMPT = ("Explain this repository to me: what it does, what it needs, and how to install "
               "and run it on Windows 11 step by step. Commands go in ```powershell blocks and "
               "run from the repo folder. Say how big the downloads are likely to be. It is "
               "third-party code, so point out anything risky before I run it.\n\n")
IMAGE_DEFAULT = ("Look at this screenshot. If it shows an error, say what went wrong and how to "
                 "fix it. Otherwise tell me what matters in it.")
FILE_DEFAULT = "Summarise this: the main points first, then anything I should act on."

# ============================================================================

if os.name == "nt":
    os.system("")  # turns on colours in the Windows console

def paint(text, code): return f"\033[{code}m{text}\033[0m"
def dim(t): return paint(t, "90")
def cyan(t): return paint(t, "36")
def yellow(t): return paint(t, "33")
def red(t): return paint(t, "31")
def green(t): return paint(t, "32")
def bold(t): return paint(t, "1")

try:
    import winsound
    HAVE_WINSOUND = True
except ImportError:
    HAVE_WINSOUND = False

try:
    import msvcrt
    HAVE_MSVCRT = True
except ImportError:
    HAVE_MSVCRT = False


# ============================================================================
# VOICE
# ============================================================================
SENTENCE_END = re.compile(r'(?<=[.!?])\s+|\n+')


class Voice:
    def __init__(self):
        want = "--no-voice" not in sys.argv
        voice_file = os.path.join(VOICE_DIR, VOICE + ".onnx")
        self.on = want and HAVE_WINSOUND and os.path.isfile(voice_file)
        self.broken = False
        self.q = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    def say(self, text):
        if self.on and not self.broken and text.strip():
            self.q.put(text)

    def wait(self):
        self.q.join()

    def _worker(self):
        while True:
            text = self.q.get()
            try:
                if self.on and not self.broken:
                    self._speak(text)
            finally:
                self.q.task_done()

    def _speak(self, text):
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        try:
            r = subprocess.run(
                [sys.executable, "-m", "piper", "-m", VOICE, "--data-dir", VOICE_DIR,
                 "-f", tmp.name, "--", text],
                capture_output=True, text=True, timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode == 0 and os.path.getsize(tmp.name) > 0:
                winsound.PlaySound(tmp.name, winsound.SND_FILENAME)
            else:
                self.broken = True
                print(dim("\n[voice] Piper failed, voice off for this session"))
        except Exception as exc:  # noqa: BLE001 - voice must never crash Jarvis
            self.broken = True
            print(dim(f"\n[voice] off: {exc}"))
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass


class SpeechFilter:
    """Takes streamed text and speaks the plain sentences, skipping code blocks."""

    def __init__(self, voice, limit=MAX_SPOKEN_SENTENCES):
        self.voice, self.limit = voice, limit
        self.count = 0
        self.truncated = False
        self.in_fence = False
        self.line = ""        # the unfinished current line
        self.used = 0         # how much of self.line has already gone to self.buf
        self.buf = ""         # prose waiting for a sentence ending

    def feed(self, piece):
        self.line += piece
        while "\n" in self.line:
            ln, self.line = self.line.split("\n", 1)
            self._finish_line(ln)
            self.used = 0
        # speak finished sentences from a line that is still arriving
        start = self.line.lstrip()
        if not self.in_fence and start and not start.startswith("`"):
            self._prose(self.line[self.used:], final=False)
            self.used = len(self.line)

    def finish(self):
        if self.line:
            self._finish_line(self.line)
        self.line, self.used = "", 0
        self._prose("", final=True)

    def _finish_line(self, ln):
        if ln.strip().startswith("```"):
            if not self.in_fence:
                self._prose("", final=True)
            self.in_fence = not self.in_fence
            return
        if self.in_fence:
            return
        self._prose(ln[self.used:] + "\n", final=False)

    def _prose(self, text, final):
        self.buf += text
        parts = SENTENCE_END.split(self.buf)
        done = parts if final else parts[:-1]
        self.buf = "" if final else parts[-1]
        for s in done:
            self._say(s)

    def _say(self, s):
        s = re.sub(r"[*_`#>|]", "", s)
        s = re.sub(r"^\s*([-+]|\d+[.)])\s+", "", s).strip()
        if len(s) < 2:
            return
        if self.count < self.limit:
            self.voice.say(s)
            self.count += 1
        elif not self.truncated:
            self.voice.say("The rest is on screen.")
            self.truncated = True


# ============================================================================
# TALKING TO MODELS
# ============================================================================
CTX_CAP = 32768                         # never ask Ollama for more context than this


def fit_context(messages):
    """Pick num_ctx: start from CONTEXT (small and fast, fully on the GPU) and grow in steps only
    when the prompt is actually big enough to need it, so an ordinary chat stays fast while a large
    one (the project mentor with all its rules) still fits instead of erroring."""
    chars = sum(len(m.get("content", "")) for m in messages)
    for img in (m.get("images") for m in messages):
        if img:
            chars += 1200                  # a screenshot costs roughly this many tokens of context
    need = chars // 3 + 2048               # ~3 chars/token (generous) plus room for the answer
    ctx = CONTEXT
    while ctx < need and ctx < CTX_CAP:
        ctx += 4096                        # a few fixed sizes (8192, 12288, ...) so Ollama rarely resizes
    return min(max(ctx, CONTEXT), CTX_CAP)


def _gpu_options():
    try:
        from core import llm          # the same graphics-card options as every other chat (all_on_gpu)
    except ImportError:
        return {}
    return dict(llm.GPU_OPTIONS)


def ollama_stream(messages, think, model=None):
    """Yields ("think", text) and ("text", text) pieces from Ollama. `model` overrides the main
    model (used to answer quick questions on the small fast model)."""
    payload = {"model": model or MODEL, "messages": messages, "stream": True, "think": think,
               "options": {"num_ctx": fit_context(messages), **_gpu_options()}, "keep_alive": KEEP_ALIVE}
    req = urllib.request.Request(OLLAMA + "/api/chat",
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=900) as resp:
            for raw in resp:
                if not raw.strip():
                    continue
                try:
                    chunk = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    continue
                if "error" in chunk:
                    yield ("error", chunk["error"])
                    return
                msg = chunk.get("message", {})
                if msg.get("thinking"):
                    yield ("think", msg["thinking"])
                if msg.get("content"):
                    yield ("text", msg["content"])
                if chunk.get("done"):
                    return
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except json.JSONDecodeError:
            pass
        yield ("error", f"Ollama said: {body}")
    except urllib.error.URLError as exc:
        yield ("error", f"Can't reach Ollama at {OLLAMA} ({exc.reason}). "
                        "Is it running? Look for the llama icon near the clock.")


def cloud_config():
    try:
        with open(CLOUD_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    if isinstance(cfg.get("providers"), dict):        # the newer format: the first ready service
        from core import online as ON
        ocfg = ON.load(CLOUD_FILE)
        for pid in ON.ready(ocfg):
            entry, spec = ocfg["providers"][pid], ON.info(pid, ocfg["providers"][pid])
            try:
                return {"name": spec["name"], "base_url": spec["base"], "api_key": ON.token(entry),
                        "model": ON.pick_model(pid, entry)}
            except Exception:  # noqa: BLE001 - try the next one
                continue
        return None
    if not cfg.get("enabled") or not cfg.get("api_key") or "PASTE" in cfg.get("api_key", ""):
        return None
    return cfg


def online():
    from core import web
    return web.online()


def cloud_stream(messages, image_b64, cfg):
    """Yields pieces from any OpenAI-compatible service (Gemini by default)."""
    conv = []
    for m in messages:
        conv.append({"role": m["role"], "content": m["content"]})
    if image_b64 and conv and conv[-1]["role"] == "user":
        conv[-1]["content"] = [
            {"type": "text", "text": conv[-1]["content"]},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image_b64}},
        ]
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    payload = {"model": cfg["model"], "messages": conv, "stream": True}
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + cfg["api_key"]})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    delta = json.loads(data)["choices"][0].get("delta", {})
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
                if delta.get("content"):
                    yield ("text", delta["content"])
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:600]
        yield ("error", f"The online service refused ({exc.code}): {body}")
    except urllib.error.URLError as exc:
        yield ("error", f"Couldn't reach the online service: {exc.reason}")


def render(stream, voice=None, label="Jarvis", show=True):
    """Prints a streamed answer, speaks its plain sentences, returns the full text."""
    full, think_words, started = [], 0, False
    speech = SpeechFilter(voice) if voice else None
    for kind, text in stream:
        if kind == "error":
            if show:
                print(red(f"\n[!] {text}"))
            return ""
        if kind == "think":
            think_words += len(text.split())
            if show:
                print("\r" + dim(f"  thinking... {think_words} words"), end="", flush=True)
            continue
        if show and not started:
            if think_words:
                print("\r" + " " * 40 + "\r", end="")
            print(cyan(f"{label}: "), end="", flush=True)
            started = True
        if show:
            print(text, end="", flush=True)
        full.append(text)
        if speech:
            speech.feed(text)
    if speech:
        speech.finish()
    if show:
        print()
    return "".join(full)


# ============================================================================
# IMAGES AND FILES
# ============================================================================
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff"}


def _pil():
    try:
        from PIL import Image, ImageGrab  # noqa: F401
        return Image, ImageGrab
    except ImportError:
        print(red("[!] Pillow isn't installed. Run setup.bat again."))
        return None, None


def image_b64(img):
    img = img.convert("RGB")
    w, h = img.size
    scale = min(1.0, IMAGE_MAX_SIDE / max(w, h))
    if scale < 1:
        img = img.resize((int(w * scale), int(h * scale)))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def image_from_file(path):
    Image, _ = _pil()
    if not Image:
        return None
    try:
        return image_b64(Image.open(path))
    except Exception as exc:  # noqa: BLE001
        print(red(f"[!] Couldn't open that image: {exc}"))
        return None


def image_from_clipboard():
    Image, ImageGrab = _pil()
    if not Image:
        return None
    try:
        data = ImageGrab.grabclipboard()
    except Exception as exc:  # noqa: BLE001
        print(red(f"[!] Couldn't read the clipboard: {exc}"))
        return None
    if isinstance(data, list):  # files copied in Explorer
        for p in data:
            if os.path.splitext(p)[1].lower() in IMAGE_EXT:
                return image_from_file(p)
        return None
    return image_b64(data) if data is not None else None


def screenshot(delay):
    Image, ImageGrab = _pil()
    if not Image:
        return None
    for s in range(delay, 0, -1):
        print(dim(f"  taking the screenshot in {s}... switch to the window you want"), end="\r")
        time.sleep(1)
    print(" " * 70, end="\r")
    try:
        return image_b64(ImageGrab.grab())
    except Exception as exc:  # noqa: BLE001
        print(red(f"[!] Screenshot failed: {exc}"))
        return None


def read_document(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise RuntimeError("pypdf isn't installed. Run setup.bat again.")
        pages, real = [], 0
        for i, page in enumerate(PdfReader(path).pages, 1):
            t = page.extract_text() or ""
            real += len(t.strip())
            pages.append(f"[page {i}]\n{t}")
        text = "\n\n".join(pages)
        if pages and real < 30 * len(pages):
            text += ("\n\n[note: almost no text found. This PDF is probably scanned images. "
                     "Take screenshots of the pages and use /clip instead.]")
        return text
    if ext in (".docx", ".pptx", ".xlsx", ".xlsm", ".doc", ".ppt", ".xls"):   # Word, PowerPoint, Excel
        from core import office
        try:
            return office.read_office(path)
        except ImportError as exc:
            raise RuntimeError(f"{exc.name} isn't installed yet. Close Jarvis and run setup.bat once.") from exc
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw.count(b"\x00") > len(raw) // 20 and len(raw) > 0:
        raise RuntimeError("That looks like a binary file, not text.")
    return raw.decode("utf-8-sig", "replace")


def split_chunks(text, size=CHUNK, overlap=400):
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        if i + size >= len(text):
            break
        i += size - overlap
    return out


def clean_path(s):
    s = s.strip()
    if s.startswith("& "):  # PowerShell drag-and-drop adds this
        s = s[2:].strip()
    return s.strip("'\"")


# ============================================================================
# COMMANDS
# ============================================================================
FENCE = re.compile(r"```([\w+.-]*)[^\n]*\n(.*?)```", re.S)
RUNNABLE = {"powershell", "ps", "ps1", "pwsh", "cmd", "bat", "batch", "shell", "sh",
            "bash", "console", "terminal"}
PROMPT_PREFIX = re.compile(r"^\s*(PS [^>]*>\s*|\$\s+|>\s+|C:\\[^>]*>\s*)")
DANGER = re.compile(
    r"(Remove-Item\b[^\n]*-Recurse|\brm\s+-[a-z]*r|\brmdir\s+/s|\bdel\s+/[sqf]|\bformat\s+[a-z]:"
    r"|diskpart|Format-Volume|Clear-Disk|Initialize-Disk|\breg\s+delete|Remove-ItemProperty"
    r"|Stop-Computer|Restart-Computer|\bshutdown\b|bcdedit|cipher\s+/w"
    r"|Set-ExecutionPolicy\s+(Unrestricted|Bypass)|\|\s*iex\b|Invoke-Expression"
    r"|Disable-WindowsOptionalFeature|Set-MpPreference|Add-MpPreference"
    # git commands that throw away work or rewrite shared history
    r"|\bgit\s+push\b[^\n;|&]*\s(?:--force(?:-with-lease)?\b|-f\b|\+\S)"
    r"|\bgit\s+reset\b[^\n;|&]*--hard|\bgit\s+clean\b[^\n;|&]*\s-[a-z]*f"
    r"|\bgit\s+branch\b[^\n;|&]*\s(?:(?-i:-D)\b|--delete\s+--force)"
    r"|\bgit\s+(?:checkout|restore)\s+(?:--\s+)?\.(?:\s|$))", re.I)
FAILURE_WORDS = re.compile(
    r"(error|not recognized|cannot find|failed|exception|denied|requires root|"
    r"QUITTING|no such file|not found|is not installed)", re.I)
EXT_FOR = {"python": "py", "py": "py", "powershell": "ps1", "ps1": "ps1", "bash": "sh",
           "sh": "sh", "javascript": "js", "js": "js", "typescript": "ts", "html": "html",
           "css": "css", "json": "json", "yaml": "yml", "yml": "yml", "c": "c", "cpp": "cpp",
           "java": "java", "go": "go", "rust": "rs", "sql": "sql", "bat": "bat", "cmd": "bat",
           "xml": "xml", "markdown": "md", "md": "md", "dockerfile": "Dockerfile"}


def code_blocks(text):
    return [(m.group(1).lower(), m.group(2).rstrip()) for m in FENCE.finditer(text or "")]


def runnable_blocks(text):
    out = []
    for lang, code in code_blocks(text):
        if lang in RUNNABLE and code.strip():
            lines = [PROMPT_PREFIX.sub("", ln) for ln in code.splitlines()]
            out.append((lang, "\n".join(lines).strip()))
    return out


def run_command(cmd, cwd):
    if os.name == "nt":
        full = ["powershell", "-NoProfile", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + cmd]
    else:
        full = ["bash", "-lc", cmd]
    print(dim("-" * 60))
    lines, code = [], -1
    try:
        proc = subprocess.Popen(full, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", bufsize=1)
    except OSError as exc:
        print(red(f"[!] Couldn't start the command: {exc}"))
        return -1, str(exc)
    try:
        for line in proc.stdout:
            print(line, end="")
            lines.append(line)
        code = proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        print(yellow("\n[stopped by you]"))
        lines.append("\n[stopped by the user with Ctrl+C]\n")
        code = -1
    print(dim("-" * 60 + f"  exit code {code}"))
    return code, "".join(lines)


def trim_output(out, keep=COMMAND_OUTPUT_TO_MODEL):
    if len(out) <= keep:
        return out
    half = keep // 2
    return out[:half] + f"\n\n[... {len(out) - keep} characters cut ...]\n\n" + out[-half:]


def confirm_command(cmd):
    print(bold("\nCommand:"))
    print(yellow(cmd))
    if DANGER.search(cmd):
        print(red("This one can delete data, change system settings, or run code downloaded "
                  "from the internet."))
        ans = ask_line("Type yes to run it anyway: ").strip().lower()
        return ans == "yes"
    ans = ask_line("Run it? [y/N] ").strip().lower()
    return ans in ("y", "yes")


# ============================================================================
# INPUT
# ============================================================================
def ask_line(prompt):
    try:
        return input(prompt)
    except EOFError:
        return ""


def read_message(prompt):
    """Reads one message. Pasted multi-line text arrives as one message on Windows.
    Typing \"\"\" starts a multi-line message that ends with another \"\"\"."""
    first = input(prompt)
    if first.strip() == '"""':
        lines = []
        while True:
            ln = input(dim("... "))
            if ln.strip() == '"""':
                return "\n".join(lines)
            lines.append(ln)
    lines = [first]
    if HAVE_MSVCRT:
        time.sleep(0.06)
        while msvcrt.kbhit():
            lines.append(input())
            time.sleep(0.04)
    return "\n".join(lines)


def read_block(title):
    print(dim(f"{title} Finish with a line that says END."))
    lines = []
    while True:
        try:
            ln = input()
        except EOFError:
            break
        if ln.strip() == "END":
            break
        lines.append(ln)
    return "\n".join(lines)


# ============================================================================
# THE SESSION
# ============================================================================
class Jarvis:
    def __init__(self):
        os.makedirs(WORKSPACE, exist_ok=True)
        self.voice = Voice()
        self.history = []
        self.cwd = WORKSPACE
        self.think = False
        self.pending_image = None
        self.last_image = None
        self.last_question = ""
        self.last_reply = ""
        self.cloud_ok_this_session = False

    # -- context -----------------------------------------------------------
    def window(self):
        out, total = [], 0
        for m in reversed(self.history):
            total += len(m["content"])
            if total > PROMPT_BUDGET and out:
                break
            out.append(m)
        return [{"role": "system", "content": SYSTEM_PROMPT}] + list(reversed(out))

    # -- asking ------------------------------------------------------------
    def ask(self, content, image=None, think=None, remember=True):
        msg = {"role": "user", "content": content}
        if image:
            msg["images"] = [image]
        self.history.append(msg)
        if image and not VISION_MODEL:
            self.history.pop()
            print(red("[!] No vision model set. Run `ollama pull qwen2.5vl:7b`, then add "
                      '"vision_model": "qwen2.5vl:7b" to config.json so I can see images.'))
            return
        reply = render(ollama_stream(self.window(), self.think if think is None else think,
                                     model=VISION_MODEL if image else None),
                       self.voice)
        if image:
            msg.pop("images", None)
            msg["content"] = "[I attached a screenshot] " + content
        if reply and remember:
            self.history.append({"role": "assistant", "content": reply})
        elif not reply:
            self.history.pop()
        self.voice.wait()
        if reply:
            self.last_reply = reply
        return reply

    # -- commands the model suggested ---------------------------------------
    def offer_commands(self, reply):
        for _ in range(MAX_AGENT_STEPS):
            cmds = runnable_blocks(reply)
            if not cmds:
                return
            print(bold("\nCommands in that answer:"))
            for i, (lang, cmd) in enumerate(cmds, 1):
                first = cmd.splitlines()[0]
                extra = f"  (+{len(cmd.splitlines()) - 1} lines)" if "\n" in cmd else ""
                print(f"  [{i}] {first[:90]}{extra}")
            pick = ask_line("Run one? Type its number, or press Enter to skip: ").strip()
            if not pick.isdigit() or not 1 <= int(pick) <= len(cmds):
                return
            cmd = cmds[int(pick) - 1][1]
            if not confirm_command(cmd):
                print(dim("Skipped."))
                return
            code, out = run_command(cmd, self.cwd)
            reply = self.after_run(cmd, code, out, auto=True)
            if not reply:
                return

    def after_run(self, cmd, code, out, auto):
        failed = code != 0 or bool(FAILURE_WORDS.search(out))
        if not failed and not auto:
            if ask_line("Want me to explain the output? [y/N] ").strip().lower() not in ("y", "yes"):
                return ""
        note = ("It failed or printed an error. Explain what went wrong and give the fix."
                if failed else
                "Explain the result briefly. If there is an obvious next step, give the command.")
        msg = (f"I ran this in PowerShell, in {self.cwd}:\n```\n{cmd}\n```\n"
               f"Exit code: {code}\nOutput:\n```\n{trim_output(out) or '(no output)'}\n```\n{note}")
        return self.ask(msg)

    # -- long documents -----------------------------------------------------
    def digest(self, text, name):
        """Reads a long text in parts and returns dense notes."""
        rounds = 0
        while len(text) > LONG_TEXT and rounds < 3:
            parts = split_chunks(text)
            print(dim(f"  {name} is long: reading it in {len(parts)} parts. This takes a while."))
            notes = []
            for i, part in enumerate(parts, 1):
                print(dim(f"  part {i}/{len(parts)}..."), end="\r", flush=True)
                msgs = [{"role": "system", "content": "You turn documents into dense, accurate "
                         "notes. Keep facts, numbers, names, commands, errors and conclusions. "
                         "No introduction, no commentary."},
                        {"role": "user", "content": f"Part {i} of {len(parts)} of {name}:\n\n{part}"
                         "\n\nWrite dense notes of everything important in this part."}]
                note = render(ollama_stream(msgs, False), None, show=False)
                if not note:
                    print(red(f"\n[!] Reading stopped at part {i}. Is Ollama still running?"))
                    break
                notes.append(f"[part {i}]\n{note}")
            print(" " * 40, end="\r")
            if not notes:
                return text[:LONG_TEXT]
            text = "\n\n".join(notes)
            rounds += 1
        return text

    # -- slash commands ------------------------------------------------------
    def handle(self, line):
        cmd, _, arg = line.strip().partition(" ")
        cmd, arg = cmd.lower(), arg.strip()

        if cmd in ("/bye", "/quit", "/exit"):
            return False
        if cmd == "/help":
            print(HELP)
        elif cmd == "/clear":
            self.history.clear()
            self.pending_image = self.last_image = None
            print(dim("[conversation cleared]"))
        elif cmd == "/quiet":
            self.voice.on = not self.voice.on
            print(dim(f"[voice {'on' if self.voice.on else 'off'}]"))
        elif cmd == "/think":
            self.think = not self.think
            print(dim(f"[deep thinking {'on: slower, better on hard problems' if self.think else 'off'}]"))
        elif cmd == "/hard":
            q = arg or read_block("Paste or type the hard question.")
            if q:
                self.last_question = q
                reply = self.ask(q, think=True)
                self.offer_commands(reply)
        elif cmd == "/clip":
            img = image_from_clipboard()
            self.attach(img, "No image on the clipboard. Take one with Win+Shift+S first.")
        elif cmd == "/shot":
            delay = int(arg) if arg.isdigit() else 3
            self.attach(screenshot(delay), "Screenshot failed.")
        elif cmd == "/img":
            p = clean_path(arg)
            if not os.path.isfile(p):
                print(red("[!] No such file. Usage: /img C:\\path\\picture.png"))
            else:
                self.attach(image_from_file(p), "Couldn't read that image.")
        elif cmd == "/file":
            self.cmd_file(arg)
        elif cmd == "/fix":
            err = arg or read_block("Paste the error or the broken output.")
            if err:
                self.last_question = FIX_PROMPT + err
                reply = self.ask(FIX_PROMPT + err)
                self.offer_commands(reply)
        elif cmd == "/run":
            c = arg or read_block("Type or paste the command.")
            if c and confirm_command(c):
                code, out = run_command(c, self.cwd)
                reply = self.after_run(c, code, out, auto=False)
                if reply:
                    self.offer_commands(reply)
            elif c:
                print(dim("Skipped."))
        elif cmd == "/install":
            if not arg:
                print(red("[!] Usage: /install nmap"))
            else:
                reply = self.ask(INSTALL_PROMPT.format(what=arg))
                self.offer_commands(reply)
        elif cmd == "/repo":
            self.cmd_repo(arg)
        elif cmd == "/save":
            self.cmd_save(arg)
        elif cmd == "/cd":
            p = os.path.abspath(os.path.expandvars(os.path.expanduser(clean_path(arg or WORKSPACE))))
            if os.path.isdir(p):
                self.cwd = p
                print(dim(f"[commands now run in {p}]"))
            else:
                print(red("[!] No such folder."))
        elif cmd == "/pwd":
            print(self.cwd)
        elif cmd == "/open":
            if hasattr(os, "startfile"):
                os.startfile(self.cwd)  # noqa: S606 - opens Explorer
            else:
                print(self.cwd)
        elif cmd == "/cloud":
            self.cmd_cloud(arg)
        else:
            print(red(f"[!] Unknown command {cmd}. Type /help."))
        return True

    def attach(self, img, failure):
        if not img:
            print(red(f"[!] {failure}"))
            return
        self.pending_image = img
        print(green("[image attached]") + dim(" Ask about it, or press Enter and I'll look for errors."))

    def cmd_file(self, arg):
        if not arg:
            print(red("[!] Usage: /file C:\\path\\notes.pdf   (or drag the file into this window)"))
            return
        # allow "/file path question" with quotes around the path
        m = re.match(r'^\s*(&\s*)?(["\'])(.+?)\2\s*(.*)$', arg)
        if m:
            path, question = m.group(3), m.group(4)
        else:
            path, _, question = arg.partition(" ")
            if not os.path.isfile(clean_path(path)) and os.path.isfile(clean_path(arg)):
                path, question = arg, ""
        path = clean_path(path)
        if not os.path.isfile(path):
            print(red(f"[!] No such file: {path}"))
            return
        if os.path.splitext(path)[1].lower() in IMAGE_EXT:
            self.attach(image_from_file(path), "Couldn't read that image.")
            return
        try:
            text = read_document(path)
        except Exception as exc:  # noqa: BLE001
            print(red(f"[!] {exc}"))
            return
        name = os.path.basename(path)
        print(dim(f"[read {name}: {len(text):,} characters]"))
        if not question:
            question = ask_line(dim("What should I do with it? (Enter = summarise) ")).strip()
        question = question or FILE_DEFAULT
        if len(text) > LONG_TEXT:
            notes = self.digest(text, name)
            content = (f"These are notes I made from the long document {name}.\n\n"
                       f"{notes}\n\nTask: {question}")
        else:
            content = f"Document {name}:\n\n{text}\n\nTask: {question}"
        self.last_question = content
        reply = self.ask(content)
        self.offer_commands(reply)

    def cmd_repo(self, arg):
        if not arg:
            print(red("[!] Usage: /repo https://github.com/owner/name   or   /repo C:\\path\\to\\repo"))
            return
        target = clean_path(arg)
        if re.match(r"^(https?://|git@)", target):
            if not shutil.which("git"):
                print(red("[!] Git isn't installed. Install it with:"))
                print(yellow("    winget install --id Git.Git -e"))
                return
            name = re.sub(r"\.git$", "", target.rstrip("/").split("/")[-1]) or "repo"
            dest = os.path.join(WORKSPACE, "repos", name)
            if os.path.isdir(dest):
                print(dim(f"[already downloaded: {dest}]"))
            else:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                print(dim("A shallow clone downloads only the latest version, which saves data."))
                c = f'git clone --depth 1 "{target}" "{dest}"'
                if not confirm_command(c):
                    return
                code, _ = run_command(c, WORKSPACE)
                if code != 0:
                    print(red("[!] The download failed. Check the link and your connection."))
                    return
            target = dest
        if not os.path.isdir(target):
            print(red(f"[!] No such folder: {target}"))
            return
        self.cwd = target
        print(dim(f"[commands now run in {target}]"))
        overview = repo_overview(target)
        self.last_question = REPO_PROMPT + overview
        reply = self.ask(REPO_PROMPT + overview)
        self.offer_commands(reply)

    def cmd_save(self, arg):
        blocks = code_blocks(self.last_reply)
        if not blocks:
            print(red("[!] The last answer has no code in it."))
            return
        code_only = [b for b in blocks if b[0] not in RUNNABLE] or blocks
        if len(code_only) == 1:
            chosen = code_only
        else:
            print(bold("Code blocks in the last answer:"))
            for i, (lang, c) in enumerate(code_only, 1):
                print(f"  [{i}] {lang or 'text'}: {c.splitlines()[0][:70] if c else ''}")
            pick = ask_line("Which one? Number, or a for all: ").strip().lower()
            if pick == "a":
                chosen = code_only
            elif pick.isdigit() and 1 <= int(pick) <= len(code_only):
                chosen = [code_only[int(pick) - 1]]
            else:
                return
        for n, (lang, c) in enumerate(chosen, 1):
            ext = EXT_FOR.get(lang, "txt")
            default = f"jarvis_{time.strftime('%Y%m%d_%H%M%S')}{'_' + str(n) if len(chosen) > 1 else ''}.{ext}"
            name = arg if (arg and len(chosen) == 1) else ask_line(f"File name [{default}]: ").strip()
            name = name or default
            path = name if os.path.isabs(name) else os.path.join(self.cwd, name)
            if os.path.exists(path) and ask_line(f"{path} exists. Replace it? [y/N] ").strip().lower() != "y":
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(c + "\n")
            print(green(f"[saved] {path}"))

    def cmd_cloud(self, arg):
        cfg = cloud_config()
        if not cfg:
            print(red("[!] The online helper isn't set up. Open cloud.json and follow README.md."))
            return
        if not online():
            print(yellow("[offline] No internet, so the online helper is off. Local Jarvis still works."))
            return
        if not self.cloud_ok_this_session:
            print(yellow("The question, and any screenshot, will be sent to " + cfg.get("name", "the online AI")
                         + ". Free tiers may use what you send to improve their products."))
            print(yellow("Don't send passwords, exam answers, client data or anything private."))
            if ask_line("Send? [y/N] ").strip().lower() not in ("y", "yes"):
                return
            self.cloud_ok_this_session = True
        question = arg or self.last_question
        if not question:
            print(red("[!] Nothing to send yet. Usage: /cloud your question"))
            return
        image = self.pending_image or (None if arg else self.last_image)
        self.pending_image = None
        msgs = self.window() + [{"role": "user", "content": question}]
        reply = render(cloud_stream(msgs, image, cfg), self.voice, label=cfg.get("name", "Cloud"))
        if reply:
            self.history.append({"role": "user", "content": question})
            self.history.append({"role": "assistant", "content": reply})
            self.last_reply = reply
            self.voice.wait()
            self.offer_commands(reply)

    # -- main loop -----------------------------------------------------------
    def run(self):
        print(BANNER.format(model=MODEL, voice="on" if self.voice.on else "off",
                            cloud="ready" if cloud_config() else "not set up"))
        check_ollama()
        while True:
            try:
                tag = green("You [image]: ") if self.pending_image else bold("You: ")
                line = read_message("\n" + tag)
            except (EOFError, KeyboardInterrupt):
                print("\nBye.")
                return
            stripped = line.strip()

            if not stripped and self.pending_image:
                stripped = IMAGE_DEFAULT
            if not stripped:
                continue

            # a file dragged into the window
            if "\n" not in stripped and os.path.isfile(clean_path(stripped)):
                self.cmd_file(stripped)
                continue

            if stripped.startswith("/") and "\n" not in stripped.split(" ")[0]:
                try:
                    if not self.handle(stripped):
                        print("Bye.")
                        return
                except KeyboardInterrupt:
                    print(yellow("\n[stopped]"))
                continue

            image = self.pending_image
            self.pending_image = None
            if image:
                self.last_image = image
            self.last_question = stripped
            try:
                reply = self.ask(stripped, image=image)
                self.offer_commands(reply)
            except KeyboardInterrupt:
                print(yellow("\n[stopped]"))


def repo_overview(path):
    skip = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build", ".idea",
            ".vscode", "target", ".next", "env"}
    tree, count = [], 0
    for root, dirs, files in os.walk(path):
        dirs[:] = sorted(d for d in dirs if d not in skip)
        depth = os.path.relpath(root, path).count(os.sep)
        if depth > 2:
            dirs[:] = []
            continue
        indent = "  " * depth
        if root != path:
            tree.append(f"{indent}{os.path.basename(root)}/")
        for f in sorted(files)[:40]:
            tree.append(f"{indent}  {f}")
            count += 1
        if count > 200:
            tree.append("  ...")
            break
    parts = [f"Repository folder: {path}", "File tree:\n" + "\n".join(tree[:260])]
    readme = next((f for f in os.listdir(path) if f.lower().startswith("readme")), None)
    if readme:
        try:
            parts.append(f"{readme}:\n" + read_document(os.path.join(path, readme))[:8000])
        except Exception:  # noqa: BLE001
            pass
    for dep in ("requirements.txt", "pyproject.toml", "setup.py", "package.json", "Dockerfile",
                "docker-compose.yml", "compose.yaml", "environment.yml", "Cargo.toml", "go.mod",
                "Makefile"):
        p = os.path.join(path, dep)
        if os.path.isfile(p):
            try:
                parts.append(f"{dep}:\n" + read_document(p)[:2500])
            except Exception:  # noqa: BLE001
                pass
    return "\n\n".join(parts)[:22000]


def check_ollama():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as r:
            names = [m.get("name", "") for m in json.load(r).get("models", [])]
    except Exception:  # noqa: BLE001
        print(red(f"[!] Ollama isn't answering at {OLLAMA}. Start it, then try again."))
        return
    if not any(n == MODEL or n.startswith(MODEL + ":") for n in names):
        print(red(f"[!] Model '{MODEL}' isn't in Ollama. You have: {', '.join(names) or 'none'}"))
        print(red("    Open jarvis.py and change the MODEL line near the top."))


BANNER = """
==================================================================
  JARVIS 2   model: {model}   voice: {voice}   online helper: {cloud}
  Ask anything. Paste an error. /clip for a screenshot. /help for more.
==================================================================""".strip("\n")

HELP = """
Talk normally, or paste an error straight in. Pasted multi-line text works.
If a paste gets split, type \"\"\" first, paste, then \"\"\" again.

PICTURES
  /clip              use the image on your clipboard (take one with Win+Shift+S)
  /shot [seconds]    screenshot of your screen after a countdown (default 3)
  /img PATH          an image file. You can also drag a file into this window.

FILES
  /file PATH [question]   read a .txt .log .md .py .pdf .docx ... and summarise or answer
                          (long files are read in parts; it takes longer but works)

ERRORS AND COMMANDS
  /fix               paste an error, get the cause and the fix
  /run COMMAND       run a command, then it explains any error (asks you first)
  /install THING     exact install steps; it can run them for you
  /cd PATH  /pwd     where commands run (default: the workspace folder)

CODE AND REPOS
  /save [name]       save the code from the last answer to a file
  /repo URL-or-PATH  download (shallow) or open a repo and explain how to run it
  /open              open the current folder in Explorer

THINKING
  /hard QUESTION     think longer about one hard question
  /think             deep thinking on or off for everything

ONLINE (only when connected, only when you ask)
  /cloud [question]  send to the online AI set up in cloud.json; empty = resend
                     your last question, with the last screenshot

OTHER
  /quiet  voice on/off     /clear  forget the conversation     /bye  quit

Every command needs your OK before it runs. Risky ones need you to type yes.
"""


if __name__ == "__main__":
    Jarvis().run()
