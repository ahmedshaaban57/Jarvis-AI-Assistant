"""Offline code checking — so the local model's code actually works before Ahmed gets it.

The small model writes code well most of the time, but it can't see its own mistakes. This checks
the code the moment it's written and, if there's a syntax error, asks the local model to fix it and
checks again — all offline, no internet. The check is in-process `compile()` / `json.loads()`: it
reads the code, it never runs it, so it's safe to do automatically without asking.

It catches the most common small-model slips (a missing colon, an unclosed bracket, bad indentation,
a stray fence left in the file). Logic bugs need the code actually run — that's the run-and-fix flow,
which still asks first. If no fix compiles, the ORIGINAL file is kept (never a mangled rewrite) and
the error is reported honestly.
"""
import json
import os
import re

CHECKABLE = (".py", ".pyw", ".json")


def language(path):
    return "JSON" if path.lower().endswith(".json") else "Python"


def check_code(path, content):
    """(ok, short message). In-process only — reads the code, never executes it."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".py", ".pyw"):
        try:
            compile(content, os.path.basename(path), "exec")
            return True, "Python syntax OK"
        except SyntaxError as exc:
            where = f" at line {exc.lineno}" if exc.lineno else ""
            return False, f"SyntaxError{where}: {exc.msg}"
        except (ValueError, TypeError) as exc:          # e.g. source has null bytes
            return False, f"Python can't parse it: {exc}"
    if ext == ".json":
        try:
            json.loads(content)
            return True, "JSON valid"
        except ValueError as exc:
            return False, f"Invalid JSON: {exc}"
    return True, ""                                       # not a type we check


FIX_PROMPT = (
    "The {lang} file {name} you just wrote has this error:\n"
    "    {error}\n\n"
    "Here is the whole file:\n```\n{content}\n```\n\n"
    "Return the COMPLETE corrected file and nothing else — no explanation, no ``` fence, no commentary. "
    "Change only what is needed to remove the error; keep all the rest of the code exactly the same."
)


def _strip_fence(text):
    """The model is told not to fence, but small models often do anyway. Take the code out."""
    t = (text or "").strip()
    m = re.match(r"^```[\w+-]*\n(.*?)\n?```\s*$", t, re.S)
    if m:
        return m.group(1).strip("\n")
    t = re.sub(r"^```[\w+-]*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    return t.strip("\n")


def verify_and_fix(path, content, ask_model, rounds=3, on_try=None):
    """Check `content`; if it has a syntax error, have the local model fix it (up to `rounds` times).

    ask_model(prompt) -> text is one offline local-model call. on_try(attempt, error) is an optional
    callback for a status line. Returns (final_content, changed, note):
      - the corrected content if a fix compiles (changed=True),
      - otherwise the ORIGINAL content unchanged (changed=False) with an honest error note.
    """
    ok, msg = check_code(path, content)
    if ok:
        return content, False, ("✓ " + msg if msg else "")
    lang = language(path)
    attempt, err = content, msg
    for i in range(rounds):
        if on_try:
            on_try(i + 1, err)
        cand = _strip_fence(ask_model(FIX_PROMPT.format(lang=lang, name=os.path.basename(path),
                                                        error=err, content=attempt)))
        if not cand or cand == attempt:
            break
        ok2, msg2 = check_code(path, cand)
        if ok2:
            return cand, True, "✓ found and fixed a syntax error automatically; it compiles now"
        attempt, err = cand, msg2
    return content, False, f"✗ couldn't auto-fix a {lang} error (kept your file as written): {msg}"


# ── Run-and-fix: actually execute the code to catch runtime errors, safely ──────────────────────
import ast
import subprocess
import sys
import tempfile

# The script's main work must NOT run while we "test" it (it could rename or delete Ahmed's files).
# So we only ever *import* the module: top-level code runs, but a `if __name__ == "__main__":` block
# does not. And we only import at all when the top level is safe — imports, defs, classes, simple
# assignments and the __main__ guard. A bare top-level call (work that runs on import) is not run.
_SAFE_TOP = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
             ast.Assign, ast.AnnAssign, ast.Try)


def _is_main_guard(node):
    return (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name) and node.test.left.id == "__name__")


def safe_to_import(content):
    """True when importing the file won't run any real work (so it's safe to load as a test)."""
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return False
    for node in tree.body:
        if isinstance(node, _SAFE_TOP) or _is_main_guard(node):
            continue
        if isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant):
            continue                                     # a docstring
        return False                                     # a top-level statement that would execute
    return True


_RUNNER = ("import importlib.util,sys,traceback\n"
           "try:\n"
           "    s=importlib.util.spec_from_file_location('_smoke',sys.argv[1])\n"
           "    m=importlib.util.module_from_spec(s); s.loader.exec_module(m)\n"
           "    print('__SMOKE_OK__')\n"
           "except Exception:\n"
           "    traceback.print_exc(); sys.exit(1)\n")

_MODULE_MISS = re.compile(r"ModuleNotFoundError: No module named '([\w.]+)'")


def _project_python(cwd):
    """Prefer a virtualenv inside the project, else the interpreter Jarvis runs on."""
    for rel in ("venv/Scripts/python.exe", "venv/bin/python", ".venv/Scripts/python.exe", ".venv/bin/python"):
        cand = os.path.join(cwd or ".", rel)
        if os.path.isfile(cand):
            return cand
    return sys.executable


def smoke_test(path, cwd=None, python=None, timeout=20, runner=None):
    """Import the file in a subprocess to catch runtime errors without running its main() work.
    Returns (status, detail): status is ok | error | needs_package | timeout | cant_run.
    `runner` lets tests inject execution; by default a real python subprocess is used."""
    if runner is not None:
        return runner(path, cwd)
    py = python or _project_python(cwd)
    fd, rp = tempfile.mkstemp(suffix="_smoke.py")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(_RUNNER)
        try:
            proc = subprocess.run([py, rp, os.path.abspath(path)], capture_output=True, text=True,
                                  timeout=timeout, cwd=cwd or os.path.dirname(path) or ".")
        except subprocess.TimeoutExpired:
            return "timeout", "it kept running for too long (possible infinite loop at import time)"
        except OSError as exc:
            return "cant_run", f"couldn't start Python: {exc}"
    finally:
        try:
            os.remove(rp)
        except OSError:
            pass
    if "__SMOKE_OK__" in (proc.stdout or ""):
        return "ok", "runs and all imports resolve"
    err = (proc.stderr or proc.stdout or "").strip()
    miss = _MODULE_MISS.search(err)
    if miss:
        return "needs_package", miss.group(1).split(".")[0]
    return "error", _last_error(err)


def _last_error(traceback_text):
    """The line that names the actual error, e.g. 'NameError: name x is not defined'."""
    lines = [ln.strip() for ln in (traceback_text or "").splitlines() if ln.strip()]
    for ln in reversed(lines):
        if re.match(r"^[A-Za-z_][\w.]*(Error|Exception|Warning|Interrupt)\b", ln):
            return ln
    return lines[-1] if lines else "it failed to run"


RUN_FIX_PROMPT = (
    "The Python file {name} runs but hits this error:\n"
    "    {error}\n\n"
    "Here is the whole file:\n```\n{content}\n```\n\n"
    "Return the COMPLETE corrected file and nothing else — no explanation, no ``` fence. "
    "Fix the cause of the error; keep everything else the same."
)


def run_and_fix(path, content, ask_model, cwd=None, python=None, rounds=3, on_try=None, runner=None):
    """Run the file; on a runtime error, have the local model fix it and run again, up to `rounds`.
    Returns (final_content, changed, note, needs_package). Never runs a file that isn't safe to import.
    A missing third-party package is reported (needs_package), not 'fixed' by rewriting the code."""
    if not safe_to_import(content):
        return content, False, "ℹ didn't run it automatically (it does work at import time); syntax is checked", None

    def done(final, changed, note, pkg):
        _write_through(path, final)                      # leave disk matching what we return
        return final, changed, note, pkg

    attempt, wrote = content, False
    for i in range(rounds):
        status, detail = smoke_test(path, cwd=cwd, python=python, runner=runner)
        if status == "ok":
            return done(attempt, wrote, "✓ " + ("ran and imports resolve" if not wrote
                        else "fixed a runtime error and it runs now"), None)
        if status == "needs_package":
            return done(content, False, f"ℹ the code is fine but needs the '{detail}' package installed to run", detail)
        if status in ("timeout", "cant_run"):
            return done(content, False, f"✗ couldn't finish testing: {detail}", None)
        if on_try:
            on_try(i + 1, detail)
        cand = _strip_fence(ask_model(RUN_FIX_PROMPT.format(name=os.path.basename(path), error=detail, content=attempt)))
        if not cand or cand == attempt or not check_code(path, cand)[0]:
            break
        attempt, wrote = cand, True
        if not _write_through(path, cand):               # persist the fix so the next run sees it
            break
    status, detail = smoke_test(path, cwd=cwd, python=python, runner=runner)
    if status == "ok":
        return done(attempt, attempt != content, "✓ fixed a runtime error and it runs now", None)
    return done(content, False, f"✗ couldn't auto-fix a runtime error (kept your file): {detail}", None)


def _write_through(path, content):
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except OSError:
        return False
