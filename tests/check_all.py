"""
Jarvis full check — runs EVERYTHING (old features and new) in one go and, if anything fails,
says exactly what broke and why.

    python tests/check_all.py            # run it all
    python tests/check_all.py --quick    # skip the slow end-to-end server test

What it does, in order:
  1. Loads every core module (catches a broken import with the real reason).
  2. Runs every unit test (unittest) with the full failure detail for anything that fails.
  3. Runs the end-to-end test (a real server + a fake model) and lists any failed check.
  4. Prints a feature map: each part of Jarvis, ticked or crossed.
  5. Ends with ALL PASSED, or the number of failures with their details above.

No pytest needed, so it runs the same on the laptop. Exit code is 0 only if everything passed.
"""
import importlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
sys.path.insert(0, ROOT)
sys.path.insert(0, TESTS)

# Every core module, so a syntax error or a bad import is caught before the tests even start.
CORE_MODULES = [
    "core.agent", "core.accounts", "core.central", "core.coder", "core.fixer", "core.google_more",
    "core.guard", "core.history", "core.knowledge", "core.lab", "core.labenv", "core.llm",
    "core.mcp", "core.memory", "core.office", "core.online", "core.project", "core.skills",
    "core.studyguide", "core.sysreport", "core.teach", "core.tts", "core.verify", "core.voice_in",
    "core.web", "core.winshell",
    "core.recall", "core.quiz", "core.context", "core.watcher", "core.schedule", "core.wintask",
    "core.diagnose", "core.personal_learning", "core.teacher", "core.studio_options", "jarvis", "server",
]

# Which feature each test class belongs to, for the readable map at the end.
FEATURE = {
    "MemoryTest": "Memory (facts about Ahmed)",
    "HistoryTest": "Chat history + search",
    "KnowledgeTest": "His files / lectures search",
    "WebTest": "Web search + page reading",
    "FixerTest": "Offline error fixer (old + new rules — D)",
    "CoderTest": "File writing + diffs",
    "SkillsTest": "Skills",
    "LabTest": "Security lab scope",
    "AgentFitTest": "Context sizing",
    "TeachDebugTest": "Teach mode",
    "ProjectTest": "Project mentor",
    "AccountsTest": "Google / GitHub / Notion accounts",
    "OnlineTest": "Online AI routing (A)",
    "OfficeTest": "Word / PowerPoint / Excel",
    "NudgeTest": "Answer self-checks (no made-up files/videos)",
    "GuardTest": "Dangerous-command guard",
    "DiskReportTest": "Disk report",
    "LessonsTest": "Learning from mistakes",
    "VoiceTest": "Voice (speech in/out)",
    "MCPTest": "MCP tools",
    "WindowsShellTest": "PowerShell command fixing",
    "MentorStartTest": "Project mentor start",
    "HonestyAndFolderTest": "Honesty + folder handling",
    "ProjectPathTest": "Project paths",
    "GoogleAccountsTest": "Google accounts",
    "CentralTest": "Central / Wellness hub",
    "DetectTest": "Lab environment detection (VM/network)",
    "HearingTest": "Hearing / wake word",
    "EscAndUiTest": "Stop button + UI",
    "WingetTest": "winget command fixing",
    "MadeUpVideosTest": "No invented YouTube videos",
    "RoutingTest": "Stronger-brain auto-routing (A)",
    "ContextSizingTest": "Context sizing for 8GB (E)",
    "ToolGatingTest": "Tool-prompt trimming (E)",
    "CheckTest": "Offline code syntax check (B)",
    "FixLoopTest": "Offline syntax auto-fix (B)",
    "SafeToImportTest": "Safe-to-run check (B)",
    "RunAndFixTest": "Run-and-fix loop (B)",
    "ParseTest": "Study-guide content parsing (C)",
    "AssembleTest": "Study-guide Word + HTML build (C)",
    "FolderTest": "Learning Primers folders (C)",
    "ResearchTest": "One-step research (A+)",
    "RepoAndDownloadTest": "GitHub repos + downloads (A+)",
}

BOLD, GREEN, RED, DIM, END = "\033[1m", "\033[32m", "\033[31m", "\033[2m", "\033[0m"
if os.name == "nt" and not os.environ.get("ANSICON"):
    BOLD = GREEN = RED = DIM = END = ""   # plain text on an old Windows console


def banner(text):
    print(f"\n{BOLD}{'=' * 70}\n{text}\n{'=' * 70}{END}")


# ---------------------------------------------------------------- 1. imports
def check_imports():
    banner("1. Loading every module")
    failures = []
    for name in CORE_MODULES:
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001
            failures.append((name, traceback.format_exc()))
    if not failures:
        print(f"{GREEN}✓{END} all {len(CORE_MODULES)} modules load")
    else:
        for name, tb in failures:
            print(f"{RED}✗ {name} failed to load{END}\n{DIM}{tb}{END}")
    return failures


def check_ui():
    """Parse the browser script so a JS error (which silently breaks the whole UI and no server
    test would catch) is caught before shipping. Uses node for a real parse; if node isn't
    installed it skips rather than guess, so run the full check on a machine with node before deploy."""
    banner("1b. Browser UI script")
    path = os.path.join(ROOT, "ui", "index.html")
    try:
        html = open(path, encoding="utf-8").read()
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        main = max(scripts, key=len) if scripts else ""
    except OSError as exc:
        print(f"{RED}✗ couldn't read ui/index.html{END}\n{DIM}{exc}{END}")
        return [("ui/index.html", str(exc))]
    node = shutil.which("node")
    if not node:
        print(f"{DIM}skipped — install Node to syntax-check the UI (run this on a machine with node "
              f"before deploying){END}")
        return []
    tmp = os.path.join(tempfile.gettempdir(), "jarvis_ui_check.js")
    open(tmp, "w", encoding="utf-8").write(main)
    r = subprocess.run([node, "--check", tmp], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"{RED}✗ ui/index.html has a script error{END}\n{DIM}{r.stderr.strip()}{END}")
        return [("ui/index.html", r.stderr.strip())]
    print(f"{GREEN}✓{END} UI script parses")
    return []


# ---------------------------------------------------------------- 2. unit tests
class DetailResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.rows = []          # (test_id, status, detail)
        self.classes = {}       # class name -> ok?

    def _cls(self, test):
        return test.__class__.__name__

    def addSuccess(self, test):
        self.rows.append((test.id(), "ok", ""))
        self.classes.setdefault(self._cls(test), True)

    def _fail(self, test, err, label):
        detail = self._exc_info_to_string(err, test)
        self.rows.append((test.id(), label, detail))
        self.classes[self._cls(test)] = False

    def addFailure(self, test, err):
        self._fail(test, err, "FAIL")

    def addError(self, test, err):
        self._fail(test, err, "ERROR")

    def addSkip(self, test, reason):
        self.rows.append((test.id(), "skip", reason))
        self.classes.setdefault(self._cls(test), True)


def _unit_json():
    """Internal mode: run every unit test and print the results as JSON. Run in a child process so
    any lingering test threads (mock servers, etc.) can't spill noise into the main report."""
    import json
    loader = unittest.TestLoader()
    suite = loader.discover(TESTS, pattern="test_*.py")
    result = DetailResult()
    suite.run(result)
    print("\n___UNIT_JSON___" + json.dumps({
        "rows": result.rows, "classes": result.classes}))


class UnitOutcome:
    def __init__(self, rows, classes):
        self.rows, self.classes = rows, classes


def run_unit():
    import json
    banner("2. Unit tests (every feature)")
    t0 = time.time()
    # The overnight scenarios create and test many temporary Git checkpoints on Windows.
    proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--unit-json"],
                          cwd=ROOT, capture_output=True, text=True, timeout=900)
    data = None
    for line in proc.stdout.splitlines():
        if line.startswith("___UNIT_JSON___"):
            data = json.loads(line[len("___UNIT_JSON___"):])
    if data is None:
        print(f"{RED}✗ couldn't run the unit tests. Output:{END}\n{DIM}"
              f"{(proc.stdout + proc.stderr)[-3000:]}{END}")
        return UnitOutcome([("unit run", "ERROR", "the test runner produced no result")], {})
    result = UnitOutcome(data["rows"], data["classes"])
    total = len(result.rows)
    bad = [r for r in result.rows if r[1] in ("FAIL", "ERROR")]
    if not bad:
        print(f"{GREEN}✓{END} {total} unit tests passed ({time.time() - t0:.1f}s)")
    else:
        print(f"{RED}{len(bad)} of {total} unit tests FAILED{END} ({time.time() - t0:.1f}s):\n")
        for test_id, label, detail in bad:
            print(f"{RED}✗ {label}: {test_id}{END}")
            print(f"{DIM}{detail.rstrip()}{END}\n")
    return result


# ---------------------------------------------------------------- 3. end-to-end
def run_e2e():
    banner("3. End-to-end (real server + fake model)")
    script = os.path.join(TESTS, "e2e_studio.py")
    try:
        proc = subprocess.run([sys.executable, script], cwd=ROOT, capture_output=True,
                              text=True, timeout=300)
    except subprocess.TimeoutExpired:
        print(f"{RED}✗ the end-to-end test didn't finish within 5 minutes.{END}")
        return [("end-to-end run", "timed out after 300s")]
    out = proc.stdout + "\n" + proc.stderr
    fails = []
    summary = ""
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("FAIL "):
            name = s[5:]
            detail = ""
            if "  -> " in name:
                name, detail = name.split("  -> ", 1)
            fails.append((name.strip(), detail.strip()))
        elif "passed" in s and "/" in s and s.replace("/", "").replace(" passed", "").strip().isdigit():
            summary = s
    if proc.returncode == 0 and not fails:
        print(f"{GREEN}✓{END} {summary or 'all end-to-end checks passed'}")
    else:
        if fails:
            print(f"{RED}{len(fails)} end-to-end check(s) FAILED:{END}\n")
            for name, detail in fails:
                print(f"{RED}✗ {name}{END}")
                if detail:
                    print(f"{DIM}   why: {detail}{END}")
        else:
            print(f"{RED}✗ the end-to-end test exited with code {proc.returncode} but named no "
                  f"failed check. Its output:{END}\n{DIM}{out[-3000:]}{END}")
            fails.append(("end-to-end run", f"exit code {proc.returncode}"))
    return fails


# ---------------------------------------------------------------- 4. feature map
def feature_map(unit_result):
    banner("4. Feature map")
    seen = {}
    for cls, ok in unit_result.classes.items():
        label = FEATURE.get(cls, f"Other: {cls}")
        seen[label] = seen.get(label, True) and ok
    for label in sorted(seen):
        mark = f"{GREEN}✓{END}" if seen[label] else f"{RED}✗{END}"
        dots = "." * max(3, 52 - len(label))
        print(f"  {label} {dots} {mark}")
    return seen


# ---------------------------------------------------------------- main
def main():
    quick = "--quick" in sys.argv
    banner(f"JARVIS FULL CHECK  —  {time.strftime('%Y-%m-%d %H:%M')}")
    imp = check_imports()
    ui = check_ui()
    unit = run_unit()
    e2e = [] if quick else run_e2e()
    if quick:
        banner("3. End-to-end")
        print(f"{DIM}skipped (--quick){END}")
    feature_map(unit)

    unit_bad = [r for r in unit.rows if r[1] in ("FAIL", "ERROR")]
    total_fail = len(imp) + len(ui) + len(unit_bad) + len(e2e)
    banner("RESULT")
    if total_fail == 0:
        passed = len([r for r in unit.rows if r[1] == "ok"])
        print(f"{GREEN}{BOLD}✓ ALL PASSED{END}  —  {passed} unit tests"
              + ("" if quick else " + end-to-end") + ", every module loads.")
        return 0
    print(f"{RED}{BOLD}✗ {total_fail} FAILURE(S){END} — details above.")
    if imp:
        print(f"  • {len(imp)} module(s) wouldn't load")
    if ui:
        print(f"  • the browser UI script has an error")
    if unit_bad:
        print(f"  • {len(unit_bad)} unit test(s) failed")
    if e2e:
        print(f"  • {len(e2e)} end-to-end check(s) failed")
    return 1


if __name__ == "__main__":
    if "--unit-json" in sys.argv:
        _unit_json()
        sys.exit(0)
    sys.exit(main())
