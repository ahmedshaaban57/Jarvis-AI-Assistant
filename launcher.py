"""
Starts Jarvis Studio (run.bat calls this).
If Jarvis ever crashes, the full error is saved to jarvis-log.txt in this folder,
so it can be read and fixed without you having to copy anything from the screen.
"""

import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)
LOG = os.path.join(HERE, "jarvis-log.txt")


def log(text):
    try:
        if os.path.isfile(LOG) and os.path.getsize(LOG) > 2_000_000:   # keep it small
            os.replace(LOG, LOG + ".old")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {text}\n")
    except OSError:
        pass


log(f"START  Python {sys.version.split()[0]} ({sys.executable})")

# Packages added after the first setup: install them once, here, so nothing else needs running.
NEEDED = {"pptx": "python-pptx", "openpyxl": "openpyxl"}       # PowerPoint and Excel (about 1 MB)
missing = []
for module, package in NEEDED.items():
    try:
        __import__(module)
    except ImportError:
        missing.append(package)
if missing:
    import subprocess
    print(f"Adding {', '.join(missing)} for PowerPoint and Excel (about 1 MB, once)...")
    code = subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q"] + missing)
    log(f"SETUP  pip install {' '.join(missing)} -> exit {code}")
    if code != 0:
        print("[!] Couldn't install them (no internet?). Jarvis starts anyway; PowerPoint and Excel files "
              "won't open until it can.")
try:
    import server
    server.main()
except KeyboardInterrupt:
    log("STOP   closed with Ctrl+C")
except SystemExit as exc:
    log(f"EXIT   {exc}")
    raise
except BaseException:  # noqa: BLE001 - this is the last safety net
    tb = traceback.format_exc()
    print(tb)
    log("CRASH\n" + tb)
    print("[!] Jarvis stopped because of the error above. It is saved in jarvis-log.txt.")
