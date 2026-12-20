"""
Scheduled / proactive tasks: Jarvis does things on a timetable instead of waiting to be asked.

Examples: "every morning at 7:30 give me a study plan", "every Sunday 8pm remind me to review the FIBA
rules", "on 2026-12-01 at 09:00 check my exam countdown". Each task is just a name + a prompt + when to
run it; when it fires, the prompt is answered and the result is pushed to you as a chat notice.

Two layers make it fire even when the app is closed:
  1. this pure module decides WHICH tasks are due (so it's easy to test), and
  2. server.py registers a matching Windows Task Scheduler entry that wakes Jarvis at the right time;
     once Jarvis is up, the in-app loop runs anything due (including tasks missed while it was closed).

Schedules supported: daily at HH:MM, weekly on chosen weekdays at HH:MM, or once at a date + HH:MM.
A task won't double-fire: once it runs for a given day (or once, for one-off tasks) it's marked done.
"""

import datetime as dt
import uuid

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def new_task(name, prompt, kind, time="08:00", days=None, date=None):
    """Build a task dict. kind: 'daily' | 'weekly' (needs days) | 'once' (needs date 'YYYY-MM-DD')."""
    return {"id": uuid.uuid4().hex[:12], "name": (name or "Task").strip()[:80],
            "prompt": (prompt or "").strip()[:4000], "kind": kind, "time": _clean_time(time),
            "days": sorted(set(days or [])), "date": date or "", "enabled": True,
            "created": dt.datetime.now().isoformat(timespec="seconds"), "last_run": ""}


def _clean_time(t):
    try:
        h, m = (t or "08:00").split(":")
        return f"{int(h) % 24:02d}:{int(m) % 60:02d}"
    except (ValueError, AttributeError):
        return "08:00"


def _hhmm(task):
    h, m = task["time"].split(":")
    return int(h), int(m)


def is_due(task, now):
    """True if `task` should fire at datetime `now` and hasn't already fired for this slot."""
    if not task.get("enabled", True) or not task.get("prompt"):
        return False
    h, m = _hhmm(task)
    kind = task.get("kind")
    if kind == "once":
        if task.get("last_run"):                     # one-off: only ever once
            return False
        try:
            day = dt.date.fromisoformat(task["date"])
        except (ValueError, TypeError):
            return False
        # compare against the full scheduled datetime so a missed one-off catches up on a later day
        return now >= dt.datetime.combine(day, dt.time(h, m), tzinfo=now.tzinfo)
    slot = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if now < slot:                                   # its time today hasn't arrived yet
        return False
    if kind == "weekly" and now.weekday() not in task.get("days", []):
        return False
    return task.get("last_run") != now.date().isoformat()   # daily/weekly: not yet run today


def due(tasks, now):
    return [t for t in tasks if is_due(t, now)]


def mark_ran(task, now):
    task["last_run"] = now.date().isoformat() if task.get("kind") != "once" else now.isoformat(timespec="seconds")
    if task.get("kind") == "once":
        task["enabled"] = False                      # a one-off is spent after it runs
    return task


def next_run(task, now):
    """The next datetime this task will fire at or after `now`, or None if it never will again."""
    h, m = _hhmm(task)
    if task.get("kind") == "once":
        try:
            day = dt.date.fromisoformat(task["date"])
        except (ValueError, TypeError):
            return None
        when = dt.datetime.combine(day, dt.time(h, m))
        return when if (when >= now and not task.get("last_run")) else None
    for ahead in range(0, 8):                         # look up to a week out
        d = (now + dt.timedelta(days=ahead))
        when = d.replace(hour=h, minute=m, second=0, microsecond=0)
        if when < now:
            continue
        if task.get("kind") == "weekly" and when.weekday() not in task.get("days", []):
            continue
        return when
    return None


def describe(task):
    """A short human label, e.g. 'Daily at 07:30' or 'Sun at 20:00'."""
    if task.get("kind") == "once":
        return f"Once on {task.get('date', '?')} at {task['time']}"
    if task.get("kind") == "weekly":
        days = ", ".join(WEEKDAYS[d] for d in task.get("days", [])) or "no days"
        return f"{days} at {task['time']}"
    return f"Daily at {task['time']}"
