"""Isolated repair for small, deterministic changes to the pasted-text helper."""
import ast
from datetime import date
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import repair
from .coder import apply_block

SOURCE_FILES = ("jarvis.py", "server.py", "selftest.py", "CHANGELOG.md", "LICENSE", "BENCHMARK.md",
                "SIDEBAR_GUIDE.md", "allow-phone.bat")
SOURCE_DIRS = ("core", "ui", "plugins", "skills", "tests")
TARGET = "core/pasted.py"
LIMIT = re.compile(r"(?<=values\.most_common\()\d{1,3}(?=\))")
PROBE = ("from collections import Counter; from core.pasted import counts; "
         "data=Counter({f'row{i:02d}':100-i for i in range(25)}); "
         "result=counts(data); "
         "assert 'row19 = 81' in result and 'row20 =' not in result; print('20 rows verified')")


def allowed_path(name):
    if name != TARGET:
        raise ValueError("This target is protected or outside the supported pure text repair. "
                         "Approvals, safety, tests and personal data are protected.")
    return name


def run(args, folder, timeout=600, env_extra=None):
    return subprocess.run(args, cwd=folder, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, capture_output=True,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1") | (env_extra or {}),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def snapshot(source, target):
    target.mkdir(parents=True, exist_ok=True)
    for name in SOURCE_FILES:
        entry = source / name
        if entry.is_file() and entry.resolve() == entry:
            shutil.copy2(entry, target / name)
    for name in SOURCE_DIRS:
        top = source / name
        for here, folders, files in os.walk(top):
            base = Path(here)
            folders[:] = [f for f in folders if not f.startswith(".") and f != "__pycache__"
                          and (base / f).resolve() == base / f]
            for f in files:
                path = base / f
                if f.startswith(".") or path.resolve() != path:
                    continue
                if path.suffix not in (".py", ".json", ".txt", ".md", ".png", ".html", ".css", ".js"):
                    continue
                dest = target / path.relative_to(source)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)

    for name in ("Cargo.toml", "pyproject.toml", "verify.py", "src/lib.rs"):
        path = source / "fast" / name
        if path.is_file() and path.resolve() == path:
            dest = target / "fast" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)


def make_worktree(base, target):
    def git(*args):
        result = run(["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=Jarvis local",
                      "-c", "user.email=local@jarvis.invalid", *args], base, timeout=30)
        if result.returncode:
            raise RuntimeError("Local Git could not create the isolated repair workspace.")

    git("init", "-q")
    git("add", "--", ".")
    git("commit", "-qm", "Isolated baseline")
    git("worktree", "add", "-q", "-b", f"self/{date.today():%Y-%m-%d}-pasted-counts", str(target))


def limit_repair(source, proposed):
    """Permit only a replacement at the pure numeric limit, with source and imports intact."""
    allowed_path(TARGET)
    matches = list(LIMIT.finditer(source))
    if len(matches) != 1 or not re.fullmatch(r"[1-9]\d{0,2}", proposed.strip()):
        raise ValueError("The repair must be one integer in the existing result limit.")
    prior, new = matches[0][0], proposed.strip()
    if prior == new:
        raise ValueError("No change proposed.")
    old_call = "values.most_common(" + prior + ")"
    new_call = "values.most_common(" + new + ")"
    line = next(line for line in source.splitlines() if old_call in line)
    updated = apply_block(source, line, line.replace(old_call, new_call))
    expected = source[:matches[0].start()] + new + source[matches[0].end():]
    if updated.replace("\r\n", "\n").rstrip("\n") != expected.replace("\r\n", "\n").rstrip("\n"):
        raise ValueError("The repair changed other code.")
    ast.parse(expected)
    return expected


def proposed_integer(answer):
    """Decode the model's response as data. No generated code reaches the file."""
    text = answer.strip()
    exact = re.fullmatch(r"\x60{0,3}\s*(?:json\s+)?([1-9]\d{0,2})\s*\.?\s*\x60{0,3}", text)
    if exact:
        return exact[1]
    examples = re.findall(r"\bmost_common\(\s*([1-9]\d{0,2})\s*\)", text)
    if examples:
        return examples[-1]
    candidates = re.findall(r"(?<![\w.-])[1-9]\d{0,2}(?![\w-])", text)
    if len(set(candidates)) == 1:
        return candidates[0]
    return ""


def repair_limit(target, ask, check=None):
    """Use the coding loop's map, edit/check evidence and four-round limit in the worktree."""
    check = check or (lambda folder: run([sys.executable, "-B", "-c", PROBE], folder, timeout=20))
    file = target / TARGET
    with file.open(encoding="utf-8", newline="") as handle:
        original = handle.read()
    state = repair.Repair(str(target))
    initial = check(target)
    if initial.returncode == 0:
        raise ValueError("The supported pasted-text check already passes.")
    feedback = initial.stderr[-300:]
    outline = repair.project_map(target / "core", "pasted.py")
    for _ in range(4):
        prompt = ("Project symbols:\n" + outline + "\nThe pasted-text summary must show the 20 most "
                  "common rows. Give only the integer replacing the limit in values.most_common.\n"
                  "Current source:\n" + original + "\nLast check:\n" + feedback)
        proposal = ask(prompt)
        try:
            modified = limit_repair(original, proposed_integer(proposal))
        except ValueError as exc:
            feedback = str(exc)
            continue
        with file.open("w", encoding="utf-8", newline="") as handle:
            handle.write(modified)
        state.observe("edit_file", {"path": TARGET}, {"preview": "edited pasted.py"})
        result = check(target)
        feedback = (result.stdout + result.stderr)[-400:]
        state.observe("test_code", {"path": TARGET}, {"test_status": "passed" if result.returncode == 0 else "failed",
                                                      "text": feedback})
        if state.passed:
            return modified, state.output
    raise ValueError("The isolated repair did not pass in four rounds.")
