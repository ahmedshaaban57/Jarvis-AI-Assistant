"""
Reliable laptop facts, measured in Python instead of model-written PowerShell.

Small models get disk numbers wrong when they write the commands themselves (wrong property
names, missing brackets, then confident wrong conclusions). disk_report() measures directly
and labels each big item with what it is and whether it's safe to clean.
"""

import os
import shutil
import string
import time

GB = 1024 ** 3


def _size(path, deadline):
    """Total size of a file or folder. Returns (bytes, finished_counting)."""
    try:
        if os.path.isfile(path):
            return os.path.getsize(path), True
    except OSError:
        return 0, True
    total, stack = 0, [path]
    while stack:
        if time.time() > deadline:
            return total, False
        folder = stack.pop()
        try:
            with os.scandir(folder) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total, True


def _known_places():
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    win = os.environ.get("SystemRoot", r"C:\Windows")
    drive = os.environ.get("SystemDrive", "C:") + os.sep
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [
        (os.path.join(home, ".ollama", "models"), "Ollama AI models (shosho lives here)",
         "Keep. Remove only models you don't use: ollama list, then ollama rm NAME"),
        (os.path.join(home, "Downloads"), "Your Downloads folder", "Review yourself; often old installers"),
        (os.path.join(local, "Temp"), "Temporary files", "Safe to clean: Settings > System > Storage > Temporary files"),
        (os.path.join(win, "Temp"), "Windows temporary files", "Safe to clean with Storage settings"),
        (os.path.join(win, "SoftwareDistribution", "Download"), "Windows Update downloads",
         "Safe to clean with Settings > Storage > Temporary files"),
        (os.path.join(drive, "hiberfil.sys"), "Hibernation file", "Windows manages it; leave it unless you never hibernate"),
        (os.path.join(drive, "pagefile.sys"), "Page file (virtual memory)", "Keep: Windows needs it, especially with 16 GB RAM"),
        (os.path.join(local, "pip", "cache"), "Python package cache", "Safe: python -m pip cache purge"),
        (os.path.join(local, "Docker"), "Docker data", "Clean from Docker Desktop if you don't need old images"),
        (os.path.join(local, "Packages"), "Store apps' data (includes WSL Linux disks)", "Check inside before deleting anything"),
        (os.path.join(local, "Microsoft", "Edge", "User Data"), "Edge browser data and cache", "Clear cache from Edge settings"),
        (os.path.join(local, "Google", "Chrome", "User Data"), "Chrome browser data and cache", "Clear cache from Chrome settings"),
        (os.path.join(drive, "$Recycle.Bin"), "Recycle Bin", "Safe: empty the Recycle Bin"),
        (os.path.join(here, "models"), "Jarvis speech model (Whisper)", "Keep if you talk to Jarvis"),
    ]


def drives():
    out = []
    letters = [f"{c}:\\" for c in string.ascii_uppercase] if os.name == "nt" else ["/"]
    for root in letters:
        if os.name == "nt" and not os.path.exists(root):
            continue
        try:
            u = shutil.disk_usage(root)
        except OSError:
            continue
        out.append({"drive": root, "total_gb": round(u.total / GB, 1), "used_gb": round(u.used / GB, 1),
                    "free_gb": round(u.free / GB, 1), "used_pct": round(u.used / u.total * 100, 1) if u.total else 0})
    return out


def disk_report(budget=30):
    start = time.time()
    lines = ["Drives (measured directly, these numbers are correct):"]
    for d in drives():
        lines.append(f"- {d['drive']} total {d['total_gb']} GB, used {d['used_gb']} GB ({d['used_pct']}%), "
                     f"free {d['free_gb']} GB")
    rows = []
    for path, what, advice in _known_places():
        if not os.path.exists(path):
            continue
        size, done = _size(path, min(start + budget, time.time() + 6))
        if size >= 0.3 * GB:
            rows.append((size, done, path, what, advice))
    home = os.path.expanduser("~")
    known = {r[2] for r in rows}
    try:
        top = [e.path for e in os.scandir(home) if e.is_dir(follow_symlinks=False)
               and not e.name.startswith(".") and e.name not in ("AppData",)]
    except OSError:
        top = []
    for path in top:
        if path in known or time.time() > start + budget:
            continue
        size, done = _size(path, min(start + budget, time.time() + 4))
        if size >= 1 * GB:
            rows.append((size, done, path, "Folder in your user profile", "Your files: review yourself"))
    rows.sort(key=lambda r: -r[0])
    lines.append("\nBiggest space users found:")
    for size, done, path, what, advice in rows[:14]:
        amount = f"{size / GB:.1f} GB" + ("" if done else "+ (still counting when time ran out)")
        lines.append(f"- {amount}  {path}\n  What: {what}. Advice: {advice}")
    if not rows:
        lines.append("- nothing over 0.3 GB in the usual places")
    lines.append("\nNever delete files you can't identify. Windows' own cleanup is Settings > System > Storage.")
    return "\n".join(lines)
