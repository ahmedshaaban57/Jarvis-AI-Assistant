"""Wait for the old listener to stop, then verify the restarted local process."""
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

from .improvements import Improvements


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def start(root, marker=""):
    args = [sys.executable, "-B", str(root / "server.py"), "--no-open"]
    if marker:
        args += ["--improvement-check", marker]
    return subprocess.Popen(args, cwd=root, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def watch(root, port, proposal, nonce):
    manager = Improvements(root)
    if not re.fullmatch(r"[a-f0-9]{12}", nonce) or (proposal and not re.fullmatch(r"[a-f0-9]{12}", proposal)):
        return
    marker = manager.home / ("restart-" + nonce)
    deadline = time.monotonic() + 30
    while listening(port) and time.monotonic() < deadline:
        time.sleep(0.25)
    if listening(port):
        if proposal:
            manager.undo(proposal, recovery=True)
        return
    if not proposal:                       # Undo restores the previously verified version.
        start(root)
        return
    child = None
    try:
        child = start(root, nonce)
        deadline = time.monotonic() + 160
        while child.poll() is None and time.monotonic() < deadline:
            if marker.is_file():
                marker.unlink()
                return
            time.sleep(0.5)
    except OSError:
        pass
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=15)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
    manager.undo(proposal, recovery=True)
    start(root)


if __name__ == "__main__":
    watch(Path(sys.argv[1]).resolve(), int(sys.argv[2]), sys.argv[3], sys.argv[4])
