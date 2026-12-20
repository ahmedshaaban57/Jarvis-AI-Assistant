"""
Jarvis installer. setup.bat finds a real Python and runs this file with it.

It does every setup step, explains what it is doing in plain words, and saves everything to
setup-log.txt, so if something goes wrong the log shows exactly where.
Safe to run again: it only does what is missing.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "setup-log.txt")
VENV_PY = os.path.join(HERE, "venv", "Scripts" if os.name == "nt" else "bin",
                       "python.exe" if os.name == "nt" else "python")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OLLAMA_URL = "http://127.0.0.1:11434"
problems, warnings = [], []

open(LOG, "w", encoding="utf-8").close()


def say(text=""):
    print(text, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def run(cmd, **kw):
    """Runs a command, shows and logs its output, returns the exit code."""
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("$ " + " ".join(cmd) + "\n")
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace", cwd=HERE, **kw)
    except OSError as exc:
        say(f"      couldn't start it: {exc}")
        return -1
    for line in p.stdout:
        print("      " + line.rstrip(), flush=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line)
    return p.wait()


def ollama_get(path, timeout=4):
    with urllib.request.urlopen(OLLAMA_URL + path, timeout=timeout) as r:
        return json.load(r)


def find_ollama():
    exe = shutil.which("ollama")
    if exe:
        return exe
    guess = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return guess if os.path.isfile(guess) else None


def set_model(name):
    path = os.path.join(HERE, "config.json")
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, json.JSONDecodeError):
        cfg = {}
    cfg["model"] = name
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


say("=" * 64)
say(f"  JARVIS STUDIO setup   {time.strftime('%Y-%m-%d %H:%M')}")
say(f"  Folder: {HERE}")
say(f"  Python: {sys.version.split()[0]}  ({sys.executable})")
say("=" * 64)

# ---- 0. files downloaded in a zip are marked "from the internet"; unmark ours -------------
if os.name == "nt":
    count = 0
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in ("venv", "data", "workspace", "models", "voices")]
        for name in files:
            try:
                os.remove(os.path.join(root, name) + ":Zone.Identifier")
                count += 1
            except OSError:
                pass
    if count:
        say(f"[0/6] Unblocked {count} files that Windows had marked as downloaded.")

if sys.version_info < (3, 10):
    problems.append("Python is older than 3.10. Install a newer one: winget install Python.Python.3.12")
    say("[!] " + problems[-1])
    sys.exit(1)
if sys.version_info >= (3, 14):
    warnings.append("Python 3.14 is very new; the reading-aloud voice may not install yet. "
                    "Everything else works.")

# ---- 1. private Python environment ---------------------------------------------------------------
say("\n[1/6] Private Python environment for Jarvis...")
if os.path.isfile(VENV_PY):
    say("      already there.")
else:
    if os.path.isdir(os.path.join(HERE, "venv")):
        say("      the old one is broken, rebuilding it...")
        shutil.rmtree(os.path.join(HERE, "venv"), ignore_errors=True)
    if run([sys.executable, "-m", "venv", "venv"]) != 0 or not os.path.isfile(VENV_PY):
        problems.append("Couldn't create the Python environment (venv). See the lines above.")
        say("[!] " + problems[-1])
        sys.exit(1)
    say("      created.")

# ---- 2. packages -----------------------------------------------------------------------------
say("\n[2/6] Installing what Jarvis needs (images, PDF, Word, PowerPoint and Excel)...")
run([VENV_PY, "-m", "pip", "install", "--upgrade", "pip", "--disable-pip-version-check", "-q"])
if run([VENV_PY, "-m", "pip", "install", "--disable-pip-version-check", "pillow", "pypdf", "python-docx",
        "python-pptx", "openpyxl"]) != 0:
    problems.append("The core packages didn't install. Usually no internet, or a proxy. See above.")
    say("[!] " + problems[-1])
    sys.exit(1)

say("\n[3/6] Reading-aloud voice engine (Piper)...")
piper_ok = run([VENV_PY, "-m", "pip", "install", "--disable-pip-version-check", "piper-tts"]) == 0
if not piper_ok:
    warnings.append("The reading-aloud voice didn't install. Jarvis works, just silently.")
    say("[!] " + warnings[-1])

# ---- 3. voice ------------------------------------------------------------------------------------
say("\n[4/6] Voice file (about 60 MB, once)...")
voice = os.path.join(HERE, "voices", "en_US-lessac-medium.onnx")
if os.path.isfile(voice):
    say("      already downloaded.")
elif piper_ok:
    os.makedirs(os.path.join(HERE, "voices"), exist_ok=True)
    if run([VENV_PY, "-m", "piper.download_voices", "en_US-lessac-medium", "--data-dir", "voices"]) != 0:
        warnings.append("The voice file didn't download. Run setup.bat again later; Jarvis works silently meanwhile.")
        say("[!] " + warnings[-1])
else:
    say("      skipped (no voice engine).")

for folder in ("workspace", "data"):
    os.makedirs(os.path.join(HERE, folder), exist_ok=True)

# ---- 4. Ollama and the model --------------------------------------------------------------------
say("\n[5/6] Checking Ollama and your model...")
names = []
exe = find_ollama()
try:
    names = [m["name"] for m in ollama_get("/api/tags").get("models", [])]
    say("      Ollama is running.")
except Exception:  # noqa: BLE001
    if exe:
        say("      Ollama isn't running. Starting it...")
        app = os.path.join(os.path.dirname(exe), "ollama app.exe")
        try:
            if os.path.isfile(app):
                subprocess.Popen([app], creationflags=NO_WINDOW)
            else:
                subprocess.Popen([exe, "serve"], creationflags=NO_WINDOW,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            say(f"      couldn't start it: {exc}")
        for _ in range(30):
            time.sleep(1)
            try:
                names = [m["name"] for m in ollama_get("/api/tags").get("models", [])]
                say("      Ollama started.")
                break
            except Exception:  # noqa: BLE001
                continue
    if not names and not exe:
        problems.append("Ollama isn't installed. Install it from ollama.com, then run setup.bat again.")
    elif not names:
        problems.append("Ollama is installed but didn't start. Open Ollama from the Start menu, then run setup.bat again.")

if names:
    say("      Models you have: " + ", ".join(names))
    if any(n == "shosho" or n.startswith("shosho:") for n in names):
        say("      shosho is ready.")
        set_model("shosho")
    else:
        modelfile = next((p for p in (os.path.join(HERE, "Modelfile"),
                                      os.path.join(os.path.dirname(HERE), "Modelfile"),
                                      os.path.join(os.path.dirname(os.path.dirname(HERE)), "Modelfile"))
                          if os.path.isfile(p)), None)
        base_ok = any(n.startswith("qwen3.5:9b") for n in names)
        if modelfile and base_ok and exe:
            say(f"      shosho is missing. Creating it from {modelfile} (no download)...")
            if run([exe, "create", "shosho", "-f", modelfile]) == 0:
                set_model("shosho")
                say("      shosho created.")
        try:
            now = [m["name"] for m in ollama_get("/api/tags").get("models", [])]
        except Exception:  # noqa: BLE001
            now = names
        if not any(n.startswith("shosho") for n in now):
            chat = [n for n in names if "embed" not in n.lower()]
            if chat:
                set_model(chat[0])
                warnings.append(f"shosho wasn't found, so Jarvis will use {chat[0]}. "
                                "Change \"model\" in config.json to pick another.")
                say("[!] " + warnings[-1])
            else:
                problems.append("Ollama has no chat model. Download one (about 6.6 GB): ollama pull qwen3.5:9b")
if problems:
    say("[!] " + problems[-1])

# ---- 5. self-test ----------------------------------------------------------------------------------
say("\n[6/6] Self-test of Jarvis's own code...")
code = run([VENV_PY, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"])
if code == 0:
    say("      all tests passed.")
else:
    warnings.append("Some self-tests failed. Jarvis may still work; the details are in this log.")
    say("[!] " + warnings[-1])

# ---- summary -------------------------------------------------------------------------------------------
say("\n" + "=" * 64)
if problems:
    say("  NOT READY YET:")
    for p in problems:
        say("   - " + p)
else:
    say("  READY. Double-click run.bat to start Jarvis.")
for w in warnings:
    say("   note: " + w)
say("  This report is saved in setup-log.txt")
say("=" * 64)
sys.exit(1 if problems else 0)
