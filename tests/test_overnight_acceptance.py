"""The last part of an overnight project is judged by the SPEC's own acceptance lines (trial 8's model-written
CLI test mocked the module it should test and had test methods with only `pass`)."""
import os
import subprocess
import sys
import tempfile
import unittest

from core import overnight_run as R

SPEC = """# Event log summarizer

## Acceptance
- run: python summarize.py sample.log
- expect: ERROR
- expect: disk C: is 95% full
"""
CLI = {"name": "main_cli", "files": ["summarize.py"], "test": "tests/test_main_cli.py", "interface": "main()"}
PARSER = {"name": "parser", "files": ["log_parser.py"], "test": "tests/test_log_parser.py", "interface": "parse(l)"}


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def run_test(folder, text):
    os.makedirs(os.path.join(folder, "tests"), exist_ok=True)
    open(os.path.join(folder, "tests", "__init__.py"), "w").close()
    with open(os.path.join(folder, "tests", "test_main_cli.py"), "w", encoding="utf-8") as f:
        f.write(text)
    return subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.test_main_cli"], cwd=folder,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


class AcceptanceTestWritten(unittest.TestCase):
    def test_only_for_the_part_that_owns_the_script(self):
        self.assertIsNone(R.acceptance_test(SPEC, PARSER))
        self.assertIsNone(R.acceptance_test("# no acceptance here", CLI))
        text = R.acceptance_test(SPEC, CLI)
        self.assertIn(R.GENERATED, text)
        self.assertIn("disk C: is 95% full", text)
        compile(text, "t.py", "exec")

    def test_checks_are_grouped_by_run_line(self):
        spec = "## Acceptance\n- run: python a.py x\n- expect: 1\n- run: python a.py y\n- expect: 2\n- expect: 3\n"
        self.assertEqual(R.acceptance_checks(spec), [("python a.py x", ["1"]), ("python a.py y", ["2", "3"])])

    def test_fails_like_a_missing_module_before_the_code_exists(self):
        with tempfile.TemporaryDirectory() as d:
            r = run_test(d, R.acceptance_test(SPEC, CLI))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("ModuleNotFoundError", r.stdout + r.stderr)

    def test_passes_real_code_and_fails_wrong_output(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "sample.log"), "w") as f:
                f.write("2026-12-11 22:16:03 ERROR disk C: is 95% full\n")
            with open(os.path.join(d, "summarize.py"), "w") as f:
                f.write("import sys\nif __name__ == '__main__':\n    print(open(sys.argv[1]).read())\n")
            self.assertEqual(run_test(d, R.acceptance_test(SPEC, CLI)).returncode, 0)
            with open(os.path.join(d, "summarize.py"), "w") as f:
                f.write("print('ERROR lines: 1')\n")
            r = run_test(d, R.acceptance_test(SPEC, CLI))
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("should print 'disk C: is 95% full'", r.stdout + r.stderr)

    def test_the_dry_run_accepts_it(self):
        old = os.environ.get("JARVIS_OVERNIGHT")
        os.environ["JARVIS_OVERNIGHT"] = "1"
        self.addCleanup(lambda: os.environ.pop("JARVIS_OVERNIGHT") if old is None
                        else os.environ.__setitem__("JARVIS_OVERNIGHT", old))
        with tempfile.TemporaryDirectory() as d:
            sup = R.Supervisor(d, lambda _task: {})
            self.assertEqual(sup.dry_run([CLI], {CLI["test"]: R.acceptance_test(SPEC, CLI)}), "")
            self.assertEqual(R.test_problems([CLI], {CLI["test"]: R.acceptance_test(SPEC, CLI)}, SPEC), "")


NIGHT_SPEC = """# Shout tool
1. shout(s) returns s in capitals with "!".
2. `python app.py hi` prints the shout.

## Acceptance
- run: python app.py hi
- expect: HI!
"""
NIGHT_PARTS = [{"name": "text", "files": ["textlib.py"], "test": "tests/test_text.py", "interface": "shout(s)"},
               {"name": "cli", "files": ["app.py"], "test": "tests/test_cli.py", "interface": "main()"}]
NIGHT_TESTS = {"tests/__init__.py": "",
               "tests/test_text.py": "import unittest\nfrom textlib import shout\n\nclass T(unittest.TestCase):\n"
                                     "    def test_shout(self):\n        self.assertEqual(shout('hi'), 'HI!')\n",
               "tests/test_cli.py": "import unittest\nfrom unittest.mock import patch\n\nclass T(unittest.TestCase):\n"
                                    "    @patch('app.main')\n    def test_cli(self, m):\n        pass\n"}
NIGHT_CODE = {"textlib.py": '"""Text."""\n\ndef shout(s):\n    return s.upper() + "!"\n',
              "app.py": '"""Command line."""\nimport sys\nfrom textlib import shout\n\n\ndef main():\n'
                        '    print(shout(sys.argv[1]))\n\n\nif __name__ == "__main__":\n    main()\n'}


class NightWithAcceptance(unittest.TestCase):
    """Trial 9: every part green and the program passing the SPEC, but the model's join tests failing until
    the run rolled back. Now the acceptance run is the join check, and the model's hollow CLI test is replaced."""

    def test_finishes_without_asking_the_model_to_join(self):
        old = os.environ.get("JARVIS_OVERNIGHT")
        os.environ["JARVIS_OVERNIGHT"] = "1"
        self.addCleanup(lambda: os.environ.pop("JARVIS_OVERNIGHT") if old is None
                        else os.environ.__setitem__("JARVIS_OVERNIGHT", old))
        calls = []

        def worker(task):
            calls.append(task["kind"])
            if task["kind"] == "plan":
                return {"parts": NIGHT_PARTS, "files": dict(NIGHT_TESTS)}
            if task["kind"] == "review_tests":
                return {}
            if task["kind"] == "join":
                return {"files": {"textlib.py": "def shout(s):\n    return s\n"}}   # a join that would break it
            return {"files": {task["part"]["files"][0]: NIGHT_CODE[task["part"]["files"][0]]}}

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "SPEC.md"), "w", encoding="utf-8") as f:
                f.write(NIGHT_SPEC)
            st = R.Supervisor(d, worker).run(hours=1)
            report, log, cli_test = (read(d, "MORNING.md"), read(d, "LOG.md"), read(d, "tests", "test_cli.py"))
        self.assertEqual(st.stage.value, "done")
        self.assertIn("all tests green", report)
        self.assertNotIn("join", calls)
        self.assertIn("checked by the SPEC's acceptance lines", log)
        self.assertIn(R.GENERATED, cli_test)          # the model's patch('app.main') + pass test was replaced


class TestsThatCheckNothing(unittest.TestCase):
    def test_trial8_style_test_is_refused(self):
        hollow = ("import unittest\nfrom unittest.mock import patch\nfrom summarize import main\n"
                  "class T(unittest.TestCase):\n"
                  "    @patch('summarize.run_summary')\n    def test_empty(self, m):\n        pass\n")
        problems = R.empty_tests(hollow, ["summarize"])
        self.assertTrue(any("check nothing" in p and "test_empty" in p for p in problems))
        self.assertTrue(any("mocks summarize" in p for p in problems))
        self.assertIn("check nothing", R.test_problems([CLI], {CLI["test"]: hollow}))

    def test_sys_modules_mock_is_refused(self):
        text = ("import unittest\nfrom unittest.mock import patch, MagicMock\nimport summarize\n"
                "class T(unittest.TestCase):\n    def test_a(self):\n"
                "        with patch.dict('sys.modules', {'summarize': MagicMock()}):\n"
                "            self.assertTrue(True)\n")
        self.assertTrue(any("mocks summarize" in p for p in R.empty_tests(text, ["summarize"])))

    def test_a_file_in_a_folder_is_imported_by_its_dotted_path(self):
        part = {"name": "run", "files": ["src/run_study.py"], "test": "tests/test_run_study.py", "interface": ""}
        body = "\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(run_study)\n"
        bare = "import unittest\nfrom run_study import run_study\n" + body          # trial 11
        self.assertIn("from src.run_study import", R.test_problems([part], {part["test"]: bare}))
        for ok in ("import unittest\nfrom src.run_study import run_study\n",
                   "import unittest\nfrom src import run_study\n",
                   "import sys, unittest\nsys.path.insert(0, 'src')\nfrom run_study import run_study\n"):
            self.assertEqual(R.test_problems([part], {part["test"]: ok + body}), "", ok)

    def test_real_tests_pass_the_check(self):
        good = ("import unittest\nfrom log_parser import parse\nclass T(unittest.TestCase):\n"
                "    def test_a(self):\n        self.assertIsNone(parse('x'))\n"
                "    def test_b(self):\n        with self.assertRaises(TypeError):\n            parse(None)\n"
                "    def test_c(self):\n        assert parse('') is None\n"
                "    def helper(self):\n        pass\n")
        self.assertEqual(R.empty_tests(good, ["log_parser"]), [])
        self.assertEqual(R.test_problems([PARSER], {PARSER["test"]: good}), "")


if __name__ == "__main__":
    unittest.main()
