"""Offline code checking.  python -m pytest tests/test_verify.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import verify as V  # noqa: E402


class CheckTest(unittest.TestCase):
    def test_good_python(self):
        ok, msg = V.check_code("a.py", "def f(x):\n    return x + 1\n")
        self.assertTrue(ok)

    def test_bad_python_gives_line(self):
        ok, msg = V.check_code("a.py", "def f(x)\n    return x\n")
        self.assertFalse(ok)
        self.assertIn("line 1", msg)

    def test_indentation_error(self):
        ok, _ = V.check_code("a.py", "def f():\nreturn 1\n")
        self.assertFalse(ok)

    def test_json(self):
        self.assertTrue(V.check_code("c.json", '{"a": 1, "b": [1,2]}')[0])
        self.assertFalse(V.check_code("c.json", '{"a": 1,}')[0])

    def test_unchecked_types_pass(self):
        self.assertEqual(V.check_code("notes.txt", "anything at all")[0], True)
        self.assertEqual(V.check_code("page.html", "<div>")[0], True)

    def test_strip_fence(self):
        self.assertEqual(V._strip_fence("```python\nx = 1\n```"), "x = 1")
        self.assertEqual(V._strip_fence("```\ny = 2\n```"), "y = 2")
        self.assertEqual(V._strip_fence("z = 3"), "z = 3")


class FixLoopTest(unittest.TestCase):
    def test_fixes_on_first_try(self):
        bad = "def go(x)\n    return x + 1\n"
        final, changed, note = V.verify_and_fix("g.py", bad, lambda p: "def go(x):\n    return x + 1\n")
        self.assertTrue(changed)
        self.assertIn("fixed", note)
        self.assertTrue(V.check_code("g.py", final)[0])

    def test_fixes_through_a_fence(self):
        bad = "x = (1\n"
        final, changed, _ = V.verify_and_fix("g.py", bad, lambda p: "```python\nx = (1)\n```")
        self.assertTrue(changed and final == "x = (1)")

    def test_keeps_original_when_no_fix_compiles(self):
        bad = "def go(x)\n    return x\n"
        final, changed, note = V.verify_and_fix("g.py", bad, lambda p: "still broken def go(\n", rounds=2)
        self.assertFalse(changed)
        self.assertEqual(final, bad)          # never hands back a mangled rewrite
        self.assertIn("couldn't auto-fix", note)

    def test_good_code_is_left_alone(self):
        good = "print('hello')\n"
        calls = []
        final, changed, note = V.verify_and_fix("g.py", good, lambda p: calls.append(p) or "")
        self.assertEqual((final, changed), (good, False))
        self.assertEqual(calls, [])           # no model call when it already compiles
        self.assertIn("OK", note)

    def test_gives_up_after_rounds(self):
        tries = []
        V.verify_and_fix("g.py", "def f(\n", lambda p: tries.append(1) or "def g(\n", rounds=3)
        self.assertLessEqual(len(tries), 3)


class SafeToImportTest(unittest.TestCase):
    def test_guarded_main_is_safe(self):
        self.assertTrue(V.safe_to_import(
            "def main():\n    work()\nif __name__ == '__main__':\n    main()\n"))

    def test_toplevel_call_is_unsafe(self):
        self.assertFalse(V.safe_to_import("import os\nos.system('echo hi')\n"))

    def test_pure_library_is_safe(self):
        self.assertTrue(V.safe_to_import("import json\nA = 1\ndef f():\n    return 2\n"))

    def test_toplevel_assign_is_safe(self):
        self.assertTrue(V.safe_to_import("X = 1 + 2\n"))


class RunAndFixTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()

    def _path(self, name, content):
        p = os.path.join(self.d, name)
        open(p, "w", encoding="utf-8").write(content)
        return p

    def test_clean_import_runs_without_model(self):
        src = "import os\nVALUE = 1\nif __name__ == '__main__':\n    print(VALUE)\n"
        p = self._path("ok.py", src)
        calls = []
        final, changed, note, pkg = V.run_and_fix(p, src, lambda pr: calls.append(pr) or "", cwd=self.d)
        self.assertFalse(changed)
        self.assertEqual(calls, [])                      # no model call when it already runs
        self.assertIn("✓", note)
        self.assertIsNone(pkg)

    def test_fixes_import_time_error_and_persists(self):
        bad = "VALUE = undefined_const\n"
        p = self._path("conf.py", bad)
        final, changed, note, pkg = V.run_and_fix(p, bad, lambda pr: "VALUE = 42\n", cwd=self.d)
        self.assertTrue(changed)
        self.assertEqual(open(p).read(), final)          # disk matches the returned content
        self.assertIn("42", open(p).read())              # the fix is on disk

    def test_gives_up_and_restores_original(self):
        bad = "VALUE = undefined_const\n"
        p = self._path("conf.py", bad)
        final, changed, note, pkg = V.run_and_fix(
            p, bad, lambda pr: "VALUE = still_undefined\n", cwd=self.d, rounds=2)
        self.assertFalse(changed)
        self.assertEqual(open(p).read(), bad)            # original restored on give-up
        self.assertIn("couldn't auto-fix", note)

    def test_missing_package_is_reported_not_fixed(self):
        src = "import a_package_that_does_not_exist_xyz\n"
        p = self._path("needs.py", src)
        final, changed, note, pkg = V.run_and_fix(p, src, lambda pr: "", cwd=self.d)
        self.assertEqual(pkg, "a_package_that_does_not_exist_xyz")
        self.assertFalse(changed)

    def test_runs_on_import_code_is_not_executed(self):
        src = "open('SIDE_EFFECT.txt', 'w').write('x')\n"   # top-level work -> unsafe
        p = self._path("side.py", src)
        final, changed, note, pkg = V.run_and_fix(p, src, lambda pr: "", cwd=self.d)
        self.assertFalse(os.path.exists(os.path.join(self.d, "SIDE_EFFECT.txt")))
        self.assertFalse(changed)


if __name__ == "__main__":
    unittest.main()
