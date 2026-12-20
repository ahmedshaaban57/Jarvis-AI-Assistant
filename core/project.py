"""
Project mentor: Jarvis walks Ahmed through a project step by step until it's done.

The plan lives in PROJECT.md inside the project folder, so it survives restarts and he can read
it too: the goal, the numbered steps (ticked as they're finished), the current step, and every
error met with its fix. While a project is active its PROJECT.md goes into Jarvis's prompt, so
each answer continues from where they left off. Each error and fix is also saved as a lesson,
so the same mistake is fixed faster next time, in this project or any other.
"""

import os
import re
import time

FILE = "PROJECT.md"
RULES = """You are mentoring Ahmed through this project, one step at a time:
- Work on the current step only. Explain in two or three sentences what it does and why, then give
  the exact commands or complete files (he doesn't write code himself), or do it with your tools.
- Check the result (run it, read the output) before calling a step done; then call project with
  action done, and say what the next step is.
- When an error happens: find the cause, fix it, then call project with action log_error (error +
  fix), so it is never solved twice. Look in "Errors and fixes" first: it may have happened before.
- If the plan needs a new step, call project with action add_step."""


def path_of(folder):
    return os.path.join(folder, FILE)


def render(name, goal, steps, current, errors, started):
    lines = [f"# Project: {name}", "", f"**Goal:** {goal}", f"**Started:** {started}", "", "## Steps"]
    for i, (text, done) in enumerate(steps, 1):
        lines.append(f"- [{'x' if done else ' '}] {i}. {text}")
    lines += ["", "## Current step", str(current) if current else "All steps done.", "", "## Errors and fixes"]
    lines += errors or ["(none yet)"]
    return "\n".join(lines) + "\n"


def parse(text):
    name = (re.search(r"^# Project:\s*(.+)$", text, re.M) or [None, "Project"])[1].strip()
    goal = (re.search(r"^\*\*Goal:\*\*\s*(.+)$", text, re.M) or [None, ""])[1].strip()
    started = (re.search(r"^\*\*Started:\*\*\s*(.+)$", text, re.M) or [None, time.strftime("%Y-%m-%d")])[1].strip()
    steps = [(m.group(2).strip(), m.group(1) == "x") for m in re.finditer(r"^- \[( |x)\] \d+\.\s*(.+)$", text, re.M)]
    err_part = text.split("## Errors and fixes", 1)[1] if "## Errors and fixes" in text else ""
    errors = [ln for ln in err_part.strip().splitlines() if ln.startswith("- ")]
    return name, goal, steps, errors, started


def current_step(steps):
    return next((i for i, (_, done) in enumerate(steps, 1) if not done), 0)


def read(folder):
    with open(path_of(folder), encoding="utf-8") as f:
        return f.read()


def write(folder, name, goal, steps, errors, started):
    text = render(name, goal, steps, current_step(steps), errors, started)
    with open(path_of(folder), "w", encoding="utf-8") as f:
        f.write(text)
    return text


def start_text(folder, goal, steps):
    name = os.path.basename(os.path.normpath(folder)) or "Project"
    steps = [(s.strip(), False) for s in steps if s and s.strip()]
    return render(name, goal, steps, 1 if steps else 0, [], time.strftime("%Y-%m-%d"))


def done(folder, step, note=""):
    name, goal, steps, errors, started = parse(read(folder))
    n = int(step or current_step(steps) or 0)
    if not 1 <= n <= len(steps):
        raise ValueError(f"There is no step {n}. The plan has {len(steps)} steps.")
    text, _ = steps[n - 1]
    steps[n - 1] = (text + (f" ({note})" if note and note not in text else ""), True)
    write(folder, name, goal, steps, errors, started)
    nxt = current_step(steps)
    return f"Step {n} done." + (f" Next: step {nxt}. {steps[nxt - 1][0]}" if nxt else " That was the last step: the project is complete.")


def add_step(folder, text, after=None):
    name, goal, steps, errors, started = parse(read(folder))
    pos = len(steps) if after is None else max(0, min(len(steps), int(after)))
    steps.insert(pos, (text.strip(), False))
    write(folder, name, goal, steps, errors, started)
    return f"Added as step {pos + 1}."


def log_error(folder, error, fix):
    name, goal, steps, errors, started = parse(read(folder))
    n = current_step(steps)
    errors.append(f"- {time.strftime('%Y-%m-%d')} (step {n or '-'}) **Error:** {error.strip()[:300]} **Fix:** {fix.strip()[:400]}")
    write(folder, name, goal, steps, errors, started)
    return "Logged in PROJECT.md."


def status(folder):
    name, goal, steps, errors, _ = parse(read(folder))
    n = current_step(steps)
    finished = sum(1 for _, d in steps if d)
    return {"name": name, "goal": goal, "steps": len(steps), "finished": finished, "current": n,
            "current_text": steps[n - 1][0] if n else "", "errors": len(errors)}


def prompt_block(folder):
    try:
        text = read(folder)
    except OSError:
        return ""
    if len(text) > 5000:                      # keep the steps; trim the oldest errors
        head, _, errs = text.partition("## Errors and fixes")
        text = head + "## Errors and fixes\n(older ones are in PROJECT.md)\n" + "\n".join(errs.strip().splitlines()[-12:])
    return f"Active project (folder {folder}):\n{text}\n{RULES}"
