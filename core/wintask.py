"""
Thin Windows Task Scheduler wrapper (schtasks), so scheduled tasks can wake Jarvis when it's closed.

Each Jarvis task gets a matching OS task named "Jarvis\\<id>" that launches the app at the task's time.
Once Jarvis is up, its in-app scheduler runs anything due — including tasks missed while it was closed.
On anything but Windows this is a no-op (returns skipped), so the rest of the scheduler still works and
is testable anywhere.
"""

import os
import subprocess

_DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def available():
    return os.name == "nt"


def _tn(task_id):
    return f"\\Jarvis\\{task_id}"


def register(task, launch_cmd):
    """Create/replace the OS task that wakes Jarvis for this scheduled task."""
    if not available():
        return {"ok": False, "skipped": "not Windows"}
    h, m = task["time"].split(":")
    cmd = ["schtasks", "/Create", "/TN", _tn(task["id"]), "/TR", launch_cmd,
           "/ST", f"{int(h):02d}:{int(m):02d}", "/F"]
    kind = task.get("kind")
    if kind == "weekly":
        days = ",".join(_DAYS[d] for d in task.get("days", []) if 0 <= d < 7) or "MON"
        cmd += ["/SC", "WEEKLY", "/D", days]
    elif kind == "once":
        try:
            y, mo, d = task["date"].split("-")
            cmd += ["/SC", "ONCE", "/SD", f"{mo}/{d}/{y}"]
        except (ValueError, AttributeError):
            cmd += ["/SC", "ONCE"]
    else:
        cmd += ["/SC", "DAILY"]
    return _run(cmd)


def unregister(task_id):
    if not available():
        return {"ok": False, "skipped": "not Windows"}
    return _run(["schtasks", "/Delete", "/TN", _tn(task_id), "/F"])


def _run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return {"ok": r.returncode == 0, "out": (r.stdout or r.stderr).strip()[:300]}
    except Exception as exc:  # noqa: BLE001 - schtasks missing or blocked: report, don't crash
        return {"ok": False, "out": str(exc)}
