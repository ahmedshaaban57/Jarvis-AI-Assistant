"""Overnight supervisor (roadmap phase 10): drives core.overnight's state machine for one project folder.

The project lives on disk, not in the model's head (Ahmed, 11 Dec):
    SPEC.md     what to build, with Ahmed's answers (written before the night starts)
    PLAN.json   the parts, each with its files, its own test and its interface
    MAP.md      every file with its public functions, regenerated after each checkpoint
    NOTES.md    decisions and gotchas the worker reports
    LOG.md      one line per step
    state.json  where the run is, so a crash or reboot resumes instead of starting over

The worker (the model) only ever sees one small task plus the few files it touches. It returns file
contents; the supervisor writes them (only inside the project), runs the tests itself, and commits to git
after every green step. Tests are the judge: the worker's own claims are never trusted. After too many
failed repairs the supervisor rolls back to the last green commit and reports.

worker(task) -> {"files": {relative path: text}, "note": str, "parts": [...] (plan tasks only)}
"""
import ast
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict

from core import llm, overnight
from core.overnight import RunState, Stage

STATE, PLAN, SPEC, MAP, NOTES, LOG, REPORT = ("state.json", "PLAN.json", "SPEC.md", "MAP.md", "NOTES.md",
                                              "LOG.md", "MORNING.md")
PROTECTED = {STATE, PLAN, SPEC, MAP, LOG, REPORT}
TEST_TIMEOUT = 300
WORKER_TRIES = 3
PLAN_TRIES = 3          # a malformed plan is asked for again this many times


class WorkerDown(RuntimeError):
    pass


_BAD_CHARS = re.compile(r'[:*?"<>|\x00-\x1f]')         # ':' also stops NTFS alternate streams (a.py:x)
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)
# Variables a test or acceptance run gets. Generated code still runs with the account's file access (there is
# no filesystem sandbox on Windows here), but it no longer inherits keys, tokens or proxies from Jarvis.
CHILD_ENV = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "LANG", "LC_ALL")


def child_env():
    env = {k: v for k, v in os.environ.items() if k.upper() in CHILD_ENV}
    env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return env


def _is_link(path):
    return os.path.islink(path) or bool(getattr(os.path, "isjunction", lambda _p: False)(path))
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Supervisor:
    def __init__(self, folder, worker, *, max_repairs=3, python=sys.executable):
        self.dir = os.path.abspath(folder)
        self.worker, self.max_repairs, self.python = worker, max_repairs, python
        self.retry_wait = 20
        self.state, self.extra = self._load()

    # ----- files on disk -----
    def _p(self, name):
        return os.path.join(self.dir, name)

    def clean_rel(self, given):
        """The project-relative path the worker named, in one canonical spelling, or None if it could reach
        outside the project or alias another file: absolute or drive paths, '..', '.git', NTFS streams,
        reserved device names, 8.3 short names, trailing dots or spaces, and any link or junction on the way."""
        g = str(given or "").replace("\\", "/")
        if not g or g != g.strip() or g.startswith("/") or re.match(r"^[A-Za-z]:", g) or _BAD_CHARS.search(g):
            return None
        bits = g.split("/")
        if any(b in ("", ".", "..") or b != b.rstrip(" .") or _RESERVED.match(b) or b.lower() == ".git"
               or re.search(r"~\d", b) for b in bits):
            return None
        root = os.path.realpath(self.dir)
        cur = root
        for b in bits:
            cur = os.path.join(cur, b)
            if _is_link(cur):
                return None
        full = os.path.realpath(cur)
        if os.path.normcase(os.path.commonpath([root, full])) != os.path.normcase(root):
            return None
        if os.path.exists(full) and not os.path.isfile(full):
            return None
        return "/".join(bits)

    def _key(self, rel):
        return os.path.normcase(str(rel).replace("\\", "/")).replace("\\", "/")

    def read_project(self, given):
        """A file the worker named, read only if clean_rel() accepts it."""
        rel = self.clean_rel(given)
        return self._read(rel) if rel else ""

    def _read(self, name, default=""):
        try:
            with open(self._p(name), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return default

    def _write(self, name, text):
        path = self._p(name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)                 # never a half-written state file after a crash

    def log(self, text):
        with open(self._p(LOG), "a", encoding="utf-8") as f:
            f.write(f"- {time.strftime('%Y-%m-%d %H:%M:%S')} [{self.state.stage.value}] {text}\n")

    def _load(self):
        raw = self._read(STATE)
        if not raw:
            return overnight.start(), {"green": None, "last_error": "", "results": []}
        d = json.loads(raw)
        s = d["state"]
        st = RunState(Stage(s["stage"]), s["repairs"], s["part_count"], s["built"], s["joined"],
                      Stage(s["repair_from"]) if s["repair_from"] else None,
                      Stage(s["pending_check"]) if s["pending_check"] else None)
        return st, d["extra"]

    def _save(self):
        s = {k: (v.value if isinstance(v, Stage) else v) for k, v in asdict(self.state).items()}
        self._write(STATE, json.dumps({"state": s, "extra": self.extra}, indent=1))

    def plan(self):
        return json.loads(self._read(PLAN, "{}") or "{}")

    # ----- safe writes, tests, git -----
    def locked(self):
        """Files the worker may not change now: the supervisor's own, every part test once the plan is saved
        (tests are the judge, so a repair can't weaken them), and join tests outside the join step."""
        lock = set(PROTECTED) | {p["test"] for p in self.plan().get("parts", [])} | set(self.extra.get("approved", {}))
        current = self.state.join_width if self.state.stage == Stage.JOIN else None
        lock |= {self.join_test(w) for w in range(2, len(self.plan().get("parts", [])) + 1) if w != current}
        return {self._key(x) for x in lock}

    def approve(self, rels):
        """Keep the exact text of tests that are now the judge; run_tests puts them back if anything changed them."""
        approved = self.extra.setdefault("approved", {})
        for rel in rels:
            approved[rel] = self._read(rel)

    def restore_approved(self):
        changed = [rel for rel, text in self.extra.get("approved", {}).items() if self._read(rel, None) != text]
        for rel in changed:
            self._write(rel, self.extra["approved"][rel])
            self.log(f"approved test {rel} had changed on disk; put back")
        return changed

    def apply(self, files, allow_tests=False, keep=()):
        """Write the worker's files, refusing anything outside the project or in locked(). keep: code files of
        parts that are already green, which a later part's build or repair may not rewrite (trial 8)."""
        written = []
        lock = {self._key(x) for x in PROTECTED} if allow_tests else self.locked()
        lock |= {self._key(x) for x in keep}
        for given, text in (files or {}).items():
            rel = self.clean_rel(given)
            if rel is None or self._key(rel) in lock:
                self.log(f"refused write to {str(given)!r}")
                continue
            self._write(rel, str(text))
            written.append(rel)
        return written

    def run_tests(self, modules):
        """Run unittest modules (paths like tests/test_x.py) in the project; returns (passed, tail)."""
        names = [m[:-3].replace("/", ".").replace("\\", ".") if m.endswith(".py") else m for m in modules]
        if not names:
            return False, "no tests to run"
        self.restore_approved()
        try:
            r = subprocess.run([self.python, "-B", "-m", "unittest", *names], cwd=self.dir, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=TEST_TIMEOUT,
                               creationflags=NO_WINDOW, env=child_env())
        except subprocess.TimeoutExpired:
            return False, f"tests timed out after {TEST_TIMEOUT} s"
        out = r.stdout + r.stderr
        tail = out[-3000:]
        ran = re.search(r"^Ran (\d+) tests? in", out, re.M)
        count = int(ran.group(1)) if ran else 0
        skipped = sum(int(n) for n in re.findall(r"skipped=(\d+)", out[-400:]))
        if r.returncode == 0 and count and skipped >= count:
            return False, tail + "\n(every test was skipped, so nothing was checked)"
        if r.returncode == 0 and not count:
            return False, tail + "\n(no tests ran, so nothing was checked)"
        return r.returncode == 0 and re.search(r"^OK", tail, re.M) is not None, tail

    def check_plan(self, parts, tests):
        """Why this plan can't be used, or "" if it can."""
        if not parts:
            return "Your last reply had no parts in a === PLAN === block. Reply again in exactly the format asked."
        bad = [str(p.get("name", "?")) for p in parts if not (p.get("name") and p.get("test") and p.get("files")
                                                              and isinstance(p.get("files"), list))]
        if bad:
            return f"Parts {', '.join(bad)} are missing name, files or test."
        unsafe = [str(f) for p in parts for f in [p["test"], *p["files"]] if self.clean_rel(f) != str(f)]
        unsafe += [p["test"] for p in parts if not (str(p["test"]).startswith("tests/") and p["test"].endswith(".py"))]
        if unsafe:
            return (f"These paths can't be used: {', '.join(unsafe)}. Use plain relative paths inside the project "
                    "(code like summarize.py, tests like tests/test_name.py).")
        need = min(2, len(re.findall(r"^\s*\d+[.)]\s", self._read(SPEC), re.M)))
        if len(parts) < need:
            return (f"You gave {len(parts)} part; split the work into at least {need} parts that can each be built "
                    "and tested alone (for example parsing, then counting, then the command line).")
        owners = {}
        for p in parts:
            for f in p["files"]:
                owners.setdefault(self._key(f), []).append(str(p["name"]))
        shared = [f"{f} ({', '.join(n)})" for f, n in owners.items() if len(n) > 1]
        if shared:          # trial 7: four parts rewrote one file and lost each other's functions
            return ("Give each part its own code file; these files are shared: " + "; ".join(shared) + ". For "
                    "example parser.py, stats.py, report.py, and the SPEC's command file for the last part, which "
                    "imports the others.")
        missing = [p["test"] for p in parts if p["test"] not in tests]
        if missing:
            return f"No file block for the test file(s) {', '.join(missing)}."
        broken = [k for k, v in tests.items() if not _parses(v)]
        if broken:
            return f"These test files are not valid Python: {', '.join(broken)}."
        return test_problems(parts, tests, self._read(SPEC))

    def dry_run(self, parts, tests):
        """Run the part tests BEFORE any code exists, in a scratch folder. A test that already passes doesn't
        test the code; one that fails on its own assertions (not on the missing code) contradicts itself, like
        trial 3's KeyError 'UNKNOWN' and 'top 3' of 2 messages. Returns the problem, or ""."""
        import shutil
        import tempfile
        scratch = tempfile.mkdtemp(prefix="overnight_dry_")
        try:
            for rel, text in tests.items():
                if self.clean_rel(rel) != rel:
                    return f"the test path {rel!r} can't be used"
                full = os.path.join(scratch, *rel.split("/"))
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8", newline="\n") as f:
                    f.write(str(text))
            if not os.path.exists(os.path.join(scratch, "tests", "__init__.py")):
                open(os.path.join(scratch, "tests", "__init__.py"), "w").close()
            problems = []
            for p in parts:
                try:
                    r = subprocess.run([self.python, "-B", "-m", "unittest", p["test"][:-3].replace("/", ".")],
                                       cwd=scratch, capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", timeout=60, creationflags=NO_WINDOW,
                                       env=child_env())
                except subprocess.TimeoutExpired:
                    problems.append(f"{p['test']} hangs even before the code exists")
                    continue
                out = r.stdout + r.stderr
                if r.returncode == 0:
                    problems.append(f"{p['test']} already passes with no code written, so it doesn't test "
                                    f"{', '.join(p['files'])}; import the part's code and test that")
                elif not re.search(r"\b(ModuleNotFoundError|ImportError|AttributeError|NameError)\b", out):
                    problems.append(f"{p['test']} fails on its own assertions before any code exists, so it "
                                    f"contradicts itself or the SPEC:\n{failures_summary(out)}")
            return "; ".join(problems)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def acceptance(self):
        """Ahmed's own checks from SPEC.md, run on the finished program:
            ## Acceptance
            - run: python summarize.py sample.log
            - expect: ERROR lines: 2
        Every `expect` must appear in the output of the `run` above it."""
        spec = self._read(SPEC)
        m = re.search(r"^## Acceptance\s*$(.*?)(?=^## |\Z)", spec, re.M | re.S)
        if not m:
            return True, "no acceptance checks in SPEC"
        out, report = None, []
        for kind, value in re.findall(r"^\s*-\s*(run|expect):\s*(.+?)\s*$", m.group(1), re.M):
            if kind == "expect" and out is None:
                return False, f"Acceptance check {value!r} comes before any run line in SPEC.md, so it can't be checked"
            if kind == "run":
                args = value.split()
                if args and args[0] == "python":
                    args[0] = self.python
                try:
                    r = subprocess.run(args, cwd=self.dir, capture_output=True, text=True, encoding="utf-8",
                                       errors="replace", timeout=120, creationflags=NO_WINDOW, env=child_env())
                    out = r.stdout + r.stderr
                    code = r.returncode
                except (OSError, subprocess.TimeoutExpired) as exc:
                    out, code = f"could not run: {exc}", None
                report.append(f"$ {value}\n{out[-800:]}")
                if code != 0:
                    return False, f"Acceptance command failed (exit {code}):\n" + report[-1]
            elif value not in out:
                return False, "Acceptance check failed: expected " + repr(value) + " in the output of:\n" + report[-1]
        return True, "acceptance checks passed"

    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, creationflags=NO_WINDOW)
        return r.returncode, (r.stdout + r.stderr).strip()

    def commit(self, message):
        if not os.path.isdir(self._p(".git")):
            code, reason = self.git("init", "-q")
            if code or not os.path.isdir(self._p(".git")):
                self.log("Project Git initialization failed: " + reason[:240])
                return None
            os.makedirs(self._p(".git/info"), exist_ok=True)
            # the run's own bookkeeping stays out of git, so a rollback never rewinds the log or the state
            with open(self._p(".git/info/exclude"), "a", encoding="utf-8") as f:
                f.write(f"\n{STATE}\n{LOG}\n{REPORT}\n*.tmp\n__pycache__/\n")
        if self.git("add", "-A")[0] != 0:
            return None
        if self.git("-c", "user.name=jarvis-overnight", "-c", "user.email=jarvis@local", "commit", "-qm", message,
                    "--allow-empty")[0] != 0:
            return None
        code, dirty = self.git("status", "--porcelain")
        if code != 0 or dirty:                 # the commit must hold exactly the files that were tested
            return None
        code, head = self.git("rev-parse", "HEAD")
        return head if code == 0 else None

    def write_map(self):
        """MAP.md: every .py file with its public functions and their signatures, most-imported files first and
        kept under MAP_BUDGET characters (the idea of Aider's ranked repo map; our own code). Files past the
        budget are still listed by name, so the worker knows they exist."""
        entries = []
        for root, dirs, files in os.walk(self.dir):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
            for name in sorted(files):
                if name.endswith(".py"):
                    rel = os.path.relpath(os.path.join(root, name), self.dir).replace("\\", "/")
                    entries.append((rel, self._read(rel)))
        self._write(MAP, build_map(entries))

    # ----- one task for the worker -----
    def ask(self, kind, **task):
        task.update(kind=kind, spec=self._read(SPEC), map=self._read(MAP))
        for key in ("part", "parts"):
            if key in task:
                files = [f for p in (task[key] if key == "parts" else [task[key]]) for f in p.get("files", [])]
                task["files"] = {f: self.read_project(f) for f in files}
        if isinstance(task.get("part"), dict) and task["part"].get("test"):   # the judge, shown read-only
            task["test_text"] = self.read_project(task["part"]["test"])
        for attempt in range(1, WORKER_TRIES + 1):
            try:
                out = self.worker(task) or {}
                break
            except Exception as exc:  # noqa: BLE001 - the model being down must end the night cleanly, not crash it
                self.log(f"worker failed ({attempt}/{WORKER_TRIES}): {str(exc)[:200]}")
                if attempt == WORKER_TRIES:
                    raise WorkerDown(str(exc)) from exc
                time.sleep(self.retry_wait)
        if out.get("note"):
            with open(self._p(NOTES), "a", encoding="utf-8") as f:
                f.write(f"- {kind}: {out['note']}\n")
        return out

    def part_tests(self, upto):
        parts = self.plan().get("parts", [])
        return [p["test"] for p in parts[:upto]]

    def join_test(self, width):
        return f"tests/test_join_{width}.py"

    # ----- the loop -----
    def event(self, name, **kw):
        self.state = overnight.advance(self.state, name, max_repairs=self.max_repairs, **kw)

    def step(self):
        """Do the work for the current stage, verify it, and move the state machine on by one event."""
        st, stage = self.state, self.state.stage
        parts = self.plan().get("parts", [])
        if stage == Stage.CLARIFY:
            spec = self._read(SPEC)
            if not spec.strip() or re.search(r"^\s*-?\s*\?\?", spec, re.M) or "TODO:" in spec:
                self.log("SPEC.md is missing or still has open questions (lines starting with ??); stopping")
                self.event("stop_requested")
            else:
                self.event("scope_confirmed")
        elif stage == Stage.PLAN:
            problem, parts, tests = "", [], {}
            for _ in range(PLAN_TRIES):             # a plan that fails a check is asked for again, with the reason
                out = self.ask("plan", problem=problem)
                parts = [p for p in (out.get("parts") or []) if isinstance(p, dict)]
                tests = {str(k).replace("\\", "/"): v for k, v in (out.get("files") or {}).items()}
                for k in [k for k in tests if not k.startswith("tests/") or self.clean_rel(k) != k]:
                    self.log(f"plan step may write tests only, inside the project; ignored {k!r}")
                    del tests[k]
                for p in parts:                     # the part the SPEC's acceptance lines run is judged by them
                    own = acceptance_test(self._read(SPEC), p) if p.get("test") else None
                    if own:
                        tests[str(p["test"])] = own
                        self.log(f"{p['test']} written from the SPEC's acceptance lines")
                problem = self.check_plan(parts, tests) or self.dry_run(parts, tests)
                if not problem:
                    break
                self.log(f"plan rejected: {problem}")
            if problem:
                self.event("stop_requested")
            else:
                self._write(PLAN, json.dumps({"parts": parts}, indent=1))
                wrote = self.apply(tests, allow_tests=True)      # the part tests, written before any code
                mine = {k: v for k, v in tests.items() if k != "tests/__init__.py" and GENERATED not in str(v)}
                review = self.ask("review_tests", tests=mine) if mine else {}
                fixed = {k: v for k, v in (review.get("files") or {}).items()
                         if str(k).replace("\\", "/") in mine and _parses(v)}
                if fixed:                                         # second look at the tests against the SPEC
                    merged = dict(tests, **{str(k).replace("\\", "/"): v for k, v in fixed.items()})
                    why = self.check_plan(parts, merged) or self.dry_run(parts, merged)
                    if why:                                       # the revision must pass the same checks
                        self.log(f"test review ignored, its tests fail the plan checks: {why[:300]}")
                    else:
                        self.apply(fixed, allow_tests=True)
                        self.log(f"test review changed: {', '.join(fixed)}")
                self.log(f"plan: {len(parts)} parts; tests written first: {', '.join(wrote)}")
                self.approve([p["test"] for p in parts])
                if not self.commit("plan and part tests"):
                    self.log("git commit of the plan failed; stopping")
                    self.event("stop_requested")
                else:
                    self.event("plan_approved", part_count=len(parts))
        elif stage == Stage.PART_BUILD:
            part = parts[st.built]
            out = self.ask("build_part", part=part)
            empty = stubs(out.get("files"))
            if empty:                                  # placeholders never pass; ask once more, saying which
                self.log(f"placeholder code in {'; '.join(empty)}; asked again")
                out = self.ask("build_part", part=part, problem="these functions have no real body: "
                               + "; ".join(empty) + ". Write the code that computes the result.")
            done = [f for p in parts[:st.built] for f in p["files"]]
            wrote = self.apply(out.get("files"), keep=done)
            own = {self._key(f) for f in part["files"]}
            if not own & {self._key(f) for f in wrote}:   # wrote other parts' files instead of its own: ask once more
                self.log(f"part {part['name']} did not write {', '.join(part['files'])}; asked again")
                out = self.ask("build_part", part=part, problem="write the file " + ", ".join(part["files"])
                               + " itself; the files of earlier parts are finished and may not be changed.")
                wrote += self.apply(out.get("files"), keep=done)
            self.log(f"part {part['name']}: wrote {', '.join(wrote) or 'nothing'}")
            self.event("part_candidate_ready")
        elif stage in (Stage.PART_TEST, Stage.JOIN_TEST, Stage.WHOLE_TEST):
            if stage == Stage.PART_TEST:
                isolated = st.repair_from in (Stage.JOIN_TEST, Stage.WHOLE_TEST)
                mods = self.part_tests(st.built if isolated else st.built + 1)
                mods = mods if isolated else mods[-1:]
            elif stage == Stage.JOIN_TEST:
                mods = self.part_tests(st.join_width) + [self.join_test(st.join_width)]
            else:
                mods = self.part_tests(len(parts)) + [self.join_test(w) for w in range(2, len(parts) + 1)]
            ok, tail = self.run_tests(mods)
            if ok and stage == Stage.WHOLE_TEST:
                ok, tail = self.acceptance()
            self.extra["results"].append({"stage": stage.value, "tests": mods, "ok": ok})
            self.extra["last_error"] = "" if ok else tail
            if stage == Stage.WHOLE_TEST:           # kept until the whole program passes, so a re-join sees it
                self.extra["whole_error"] = "" if ok else tail
            self.log(f"{'GREEN' if ok else 'FAILED'}: {' '.join(mods)}")
            self.event(overnight._GREEN[stage] if ok else "tests_failed")
        elif stage == Stage.PART_FIX:
            focus = parts[min(st.built, len(parts) - 1)] if st.repair_from in (None, Stage.PART_TEST) else None
            if focus and st.repairs == self.max_repairs - 1 and not self.extra.get(f"disputed:{focus['test']}") \
                    and GENERATED not in self._read(focus["test"]):
                # last repair left: a test the model wrote can itself be wrong. One second look at it against
                # the SPEC, with the failure; any change is logged and the rewritten test must still parse.
                self.extra[f"disputed:{focus['test']}"] = True
                review = self.ask("review_tests", tests={focus["test"]: self._read(focus["test"])},
                                  error=self.extra["last_error"])
                fixed = {k: v for k, v in (review.get("files") or {}).items()
                         if str(k).replace("\\", "/") == focus["test"] and _parses(v)}
                why = (test_problems([focus], {focus["test"]: next(iter(fixed.values()))}, self._read(SPEC))
                       or self.dry_run([focus], {focus["test"]: next(iter(fixed.values()))})) if fixed else ""
                if why:
                    self.log(f"test revision ignored, it fails the plan checks: {why[:300]}")
                elif fixed:
                    self.apply(fixed, allow_tests=True)
                    self.approve([focus["test"]])
                    self.log(f"test revised after repeated failures: {focus['test']}")
                    self.commit(f"revise {focus['test']} against the SPEC")
            target = focus or {"files": [f for p in parts for f in p["files"]]}
            out = self.ask("fix", error=self.extra["last_error"], part=target)
            empty = stubs(out.get("files"))
            if empty:
                self.log(f"placeholder code in {'; '.join(empty)}; asked again")
                out = self.ask("fix", error=self.extra["last_error"], part=target, problem="these functions have "
                               "no real body: " + "; ".join(empty) + ". Write the code that computes the result.")
            done = [f for i, p in enumerate(parts[:st.built]) for f in p["files"]] if focus else []
            self.log(f"repair {st.repairs + 1}: wrote {', '.join(self.apply(out.get('files'), keep=done)) or 'nothing'}")
            self.event("part_repair_ready")
        elif stage == Stage.COMMIT:
            label = (f"part {parts[st.built]['name']} green" if st.pending_check == Stage.PART_TEST
                     else f"parts 1-{st.join_width} joined and green")
            if st.pending_check == Stage.JOIN_TEST:
                self.approve([self.join_test(st.join_width)])   # a passed join test is now a judge too
            head = self.commit(label)
            if head:
                self.extra["green"] = head
                self.log(f"checkpoint {head[:8]}: {label}")
                self.event("checkpoint_verified")
            else:
                self.log("git commit failed; stopping")
                self.event("stop_requested")
        elif stage == Stage.REVIEW:
            self.write_map()                   # re-read point: the next task gets a fresh MAP
            self.event("review_complete")
        elif stage == Stage.JOIN:
            w = st.join_width
            whole = next((self._read(p["test"]) for p in parts if GENERATED in self._read(p["test"])), "")
            tried = self.extra.setdefault("acceptance_join", [])
            if whole and w not in tried:
                tried.append(w)
                # Trial 9: all four parts were green and the real program already passed the SPEC's own
                # acceptance lines, but the model's join tests kept failing and its join rewrote green parts
                # until the run rolled back. The acceptance run uses every part together, so it is the join
                # test; the model is asked to join only if that check fails.
                self._write(self.join_test(w), whole)
                self.log(f"join 1-{w}: checked by the SPEC's acceptance lines (the whole program)")
                self.event("join_candidate_ready")
                self._save()
                return self.state.stage
            out = self.ask("join", parts=parts[:w], join_test=self.join_test(w),
                           error=self.extra["last_error"] or self.extra.get("whole_error", ""))
            self.log(f"join 1-{w}: wrote {', '.join(self.apply(out.get('files'))) or 'nothing'}")
            self.event("join_candidate_ready")
        elif stage == Stage.ROLLBACK:
            green = self.extra.get("green")
            # the run's own project folder only: back to the last green commit, dropping the failed attempt
            if green and self.git("reset", "-q", "--hard", green)[0] == 0 and self.git("clean", "-fdq")[0] == 0:
                self.log(f"too many failed repairs: rolled back to {green[:8]}")
                self.event("baseline_verified")
            else:
                self.log("too many failed repairs and no green commit to roll back to")
                self.event("recovery_blocked")
        elif stage == Stage.REPORT:
            self.write_report()
            self.event("report_saved")
        self._save()
        return self.state.stage

    def run(self, hours=8.0):
        """Loop until DONE or the time limit; safe to call again after a crash (resumes from state.json)."""
        overnight._require_enabled()
        deadline = time.time() + hours * 3600
        while self.state.stage != Stage.DONE:
            if time.time() > deadline and self.state.stage != Stage.REPORT:
                self.log("time limit reached")
                self.event("stop_requested")
                self._save()
            try:
                self.step()
            except WorkerDown:
                self.log("the model is not answering; stopping and writing the report")
                self.extra["last_error"] = self.extra.get("last_error") or "the model stopped answering"
                self.event("stop_requested")
                self._save()
        return self.state

    def write_report(self):
        parts = self.plan().get("parts", [])
        st, res = self.state, self.extra.get("results", [])
        whole = [r for r in res if r["stage"] == "whole_test"]
        finished = bool(whole and whole[-1]["ok"])
        lines = [f"# Overnight report: {os.path.basename(self.dir)}", "",
                 f"Result: {'all tests green' if finished else 'not finished'}. "
                 f"Parts built {st.built} of {len(parts)}, joined {st.joined}. "
                 f"Last green commit: {(self.extra.get('green') or 'none')[:8]}.", "", "## Parts"]
        lines += [f"- {'done' if i < st.built else 'not done'}: {p['name']} ({p['test']})" for i, p in enumerate(parts)]
        revised = [k.split(":", 1)[1] for k in self.extra if k.startswith("disputed:")]
        if revised:
            lines += ["", "## Tests the model was allowed to revise once (check these by hand)"]
            lines += [f"- {t}" for t in revised]
        lines += ["", "## Test runs (latest last)"]
        lines += [f"- {r['stage']}: {'green' if r['ok'] else 'FAILED'} - {' '.join(r['tests'])}" for r in res[-15:]]
        if self.extra.get("last_error"):
            lines += ["", "## Still broken", "```", self.extra["last_error"][-1500:], "```"]
        self._write(REPORT, "\n".join(lines) + "\n")


# ----- the model as worker -----
FILE_BLOCK = re.compile(r"^=== FILE: (?P<path>[^\n=]+?) ===\n(?P<body>.*?)^=== END ===", re.M | re.S)
PLAN_BLOCK = re.compile(r"=== PLAN ===\s*(\{.*?\})\s*=== END ===", re.S)
RULES = ("Reply ONLY with file blocks, each exactly like this:\n=== FILE: relative/path.py ===\n<whole file>\n"
         "=== END ===\nOne block per file you change, whole files only, standard library only. You may add one "
         "line `NOTE: ...` for a decision worth remembering.")


# A worked example (trials 5-7: the 9B model wrote placeholder text like "message: count occurrences" for
# parts after the first). A tiny complete part shows what "real code that passes its test" means.
EXAMPLE = ("EXAMPLE of a good answer for a part 'words' (interface: count_words(text) -> dict word -> count) whose "
           "test does `self.assertEqual(count_words('a b a'), {'a': 2, 'b': 1})`:\n=== FILE: words.py ===\n"
           '"""Word counting."""\nfrom collections import Counter\n\n\ndef count_words(text):\n'
           "    return dict(Counter(text.split()))\n=== END ===\nEvery function has a real body that computes the "
           "answer from its arguments. Never pass, ..., TODO, or text that only describes the output.\n")


def stubs(files):
    """Functions in the worker's .py files whose body is a placeholder: pass, ..., raise NotImplementedError,
    or a return of a constant string (trial 7's report part returned fixed text). Returns 'file: f, g' items."""
    found = []
    for rel, text in (files or {}).items():
        if not str(rel).endswith(".py") or str(rel).replace("\\", "/").startswith("tests/"):
            continue
        try:
            tree = ast.parse(str(text))
        except SyntaxError:
            continue
        bad = []
        for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            body = [b for b in fn.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant)
                                                and isinstance(b.value.value, str))]
            empty = not body or all(isinstance(b, ast.Pass) or (isinstance(b, ast.Expr) and isinstance(
                b.value, ast.Constant) and b.value.value is Ellipsis) for b in body)
            raises = len(body) == 1 and isinstance(body[0], ast.Raise) and "NotImplementedError" in ast.dump(body[0])
            const = (len(body) == 1 and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Constant)
                     and isinstance(body[0].value.value, str) and fn.args.args)
            if empty or raises or const:
                bad.append(fn.name)
        if bad:
            found.append(f"{rel}: {', '.join(bad)}")
    return found


def _modules(files):
    """Importable module names for a part's files: app.py -> app, pkg/x.py -> pkg.x and x."""
    out = set()
    for f in files:
        f = str(f).replace("\\", "/")
        if f.endswith(".py"):
            dotted = f[:-3].replace("/", ".")
            out |= {dotted, dotted.rsplit(".", 1)[-1], dotted.removesuffix(".__init__")}
    return out


def _imports(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def failures_summary(output, limit=8):
    """'test name: last error line' for each failed test in unittest output, short enough for a prompt."""
    lines = []
    for block in re.split(r"^={20,}\s*$", output, flags=re.M)[1:]:
        head = re.search(r"^(FAIL|ERROR): (\S+)", block, re.M)
        body = [ln for ln in re.split(r"^-{20,}\s*$", block, flags=re.M)[1].splitlines() if ln.strip()] \
            if re.search(r"^-{20,}\s*$", block, re.M) else []
        if head:
            lines.append(f"- {head.group(2)}: {(body[-1].strip() if body else head.group(1))[:200]}")
    return "\n".join(lines[:limit]) or "\n".join(output.strip().splitlines()[-6:])


def acceptance_scripts(spec):
    """The .py files the SPEC's acceptance checks run (`- run: python summarize.py sample.log`)."""
    m = re.search(r"^## Acceptance\s*$(.*?)(?=^## |\Z)", spec or "", re.M | re.S)
    if not m:
        return []
    return re.findall(r"^\s*-\s*run:\s*(?:python3?|py)\s+(?:-\w+\s+)*([\w./\\-]+\.py)\b", m.group(1), re.M)


def acceptance_checks(spec):
    """[(command, [expected strings])] from the SPEC's ## Acceptance block, in order."""
    m = re.search(r"^## Acceptance\s*$(.*?)(?=^## |\Z)", spec or "", re.M | re.S)
    checks = []
    for kind, value in re.findall(r"^\s*-\s*(run|expect):\s*(.+?)\s*$", m.group(1) if m else "", re.M):
        if kind == "run":
            checks.append((value, []))
        elif checks:
            checks[-1][1].append(value)
    return checks


GENERATED = "Written by the supervisor from SPEC.md's Acceptance section, not by the model."
ACCEPTANCE_TEST = '''"""{marker}"""
import importlib.util
import os
import subprocess
import sys
import unittest

if importlib.util.find_spec({module!r}) is None:       # before the part exists this test can't pass
    raise ModuleNotFoundError("No module named {module!r}")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKS = {checks!r}


class AcceptanceTest(unittest.TestCase):
    def test_spec_acceptance(self):
        for command, expects in CHECKS:
            args = command.split()
            if args[0] in ("python", "python3", "py"):
                args[0] = sys.executable
            r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=60)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, command + " failed:\\n" + out[-800:])
            for value in expects:
                self.assertIn(value, out, command + " should print " + repr(value))


if __name__ == "__main__":
    unittest.main()
'''


def acceptance_test(spec, part):
    """The test for the part that owns the script the SPEC's acceptance lines run, written from those lines.
    Trial 8's model-written CLI test mocked the very module it was meant to test, and most of its test methods
    were only comments and `pass`, so the last part could never be judged fairly. Returns None for other parts."""
    files = {str(f).replace("\\", "/") for f in part.get("files", [])}
    checks, script = [], None
    for command, expects in acceptance_checks(spec):
        m = re.match(r"(?:python3?|py)\s+(?:-\w+\s+)*([\w./\\-]+\.py)\b", command)
        if m and m.group(1).replace("\\", "/") in files:
            checks.append((command, expects))
            script = script or m.group(1).replace("\\", "/")
    if not checks or not script:
        return None
    module = script[:-3].replace("/", ".")
    return ACCEPTANCE_TEST.format(marker=GENERATED, module=module, checks=checks)


def empty_tests(text, mods=()):
    """Problems that make a test file check nothing: test methods with no assertion at all, or a mock that
    replaces the part's own module (trial 8: patch('summarize.run_summary'), patch.dict('sys.modules', ...))."""
    try:
        tree = ast.parse(str(text))
    except SyntaxError:
        return []
    problems = []
    hollow = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and n.name.startswith("test")]:
        checks = [n for n in ast.walk(fn) if isinstance(n, ast.Assert) or (
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and (n.func.attr.startswith("assert") or n.func.attr == "fail"))]
        if not checks:
            hollow.append(fn.name)
    if hollow:
        problems.append(f"these tests check nothing (no assert): {', '.join(hollow)}")
    for mod in mods:
        if re.search(r"""patch(?:\.object)?\(\s*['"]%s[.'"]""" % re.escape(mod), str(text)) or \
                re.search(r"""sys\.modules['"]?\s*,\s*\{\s*['"]%s['"]""" % re.escape(mod), str(text)):
            problems.append(f"it mocks {mod}, the code it should test; call the real code instead")
            break
    return problems


def test_problems(parts, tests, spec=""):
    """Plan checks that need no model (trial 3 put the code inside its own test, so it tested nothing):
    a part's code and test are different files, the test imports the part's code, it doesn't define its own
    copy of the interface. (The acceptance scripts may come from the join step, so they are named in the
    join prompt instead of being required of a part.)"""
    problems = []
    for p in parts:
        files = [str(f).replace("\\", "/") for f in p.get("files", [])]
        if any(f.startswith("tests/") or f == p["test"] for f in files):
            problems.append(f"Part '{p['name']}' lists a test file as its code; put the code in its own file "
                            "(the one the SPEC names) and keep tests under tests/")
            continue
        if GENERATED in str(tests.get(p["test"], "")):
            continue                     # written from the SPEC's acceptance lines by the supervisor itself
        try:
            tree = ast.parse(str(tests.get(p["test"], "")))
        except SyntaxError:
            continue
        mods = _modules(files)
        problems += [f"{p['test']}: {x}" for x in empty_tests(tests.get(p["test"], ""), sorted(mods))]
        # Trial 11: src/run_study.py tested with `from run_study import ...`, which can't import from the project
        # folder, so the part failed every repair. A file in a folder is imported by its dotted path, unless the
        # test puts that folder on sys.path itself.
        dotted = {str(f)[:-3].replace("/", ".").removesuffix(".__init__") for f in files if str(f).endswith(".py")}
        usable = mods if "sys.path" in str(tests.get(p["test"], "")) else dotted
        if dotted and not any(i in usable or i.split(".")[0] in usable or any(d.startswith(i + ".") for d in dotted)
                              for i in _imports(tree)):
            problems.append(f"{p['test']} never imports the part's code ({', '.join(sorted(files))}) in a way "
                            f"that works from the project folder; import it as `from {sorted(dotted)[0]} import ...`")
        wanted = set(re.findall(r"([A-Za-z_]\w*)\s*\(", p.get("interface", "")))
        copies = sorted(n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
                        and n.name in wanted)
        if copies:
            problems.append(f"{p['test']} defines its own {', '.join(copies)}; the test must call the real code")
    return "; ".join(problems)


MAP_BUDGET = 2000          # characters of MAP.md the worker sees (prompt_for cuts the map at 2000)


def _signature(fn):
    args = [a.arg for a in fn.args.posonlyargs + fn.args.args if a.arg not in ("self", "cls")]
    if fn.args.vararg:
        args.append("*" + fn.args.vararg.arg)
    args += [a.arg + "=" for a in fn.args.kwonlyargs]
    return f"{fn.name}({', '.join(args)})"


def build_map(entries, budget=MAP_BUDGET):
    """entries: [(relative path, source)]. Returns MAP.md text, ranked by how many project files import each one."""
    infos, modules = [], {}
    for rel, src in entries:
        mod = rel[:-3].replace("/", ".")
        modules[mod] = rel
        modules.setdefault(mod.rsplit(".", 1)[-1], rel)
        try:
            tree = ast.parse(src)
        except SyntaxError as exc:
            infos.append({"rel": rel, "line": f"- {rel}: does not parse ({exc.__class__.__name__})", "imports": set()})
            continue
        doc = (ast.get_docstring(tree) or "").split("\n")[0][:100]
        defs = []
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_"):
                defs.append(_signature(n))
            elif isinstance(n, ast.ClassDef) and not n.name.startswith("_"):
                methods = [_signature(m) for m in n.body if isinstance(m, ast.FunctionDef) and
                           (not m.name.startswith("_") or m.name == "__init__")]
                defs.append(f"class {n.name}" + (f" [{', '.join(methods)}]" if methods else ""))
        line = f"- {rel}" + (f": {doc}" if doc else "") + (f" [{'; '.join(defs)}]" if defs else "")
        infos.append({"rel": rel, "line": line, "imports": _imports(tree)})
    used_by = {i["rel"]: 0 for i in infos}
    for i in infos:
        for imp in i["imports"]:
            target = modules.get(imp) or modules.get(imp.split(".")[0])
            if target and target != i["rel"]:
                used_by[target] = used_by.get(target, 0) + 1
    ranked = sorted(infos, key=lambda i: (i["rel"].startswith("tests/"), -used_by[i["rel"]], i["rel"]))
    out, left = ["# MAP (regenerated after each checkpoint; most-used files first)", ""], []
    size = sum(len(x) + 1 for x in out)
    for i in ranked:
        line = i["line"] + (f" (used by {used_by[i['rel']]})" if used_by[i["rel"]] else "")
        if size + len(line) + 1 <= budget - 200 or not out[2:]:
            out.append(line)
            size += len(line) + 1
        else:
            left.append(i["rel"])
    if left:
        out += ["", "Also in the project (open them if the task needs them): " + ", ".join(left)]
    return "\n".join(out)[:budget * 2] + "\n"


def _cut(text, n):
    return text if len(text) <= n else text[:n] + "\n[...cut...]"


def _parses(text):
    try:
        ast.parse(str(text))
        return True
    except SyntaxError:
        return False


def prompt_for(task):
    """The small, self-contained prompt for one task: the model never sees the whole project."""
    spec, map_ = _cut(task.get("spec", ""), 3000), _cut(task.get("map", ""), 2000)
    files = "\n\n".join(f"--- {k} ---\n{_cut(v, 4000)}" for k, v in (task.get("files") or {}).items() if v)
    kind = task["kind"]
    if kind == "plan":
        return (f"SPEC:\n{spec}\n\nSplit this into 2-6 small parts that can each be built and tested alone. "
                "First a plan block:\n=== PLAN ===\n{\"parts\": [{\"name\": \"...\", \"files\": [\"x.py\"], "
                "\"test\": \"tests/test_x.py\", \"interface\": \"func(args) -> result\"}]}\n=== END ===\n"
                "Then a file block for tests/__init__.py (empty) and for each part's unittest file, testing "
                "only that part's interface. Cover every numbered requirement in the SPEC with some part, and use "
                "the exact file names the SPEC gives. Write NO code files now, only tests.\n"
                + (f"PROBLEM WITH YOUR LAST REPLY: {task['problem']}\n" if task.get("problem") else "") + RULES)
    if kind == "review_tests":
        tests = "\n\n".join(f"--- {k} ---\n{_cut(v, 4000)}" for k, v in task["tests"].items())
        failed = (f"The code keeps failing them like this:\n{_cut(task['error'], 2000)}\nA test that contradicts "
                  "itself (for example a key that must exist in one test and be missing in another) or the SPEC "
                  "must be fixed; a test that is right must stay as it is.\n\n" if task.get("error") else "")
        return (f"SPEC:\n{spec}\n\nThese tests were written before the code:\n{tests}\n\n{failed}Check every assertion "
                "against the SPEC. If an assertion expects something the SPEC does not say, or contradicts it (for "
                "example a value the SPEC says to skip), reply with the whole corrected test file in a file block. "
                "If every test agrees with the SPEC, reply with the single word OK.\n" + RULES)
    head = f"SPEC (excerpt):\n{spec}\n\nMAP of the project:\n{map_}\n\n"
    if kind == "build_part":
        p = task["part"]
        return (head + f"Build part '{p['name']}' in {', '.join(p['files'])}. Interface: {p.get('interface', '')}. "
                f"Its test is {p['test']} (you can't change it); your code must pass it exactly as written, "
                "including names, arguments and return types:\n"
                f"--- {p['test']} ---\n{_cut(task.get('test_text', ''), 4000)}\n\n"
                f"Current files (keep every working function already in them):\n{files or '(none yet)'}\n\n"
                + (f"PROBLEM WITH YOUR LAST ANSWER: {task['problem']}\n\n" if task.get("problem") else "")
                + EXAMPLE + RULES)
    if kind == "fix":
        test = (f"The test it must pass (read-only):\n--- {task['part'].get('test')} ---\n"
                f"{_cut(task['test_text'], 4000)}\n\n" if task.get("test_text") else "")
        return (head + f"The tests failed:\n{_cut(task.get('error', ''), 2500)}\n\n{test}Files you may change:\n{files}\n\n"
                "Fix the code (not the tests). Keep every working function already in the files.\n"
                + (f"PROBLEM WITH YOUR LAST ANSWER: {task['problem']}\n" if task.get("problem") else "")
                + EXAMPLE + RULES)
    if kind == "join":
        names = ", ".join(p["name"] for p in task["parts"])
        scripts = acceptance_scripts(task.get("spec", ""))
        return (head + f"Join the parts {names} into one working program and write {task['join_test']}, a "
                f"unittest that checks they work together.\n"
                + (f"The SPEC's acceptance checks run {', '.join(scripts)}: make sure it exists and runs "
                   "from the command line.\n" if scripts else "")
                + (f"Last failure:\n{_cut(task['error'], 1500)}\n" if task.get("error") else "")
                + f"\nFiles:\n{files}\n\n" + RULES)
    raise ValueError(kind)


def parse_reply(text):
    out = {"files": {m.group("path").strip(): m.group("body") for m in FILE_BLOCK.finditer(text or "")}}
    m = PLAN_BLOCK.search(text or "")
    if m:
        out["parts"] = llm.rescue_json(m.group(1)).get("parts", [])
    note = re.search(r"^NOTE:\s*(.+)$", text or "", re.M)
    if note:
        out["note"] = note.group(1).strip()[:300]
    return out


PLAN_SCHEMA = {"type": "object", "required": ["parts"], "properties": {"parts": {"type": "array", "minItems": 1,
               "items": {"type": "object", "required": ["name", "files", "test", "interface"], "properties": {
                   "name": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}},
                   "test": {"type": "string"}, "interface": {"type": "string"}}}}}}
FENCE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


def plan_only_prompt(task):
    return (f"SPEC:\n{_cut(task.get('spec', ''), 3000)}\n\nSplit this into 2-6 small parts that can each be built "
            "and tested alone. For each part give: name, the ONE code file it owns (a different file for every "
            "part; the last part owns the file the SPEC runs and imports the others), its unittest file under "
            "tests/ (tests/test_<name>.py), and its interface: each function's name, arguments, and what it returns "
            "with one example value, e.g. count_levels(entries) -> {'ERROR': 2, 'INFO': 1}. Cover every numbered "
            "requirement. Answer only with the JSON."
            + (f"\nPROBLEM WITH YOUR LAST ANSWER: {task['problem']}" if task.get("problem") else ""))


def part_test_prompt(task, part, all_parts):
    others = "; ".join(f"{p['name']}: {p.get('interface', '')}" for p in all_parts if p is not part)
    return (f"SPEC:\n{_cut(task.get('spec', ''), 3000)}\n\nWrite ONLY the unittest file {part['test']} for the part "
            f"'{part['name']}' (code in {', '.join(part['files'])}; interface: {part.get('interface', '')}). "
            f"Other parts, not tested here: {others or 'none'}. Import from the part's module, test only what the "
            "SPEC says, standard library only. No code for the part itself.\n" + RULES)


def single_file(reply, path):
    """A small model often answers with one ```python block instead of a file block: accept it for path."""
    out = parse_reply(reply)
    if path not in out["files"]:
        m = FENCE.search(reply or "")
        if m and not out["files"]:
            out["files"][path] = m.group(1)
    return out


def model_worker(ask, ask_json=None):
    """ask(prompt) -> reply text; e.g. lambda p: llm.ask(OLLAMA, MODEL, p, think=True).
    ask_json(prompt, schema) -> dict, when the model server can force JSON (Ollama's `format`): the plan is
    then asked for as JSON alone and each part's test file in its own small call, which a 9B model manages
    far more reliably than one reply holding a plan block plus several files (real trials 2-4)."""
    def work(task):
        kind = task["kind"]
        if kind == "plan" and ask_json:
            try:
                parts = (ask_json(plan_only_prompt(task), PLAN_SCHEMA) or {}).get("parts") or []
            except (ValueError, RuntimeError, OSError):
                parts = []
            files = {"tests/__init__.py": ""}
            for part in parts:
                if isinstance(part, dict) and part.get("test"):
                    files.update(single_file(ask(part_test_prompt(task, part, parts)), part["test"])["files"])
            return {"parts": parts, "files": files}
        reply = ask(prompt_for(task))
        target = (task.get("part") or {}).get("files") or []
        return single_file(reply, target[0]) if kind in ("build_part", "fix") and len(target) == 1 else \
            parse_reply(reply)
    return work


def ollama_json(base, model, prompt, schema, timeout=600):
    """Read a structured plan, with recovery for older local model servers."""
    return llm.rescue_json(llm.ask(base, model, prompt, schema=schema, timeout=timeout))


if __name__ == "__main__":       # python -m core.overnight_run <project folder> [hours]   (needs JARVIS_OVERNIGHT=1)
    import jarvis as E
    folder, hours = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
    worker = model_worker(lambda p: llm.ask(E.OLLAMA, E.MODEL, p, think=True),
                          lambda p, schema: ollama_json(E.OLLAMA, E.MODEL, p, schema))
    print(Supervisor(folder, worker).run(hours).stage.value, "- see", os.path.join(folder, REPORT))
