"""Room check before Jarvis loads its model onto the graphics card at start-up (Ahmed's plan, 8 Dec).

If the card hasn't got room for the model, Jarvis doesn't load it half onto the processor at half speed.
It shows which apps are holding graphics memory and offers Retry or Load anyway. It never closes
anything by itself: closing an app is always Ahmed's choice.

Every probe is best effort. When the card can't be read (no NVIDIA card, no nvidia-smi), the check
passes, so it can never block Jarvis from starting.
"""
import ctypes
import json
import subprocess
import urllib.request

HEADROOM_MB = 0          # the file size is already a safe estimate: shosho's 6.2 GB file took 5.5 GB of the card at 16k context (23 Dec)
MIN_RAM_MB = 500         # shosho runs on the card and loaded fine with 1 GB of RAM free (23 Dec); below this it crawls
NO_WINDOW = 0x08000000   # CREATE_NO_WINDOW, so no console flashes up

# Names shown to Ahmed instead of the bare process names.
FRIENDLY = {"dwm": "Windows desktop (part of Windows, can't be closed)", "explorer": "Windows Explorer",
            "brave": "Brave browser", "chrome": "Google Chrome", "msedge": "Microsoft Edge",
            "firefox": "Firefox", "msedgewebview2": "Edge WebView (used by other apps)",
            "VBoxHeadless": "VirtualBox machine", "Code": "VS Code", "Discord": "Discord",
            "steam": "Steam", "obs64": "OBS"}
SKIP = {"ollama", "llama-server", "ollama app"}   # Ollama's own memory is freed before the model loads


def _run(args, timeout=10):
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
        return out.stdout if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def card(run=None):
    """(total MB, used MB) of the NVIDIA card, or None when it can't be read."""
    out = (run or _run)(["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"])
    try:
        total, used = (int(float(x)) for x in out.strip().splitlines()[0].split(","))
        return total, used
    except (ValueError, IndexError):
        return None


def ram_free_mb():
    """Free RAM in MB, or None off Windows."""
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                    ("page_avail", ctypes.c_ulonglong), ("virt_total", ctypes.c_ulonglong),
                    ("virt_avail", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
    try:
        s = Status()
        s.length = ctypes.sizeof(Status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            return None
        return int(s.avail // (1024 * 1024))
    except (AttributeError, OSError):
        return None


def _get(base, path, opener):
    with (opener or urllib.request.urlopen)(base.rstrip("/") + path, timeout=5) as r:
        return json.loads(r.read())


def _same(a, b):
    a, b = a.lower(), b.lower()
    return a == b or a == b + ":latest" or b == a + ":latest"


def ollama_state(base, model, opener=None):
    """(model file MB or None, MB of graphics memory Ollama holds now, whether `model` is already loaded)."""
    size = held = None
    loaded = False
    try:
        size = next((m.get("size", 0) // (1024 * 1024) for m in _get(base, "/api/tags", opener).get("models", [])
                     if _same(m.get("name", ""), model)), None)
        running = _get(base, "/api/ps", opener).get("models", [])
        held = sum(m.get("size_vram", 0) for m in running) // (1024 * 1024)
        loaded = any(_same(m.get("name", ""), model) for m in running)
    except (OSError, ValueError):
        pass
    return size, held or 0, loaded


_APPS_PS = r"""
$u = {used}
$a = (Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples |
     Sort-Object {{ [math]::Abs($_.CookedValue / 1MB - $u) }} | Select-Object -First 1
$l = ($a.InstanceName -split '_phys')[0] -replace '^luid_', ''
(Get-Counter '\GPU Process Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples |
  Where-Object {{ $_.InstanceName -like "*$l*" -and $_.CookedValue -gt 30MB }} | ForEach-Object {{
    $p = [int](($_.InstanceName -split '_')[1])
    $n = (Get-Process -Id $p -ErrorAction SilentlyContinue).ProcessName
    if ($n) {{ [pscustomobject]@{{ name = $n; mb = [int]($_.CookedValue / 1MB) }} }}
  }} | ConvertTo-Json -Compress
"""


def apps(used_mb, run=None):
    """[(friendly name, MB)] of the apps holding NVIDIA graphics memory, biggest first, at most 6.
    Windows reads per-app graphics memory from its performance counters (nvidia-smi says N/A per app on
    laptops); the NVIDIA adapter is the one whose total matches what nvidia-smi reports as used."""
    out = (run or _run)(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                         _APPS_PS.format(used=int(used_mb))], timeout=20)
    try:
        rows = json.loads(out) if out.strip() else []
    except ValueError:
        return []
    rows = [rows] if isinstance(rows, dict) else rows
    totals = {}
    for r in rows:
        name = str(r.get("name") or "")
        if name and name.lower() not in SKIP:
            totals[name] = totals.get(name, 0) + int(r.get("mb") or 0)
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])[:6]
    return [(FRIENDLY.get(n, n), mb) for n, mb in ranked]


def check(base, model, opener=None, run=None, ram=None, list_apps=None):
    """{"ok", "free_mb", "need_mb", "ram_free_mb", "apps", "reason"} for loading `model` now."""
    ram_free = ram_free_mb() if ram is None else ram
    result = {"ok": True, "free_mb": None, "need_mb": None, "ram_free_mb": ram_free, "apps": [], "reason": ""}
    c = card(run)
    if not c:
        return result                                   # no NVIDIA card to read: nothing to check
    size, held, loaded = ollama_state(base, model, opener)
    if loaded or not size:
        return result                                   # already in the card, or size unknown
    total, used = c
    free = total - used + held                          # Ollama's own models are unloaded first
    need = size + HEADROOM_MB
    result.update(free_mb=free, need_mb=need)
    short_card = free < need
    short_ram = ram_free is not None and ram_free < MIN_RAM_MB
    if not (short_card or short_ram):
        return result
    result["ok"] = False
    result["reason"] = "card" if short_card else "ram"
    if short_card:
        result["apps"] = (list_apps or apps)(used - held, run)
    return result


def describe(result, model):
    """One plain message for Ahmed about a failed check."""
    if result.get("reason") == "ram":
        return (f"Only {result['ram_free_mb'] / 1024:.1f} GB of RAM is free, so loading {model} may be slow. "
                "Closing big apps helps. Retry, or load it anyway.")
    gb = lambda mb: f"{mb / 1024:.1f} GB"
    text = (f"The graphics card has {gb(result['free_mb'])} free, but {model} needs about {gb(result['need_mb'])}. "
            "Loading it now would put part of it on the processor, at about half speed.")
    if result.get("apps"):
        text += " Using the graphics card: " + ", ".join(f"{n} ({mb} MB)" for n, mb in result["apps"]) + "."
    return text + " Close what you don't need, then press Retry. Or load it anyway."
