"""Overnight supervisor (phase 10) with a scripted worker standing in for the model: plan with tests first,
build parts, a failing part gets repaired, parts are joined and tested together, git checkpoints, MAP,
resume after a crash, rollback after too many failed repairs, and refused writes."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from tests.overnight_env import temporary_env
from unittest.mock import patch


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()

from core import overnight_run
from core.overnight import Stage

SPEC = "# Tiny text tool\nBuild add() and shout(), then label(n) = shout(str(add(n, 1))).\n\n## Answers\n- Python only.\n"
PARTS = [{"name": "math", "files": ["mathlib.py"], "test": "tests/test_math.py", "interface": "add(a, b) -> int"},
         {"name": "text", "files": ["textlib.py"], "test": "tests/test_text.py", "interface": "shout(s) -> str"}]
TESTS = {
    "tests/__init__.py": "",
    "tests/test_math.py": "import unittest\nfrom mathlib import add\n\nclass T(unittest.TestCase):\n"
                          "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n",
    "tests/test_text.py": "import unittest\nfrom textlib import shout\n\nclass T(unittest.TestCase):\n"
                          "    def test_shout(self):\n        self.assertEqual(shout('hi'), 'HI!')\n",
}
GOOD = {"mathlib.py": '"""Numbers."""\n\ndef add(a, b):\n    return a + b\n',
        "textlib.py": '"""Text."""\n\ndef shout(s):\n    return s.upper() + "!"\n'}
JOIN = {"app.py": '"""Joined app."""\nfrom mathlib import add\nfrom textlib import shout\n\n'
                  'def label(n):\n    return shout(str(add(n, 1)))\n',
        "tests/test_join_2.py": "import unittest\nfrom app import label\n\nclass T(unittest.TestCase):\n"
                                "    def test_label(self):\n        self.assertEqual(label(1), '2!')\n"}


class ScriptedWorker:
    """Returns canned answers; `bad_text` makes the text part wrong for that many attempts."""
    def __init__(self, bad_text=0, crash_after=None):
        self.bad_text, self.calls, self.crash_after = bad_text, [], crash_after

    def __call__(self, task):
        self.calls.append(task["kind"])
        if self.crash_after is not None and len(self.calls) > self.crash_after:
            raise KeyboardInterrupt("simulated crash")
        if task["kind"] == "plan":
            return {"parts": PARTS, "files": TESTS, "note": "two parts, tests first"}
        if task["kind"] == "join":
            return {"files": JOIN}
        if task["kind"] == "review_tests":
            return {"note": "tests agree with the SPEC"}
        name = task["part"]["files"][0] if task.get("part") else "textlib.py"
        if name == "textlib.py" and self.bad_text > 0:
            self.bad_text -= 1
            return {"files": {"textlib.py": "def shout(s):\n    return s\n",
                              "tests/test_text.py": "# the worker tries to weaken its test\n"}}
        return {"files": {name: GOOD[name]}}


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(temporary_env("JARVIS_OVERNIGHT", "1"))
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "SPEC.md"), "w", encoding="utf-8") as f:
            f.write(SPEC)

    def git_log(self):
        return subprocess.run(["git", "log", "--format=%s"], cwd=self.dir, capture_output=True, text=True).stdout

    def test_full_night_with_one_repair(self):
        w = ScriptedWorker(bad_text=1)
        st = overnight_run.Supervisor(self.dir, w).run(hours=1)
        self.assertEqual(st.stage, Stage.DONE)
        report = read(self.dir, "MORNING.md")
        self.assertIn("all tests green", report)
        self.assertIn("fix", w.calls)
        # the weakened test was refused: the part test is the plan's version
        self.assertIn("assertEqual(shout('hi'), 'HI!')", read(self.dir, "tests", "test_text.py"))
        self.assertIn("refused write to 'tests/test_text.py'", read(self.dir, "LOG.md"))
        log = self.git_log()
        for msg in ("plan and part tests", "part math green", "part text green", "parts 1-2 joined and green"):
            self.assertIn(msg, log)
        self.assertIn("mathlib.py: Numbers. [add(a, b)]", read(self.dir, "MAP.md"))

    def test_resume_after_a_crash(self):
        with self.assertRaises(KeyboardInterrupt):
            overnight_run.Supervisor(self.dir, ScriptedWorker(crash_after=2)).run(hours=1)
        saved = json.loads(read(self.dir, "state.json"))["state"]["stage"]
        self.assertNotEqual(saved, "done")
        w = ScriptedWorker()
        st = overnight_run.Supervisor(self.dir, w).run(hours=1)       # a fresh process picks up from state.json
        self.assertEqual(st.stage, Stage.DONE)
        self.assertNotIn("plan", w.calls)                            # the plan was not redone

    def test_rollback_after_too_many_repairs(self):
        st = overnight_run.Supervisor(self.dir, ScriptedWorker(bad_text=99), max_repairs=2).run(hours=1)
        self.assertEqual(st.stage, Stage.DONE)
        report = read(self.dir, "MORNING.md")
        self.assertIn("not finished", report)
        self.assertIn("Still broken", report)
        self.assertIn("rolled back", read(self.dir, "LOG.md"))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "textlib.py")))   # back to "part math green"

    def test_open_questions_stop_before_any_work(self):
        with open(os.path.join(self.dir, "SPEC.md"), "a", encoding="utf-8") as f:
            f.write("?? Which database should it use?\n")
        w = ScriptedWorker()
        st = overnight_run.Supervisor(self.dir, w).run(hours=1)
        self.assertEqual((st.stage, w.calls), (Stage.DONE, []))

    def test_writes_outside_the_project_are_refused(self):
        sup = overnight_run.Supervisor(self.dir, ScriptedWorker())
        outside = os.path.join(os.path.dirname(self.dir), "evil.txt")
        wrote = sup.apply({"../evil.txt": "x", outside: "x", "C:/Windows/x.txt": "x", ".git/config": "x",
                           "state.json": "{}", "ok/inner.py": "x = 1\n"})
        self.assertEqual(wrote, ["ok/inner.py"])
        self.assertFalse(os.path.exists(outside))

    def test_model_down_is_retried_then_reported(self):
        calls = []

        def flaky(task):
            calls.append(task["kind"])
            if len(calls) <= 2:
                raise RuntimeError("Ollama said: tokenize timed out")      # seen on 12 Dec while the model loaded
            return ScriptedWorker()(task)
        sup = overnight_run.Supervisor(self.dir, flaky)
        sup.retry_wait = 0
        self.assertEqual(sup.run(hours=1).stage, Stage.DONE)
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))
        sup2 = overnight_run.Supervisor(tempfile.mkdtemp(), lambda t: (_ for _ in ()).throw(RuntimeError("down")))
        self.addCleanup(shutil.rmtree, sup2.dir, True)
        with open(os.path.join(sup2.dir, "SPEC.md"), "w", encoding="utf-8") as f:
            f.write(SPEC)
        sup2.retry_wait = 0
        self.assertEqual(sup2.run(hours=1).stage, Stage.DONE)
        self.assertIn("not answering", read(sup2.dir, "LOG.md"))

    def test_acceptance_checks_from_spec_and_plan_writes_tests_only(self):
        with open(os.path.join(self.dir, "SPEC.md"), "a", encoding="utf-8") as f:
            f.write("\n## Acceptance\n- run: python app.py\n- expect: 2!\n")
        seen = []

        def worker(task):
            seen.append(task["kind"])
            if task["kind"] == "plan":                      # also tries to sneak code in at plan time
                return {"parts": PARTS, "files": dict(TESTS, **{"mathlib.py": GOOD["mathlib.py"]})}
            if task["kind"] in ("fix", "join") and "Acceptance check failed" in task.get("error", ""):
                return {"files": {"app.py": JOIN["app.py"] + "\nif __name__ == '__main__':\n    print(label(1))\n",
                                  **({"tests/test_join_2.py": JOIN["tests/test_join_2.py"]} if task["kind"] == "join" else {})}}
            return ScriptedWorker()(task)
        st = overnight_run.Supervisor(self.dir, worker).run(hours=1)
        self.assertEqual(st.stage, Stage.DONE)
        log = read(self.dir, "LOG.md")
        self.assertIn("plan step may write tests only, inside the project; ignored 'mathlib.py'", log)
        self.assertIn("fix", seen)                           # app.py printed nothing until the repair
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))

    def test_bad_plan_is_asked_again_with_the_reason(self):
        tasks = []

        def worker(task):
            tasks.append(task)
            if task["kind"] == "plan" and len(tasks) == 1:
                return {"files": TESTS}                      # no PLAN block, as the real model did once
            return ScriptedWorker()(task)
        self.assertEqual(overnight_run.Supervisor(self.dir, worker).run(hours=1).stage, Stage.DONE)
        self.assertIn("no parts", tasks[1]["problem"])
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))

    def test_one_part_plan_for_a_numbered_spec_is_split_and_tests_reviewed(self):
        with open(os.path.join(self.dir, "SPEC.md"), "a", encoding="utf-8") as f:
            f.write("\n1. add numbers\n2. shout text\n")
        tasks = []
        wrong = TESTS["tests/test_text.py"].replace("'HI!'", "'HI'")      # contradicts the SPEC's shout

        def worker(task):
            tasks.append(task)
            if task["kind"] == "plan" and len(tasks) == 1:     # one part, as the real model did in trial 1
                return {"parts": PARTS[:1], "files": TESTS}
            if task["kind"] == "plan":
                return {"parts": PARTS, "files": dict(TESTS, **{"tests/test_text.py": wrong})}
            if task["kind"] == "review_tests":
                self.assertIn("'HI'", task["tests"]["tests/test_text.py"])
                return {"files": {"tests/test_text.py": TESTS["tests/test_text.py"], "mathlib.py": "x = 1\n"}}
            return ScriptedWorker()(task)
        self.assertEqual(overnight_run.Supervisor(self.dir, worker).run(hours=1).stage, Stage.DONE)
        self.assertIn("at least 2 parts", tasks[1]["problem"])
        log = read(self.dir, "LOG.md")
        self.assertIn("test review changed: tests/test_text.py", log)
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))

    def test_a_wrong_test_gets_one_second_look_before_the_last_repair(self):
        wrong = TESTS["tests/test_text.py"].replace("'HI!'", "'HI?'")   # no SPEC says '?': unpassable
        seen = []

        def worker(task):
            seen.append(task["kind"])
            if task["kind"] == "plan":
                return {"parts": PARTS, "files": dict(TESTS, **{"tests/test_text.py": wrong})}
            if task["kind"] == "review_tests" and task.get("error"):
                return {"files": {"tests/test_text.py": TESTS["tests/test_text.py"]}}
            return ScriptedWorker()(task)
        self.assertEqual(overnight_run.Supervisor(self.dir, worker, max_repairs=3).run(hours=1).stage, Stage.DONE)
        self.assertIn("test revised after repeated failures: tests/test_text.py", read(self.dir, "LOG.md"))
        self.assertEqual(seen.count("review_tests"), 2)                 # the plan review, then one dispute
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))

    def test_disabled_unless_switched_on(self):
        with temporary_env("JARVIS_OVERNIGHT", "0"):
            with self.assertRaises(RuntimeError):
                overnight_run.Supervisor(self.dir, ScriptedWorker()).run(hours=1)


class ModelWorkerTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(temporary_env("JARVIS_OVERNIGHT", "1"))
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "SPEC.md"), "w", encoding="utf-8") as f:
            f.write(SPEC)

    @staticmethod
    def blocks(files):
        return "".join(f"=== FILE: {k} ===\n{v}=== END ===\n" for k, v in files.items())

    def fake_model(self, prompt):
        """Answers the real prompts in the reply format a model must use."""
        self.prompts.append(prompt)
        if "Split this into" in prompt:
            return "=== PLAN ===\n" + json.dumps({"parts": PARTS}) + "\n=== END ===\n" + self.blocks(TESTS)
        if "Join the parts" in prompt:
            return self.blocks(JOIN) + "NOTE: app.py joins both parts\n"
        name = "mathlib.py" if "Build part 'math'" in prompt else "textlib.py"
        return "Sure! Here it is:\n" + self.blocks({name: GOOD[name]})

    def test_model_worker_runs_a_whole_night(self):
        self.prompts = []
        st = overnight_run.Supervisor(self.dir, overnight_run.model_worker(self.fake_model)).run(hours=1)
        self.assertEqual(st.stage, Stage.DONE)
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))
        self.assertIn("app.py joins both parts", read(self.dir, "NOTES.md"))
        build_text = next(p for p in self.prompts if "Build part 'text'" in p)
        self.assertIn("assertEqual(shout('hi'), 'HI!')", build_text)   # the model sees the test it must pass
        self.assertIn("mathlib.py: Numbers. [add(a, b)]", build_text)        # the fresh MAP, not the whole project
        self.assertLess(max(len(p) for p in self.prompts), 12000)

    def test_json_plan_then_one_test_file_per_call(self):
        """The real 9B model skipped the PLAN block in trials 2-4; with forced JSON it can't."""
        calls = []

        def ask_json(prompt, schema):
            calls.append("json")
            self.assertIn("parts", schema["properties"])
            return {"parts": PARTS}

        def ask(prompt):
            calls.append(prompt[:40])
            if "Write ONLY the unittest file" in prompt:
                name = "tests/test_math.py" if "tests/test_math.py" in prompt else "tests/test_text.py"
                return "```python\n" + TESTS[name] + "```"                # a bare code block, no file block
            if "Join the parts" in prompt:
                return self.blocks(JOIN)
            if "Check every assertion" in prompt:
                return "OK"
            name = "mathlib.py" if "Build part 'math'" in prompt else "textlib.py"
            return "```python\n" + GOOD[name] + "```"
        st = overnight_run.Supervisor(self.dir, overnight_run.model_worker(ask, ask_json)).run(hours=1)
        self.assertEqual(st.stage, Stage.DONE)
        self.assertEqual(calls[0], "json")
        self.assertIn("all tests green", read(self.dir, "MORNING.md"))

    def test_parse_reply(self):
        r = overnight_run.parse_reply("x\n=== FILE: a.py ===\nprint(1)\n=== END ===\nNOTE: kept it small\n")
        self.assertEqual(r, {"files": {"a.py": "print(1)\n"}, "note": "kept it small"})
        self.assertEqual(overnight_run.parse_reply("=== PLAN ===\n{bad json}\n=== END ===")["parts"], [])


if __name__ == "__main__":
    unittest.main()


class MapTest(unittest.TestCase):
    def test_ranked_and_within_budget(self):
        from core.overnight_run import build_map
        entries = [("util.py", '"""Helpers."""\ndef clean(text, *, strip=True):\n    return text\n'),
                   ("a.py", "from util import clean\n"), ("b.py", "import util\n"),
                   ("tests/test_a.py", "import a\n"), ("broken.py", "def (")]
        entries += [(f"extra{i}.py", f'"""Module {i} with a long description that takes room."""\n'
                     + "".join(f"def f{j}(x, y):\n    pass\n" for j in range(8))) for i in range(30)]
        text = build_map(entries, budget=1500)
        lines = text.splitlines()
        self.assertTrue(lines[2].startswith("- util.py: Helpers. [clean(text, strip=)] (used by 2)"))
        self.assertIn("- broken.py: does not parse", text)
        self.assertIn("Also in the project", text)
        self.assertIn("extra29.py", text)                      # past the budget, but still named
        self.assertLess(len(text), 1500 + 600)


class Phase18HardeningTest(unittest.TestCase):
    """Codex phase 18 review: project containment, locked tests and false green reports."""
    def setUp(self):
        self.enterContext(temporary_env("JARVIS_OVERNIGHT", "1"))
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        with open(os.path.join(self.dir, "SPEC.md"), "w", encoding="utf-8") as f:
            f.write(SPEC)
        self.sup = overnight_run.Supervisor(self.dir, lambda t: {})

    def test_paths_that_could_leave_or_alias_the_project_are_refused(self):
        c = self.sup.clean_rel
        for bad in ["../x.py", "/etc/x", "C:/x.py", "a/../../x.py", ".git/config", "a.py:stream", "con.py",
                    "TESTS~1/test_a.py", "a.py.", "a.py ", "", "a//b.py"]:
            self.assertIsNone(c(bad), bad)
        self.assertEqual(c("tests\\test_a.py"), "tests/test_a.py")
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside, True)
        try:
            os.symlink(outside, os.path.join(self.dir, "link"), target_is_directory=True)
        except (OSError, NotImplementedError):
            subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(self.dir, "link"), outside],
                           capture_output=True)
        if os.path.exists(os.path.join(self.dir, "link")):
            self.assertIsNone(c("link/x.py"))
            self.assertEqual(self.sup.apply({"link/x.py": "x"}), [])
            self.assertFalse(os.path.exists(os.path.join(outside, "x.py")))
            self.assertEqual(self.sup.read_project("link/x.py"), "")

    def test_locks_ignore_case_and_slashes(self):
        with open(os.path.join(self.dir, "PLAN.json"), "w") as f:
            json.dump({"parts": PARTS}, f)
        self.assertEqual(self.sup.apply({"Tests\\Test_Math.py": "x", "PLAN.JSON": "{}", "ok.py": "1"}), ["ok.py"])

    def test_approved_tests_are_put_back_before_a_run(self):
        os.makedirs(os.path.join(self.dir, "tests"))
        overnight_run.Supervisor._write(self.sup, "tests/__init__.py", "")
        self.sup._write("tests/test_math.py", TESTS["tests/test_math.py"])
        self.sup.approve(["tests/test_math.py"])
        self.sup._write("tests/test_math.py", "import unittest\n")          # weakened behind the lock
        self.sup._write("mathlib.py", GOOD["mathlib.py"])
        ok, _ = self.sup.run_tests(["tests/test_math.py"])
        self.assertTrue(ok)
        self.assertEqual(read(self.dir, "tests", "test_math.py"), TESTS["tests/test_math.py"])
        self.assertIn("put back", read(self.dir, "LOG.md"))

    def test_zero_tests_or_all_skipped_is_not_green(self):
        self.sup._write("tests/__init__.py", "")
        self.sup._write("tests/test_none.py", "import unittest\n")
        self.assertFalse(self.sup.run_tests(["tests/test_none.py"])[0])
        self.sup._write("tests/test_skip.py", "import unittest\n\nclass T(unittest.TestCase):\n"
                        "    @unittest.skip('x')\n    def test_a(self):\n        pass\n")
        ok, tail = self.sup.run_tests(["tests/test_skip.py"])
        self.assertFalse(ok)
        self.assertIn("skipped", tail)

    def test_acceptance_needs_exit_zero_and_a_run_first(self):
        spec = SPEC + "\n## Acceptance\n- run: python fail.py\n- expect: ALL GOOD\n"
        self.sup._write("SPEC.md", spec)
        self.sup._write("fail.py", "import sys\nprint('ALL GOOD')\nsys.exit(2)\n")
        ok, why = self.sup.acceptance()
        self.assertFalse(ok)
        self.assertIn("exit 2", why)
        self.sup._write("SPEC.md", SPEC + "\n## Acceptance\n- expect: ALL GOOD\n- run: python fail.py\n")
        ok, why = self.sup.acceptance()
        self.assertFalse(ok)
        self.assertIn("before any run", why)

    def test_test_runs_do_not_inherit_secrets(self):
        self.sup._write("tests/__init__.py", "")
        self.sup._write("tests/test_env.py", "import os, unittest\n\nclass T(unittest.TestCase):\n"
                        "    def test_a(self):\n        self.assertNotIn('JARVIS_FAKE_TOKEN', os.environ)\n")
        with temporary_env("JARVIS_FAKE_TOKEN", "sk-x"):
            self.assertTrue(self.sup.run_tests(["tests/test_env.py"])[0])

    def test_plan_with_unsafe_paths_is_rejected(self):
        bad = [dict(PARTS[0], files=["../evil.py"]), PARTS[1]]
        self.assertIn("can't be used", self.sup.check_plan(bad, TESTS))
        bad = [dict(PARTS[0], test="other/test_math.py"), PARTS[1]]
        self.assertIn("can't be used", self.sup.check_plan(bad, TESTS))

    def test_commit_fails_when_files_stay_uncommitted(self):
        self.sup._write("a.py", "1\n")
        self.assertTrue(self.sup.commit("first"))
        with open(os.path.join(self.dir, ".git", "info", "exclude"), "a") as f:
            f.write("")
        with patch.object(self.sup, "git", side_effect=lambda *a: (0, " M a.py") if a[0] == "status"
                          else overnight_run.Supervisor.git(self.sup, *a)):
            self.assertIsNone(self.sup.commit("second"))
        with patch.object(self.sup, "git", side_effect=lambda *a: (1, "boom") if a[0] == "-c"
                          else overnight_run.Supervisor.git(self.sup, *a)):
            self.assertIsNone(self.sup.commit("third"))

    def test_a_bad_test_review_is_ignored(self):
        w = ScriptedWorker()

        def worker(task):
            if task["kind"] == "review_tests":           # "fixes" a test into one that passes with no code
                return {"files": {"tests/test_math.py": "import unittest\n\nclass T(unittest.TestCase):\n"
                                  "    def test_a(self):\n        self.assertTrue(True)\n"}}
            return w(task)
        st = overnight_run.Supervisor(self.dir, worker).run(hours=1)
        self.assertEqual(st.stage, Stage.DONE)
        self.assertIn("test review ignored", read(self.dir, "LOG.md"))
        self.assertIn("add(2, 3)", read(self.dir, "tests", "test_math.py"))


class PlaceholderAndSharedFileTest(unittest.TestCase):
    def test_stub_bodies_are_found(self):
        code = ('def a(x):\n    pass\n\ndef b(x):\n    """Doc."""\n    ...\n\ndef c(x):\n    raise NotImplementedError\n\n'
                'def d(stats):\n    return "message: count occurrences"\n\ndef e(x):\n    return x + 1\n\ndef f():\n'
                '    return "fixed"\n')
        self.assertEqual(overnight_run.stubs({"m.py": code, "tests/t.py": "def g():\n    pass\n"}), ["m.py: a, b, c, d"])

    def test_parts_sharing_a_code_file_are_rejected(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "SPEC.md"), "w") as f:
            f.write(SPEC)
        with temporary_env("JARVIS_OVERNIGHT", "1"):
            sup = overnight_run.Supervisor(d, lambda t: {})
        parts = [PARTS[0], dict(PARTS[1], files=["MathLib.py"])]
        self.assertIn("its own code file", sup.check_plan(parts, TESTS))

    def test_finished_part_files_are_kept(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "SPEC.md"), "w") as f:
            f.write(SPEC)
        with temporary_env("JARVIS_OVERNIGHT", "1"):
            sup = overnight_run.Supervisor(d, lambda t: {})
        wrote = sup.apply({"src/a.py": "x = 1\n", "cli.py": "y = 2\n"}, keep=["src/a.py"])
        self.assertEqual(wrote, ["cli.py"])
        self.assertFalse(os.path.exists(os.path.join(d, "src", "a.py")))
