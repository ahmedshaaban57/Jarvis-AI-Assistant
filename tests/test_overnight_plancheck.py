"""Plan checks that need no model (cloud, 12 Dec). The fixture is the real trial-3 test file the 9B model
wrote: it put a copy of the code inside the test, listed the test as the part's code, and its own
assertions contradicted the SPEC ('UNKNOWN' counted, top 3 of 2 messages). All three must be caught before
any code is built."""
import os
import shutil
import sys
import tempfile
import unittest
from tests.overnight_env import temporary_env

from core import overnight_run as R

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "overnight_trial3")


def fixture(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


GOOD_TEST = ("import unittest\nfrom summarize import parse_line\n\nclass T(unittest.TestCase):\n"
             "    def test_parse(self):\n        self.assertEqual(parse_line('2026-12-11 22:16:03 ERROR x')[2], 'ERROR')\n")
GOOD_PART = {"name": "parse", "files": ["summarize.py"], "test": "tests/test_parse.py",
             "interface": "parse_line(line) -> tuple | None"}


class StaticChecksTest(unittest.TestCase):
    def test_trial3_plan_is_refused(self):
        tests = {"tests/test_summarize.py": fixture("test_summarize.py.txt")}
        parts = [{"name": "Unit Tests for Log Parsing", "files": ["tests/test_summarize.py"],
                  "test": "tests/test_summarize.py", "interface": "summarize_line(line) -> tuple"}]
        self.assertIn("lists a test file as its code", R.test_problems(parts, tests, fixture("SPEC.md")))

    def test_test_with_its_own_copy_of_the_code(self):
        tests = {"tests/test_summarize.py": fixture("test_summarize.py.txt")}
        parts = [{"name": "summary", "files": ["summarize.py"], "test": "tests/test_summarize.py",
                  "interface": "summarize_line(line) -> tuple; get_report(lines) -> dict"}]
        problem = R.test_problems(parts, tests)
        self.assertIn("never imports the part's code", problem)
        self.assertIn("defines its own get_report, summarize_line", problem)

    def test_a_good_plan_passes(self):
        self.assertEqual(R.test_problems([GOOD_PART], {"tests/test_parse.py": GOOD_TEST}), "")
        pkg = dict(GOOD_PART, files=["logtool/parse.py"])
        self.assertEqual(R.test_problems([pkg], {"tests/test_parse.py": GOOD_TEST.replace(
            "from summarize import", "from logtool.parse import")}), "")

    def test_acceptance_scripts(self):
        self.assertEqual(R.acceptance_scripts(fixture("SPEC.md")), ["summarize.py"])
        self.assertEqual(R.acceptance_scripts("# no checks"), [])
        self.assertIn("summarize.py: make sure it exists", R.prompt_for(
            {"kind": "join", "spec": fixture("SPEC.md"), "parts": [GOOD_PART], "join_test": "tests/test_join_2.py"}))


class DryRunTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(temporary_env("JARVIS_OVERNIGHT", "1"))
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.sup = R.Supervisor(self.dir, lambda task: {}, python=sys.executable)

    def test_good_tests_fail_only_because_the_code_is_missing(self):
        self.assertEqual(self.sup.dry_run([GOOD_PART], {"tests/test_parse.py": GOOD_TEST}), "")

    def test_trial3_tests_contradict_themselves(self):
        part = dict(GOOD_PART, test="tests/test_summarize.py")
        problem = self.sup.dry_run([part], {"tests/test_summarize.py": fixture("test_summarize.py.txt")})
        self.assertIn("fails on its own assertions", problem)
        self.assertIn("KeyError", problem)

    def test_a_test_that_passes_without_code(self):
        vacuous = "import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.assertTrue(True)\n"
        self.assertIn("already passes with no code",
                      self.sup.dry_run([GOOD_PART], {"tests/test_parse.py": vacuous}))


if __name__ == "__main__":
    unittest.main()
