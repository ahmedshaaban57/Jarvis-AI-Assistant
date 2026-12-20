"""Optional external skill-import policy (REA audit F1, OpenClaw-style). Fake policy programs are written
into a temp folder; every failure mode must block (fail-closed), and warn findings are approved once."""
import json
import os
import shutil
import stat
import sys
import tempfile
import textwrap
import time
import unittest

from core import skillpolicy as P
from core.skilllib import Library

PY = os.path.realpath(sys.executable)      # the program path itself must not be a link
SKILL = "---\nname: tidy-notes\ndescription: Tidy notes.\n---\n\n1. Read the notes.\n2. Sort them.\n"


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.target = os.path.join(self.dir, "target")
        os.makedirs(self.target)

    def program(self, body, name="policy.py"):
        """A policy program: a Python script started through this Python (the command is [python, script])."""
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("import json, os, sys, time\nreq = json.loads(sys.stdin.read())\n" + textwrap.dedent(body))
        os.chmod(path, 0o644)
        return {"command": [PY, path], "timeout": 5}

    def test_allow_warn_block_and_the_request(self):
        cfg = self.program("""
            assert req == {"protocolVersion": 1, "targetType": "skill", "sourcePath": req["sourcePath"]}
            assert os.path.isdir(req["sourcePath"])
            print(json.dumps({"decision": "warn", "reason": "r", "findings": [
                {"ruleId": "net", "severity": "medium", "message": "calls\\x07 the web", "file": "SKILL.md", "line": 3},
                ] + [{"ruleId": str(i), "severity": "low", "message": "m"} for i in range(150)]}))
        """)
        v = P.run(cfg, "skill", self.target)
        self.assertEqual(v["decision"], "warn")
        self.assertEqual(v["findings"][0]["message"], "calls the web")
        self.assertEqual(len(v["findings"]), 100)              # capped at 100 entries read (malformed ones block: phase 18)

    def test_fail_closed(self):
        cases = {
            "not json": self.program("print('hello')"),
            "bad decision": self.program("print(json.dumps({'decision': 'maybe'}))"),
            "crash": self.program("raise SystemExit(3)"),
            "slow": dict(self.program("time.sleep(30)"), timeout=1),
            "huge": self.program("sys.stdout.write('x' * (2 * 1024 * 1024))"),
            "relative": {"command": ["policy.exe"]},
            "missing": {"command": [os.path.join(self.dir, "nope.exe")]},
            "no command": {},
        }
        for why, cfg in cases.items():
            with self.subTest(why):
                t = time.monotonic()
                self.assertEqual(P.run(cfg, "skill", self.target)["decision"], "block")
                self.assertLess(time.monotonic() - t, 10)

    def test_environment_is_minimal(self):
        os.environ["JARVIS_TEST_POLICY_SECRET"] = "x"
        self.addCleanup(os.environ.pop, "JARVIS_TEST_POLICY_SECRET", None)
        body = """
            ok = "JARVIS_TEST_POLICY_SECRET" not in os.environ
            print(json.dumps({"decision": "allow" if ok else "block", "reason": "env"}))
        """
        # This checks environment isolation. The dedicated timeout case keeps its short deadline.
        for send in (False, True):
            script = body.replace("not in", "in") if send else body
            cfg = dict(self.program(script), timeout=20,
                       passEnv=["JARVIS_TEST_POLICY_SECRET"] if send else [])
            verdict = P.run(cfg, "skill", self.target)
            self.assertEqual(verdict["decision"], "allow", verdict["reason"])

    @unittest.skipIf(os.name == "nt", "POSIX permission bits and links")
    def test_program_path_checks(self):
        real = PY
        link = os.path.join(self.dir, "python-link")
        os.symlink(real, link)
        self.assertIn("link", P.run({"command": [link]}, "skill", self.target)["reason"])
        cfg = self.program("print(json.dumps({'decision': 'allow'}))")
        script = cfg["command"][1]
        os.chmod(script, 0o666)                       # world-writable script: the interpreter is fine, so it
        self.assertEqual(P._unsafe_path(script), "other users can change it")     # is checked directly
        outside = dict(cfg, trustedDirs=[self.target])
        self.assertIn("trustedDirs", P.run(outside, "skill", self.target)["reason"])

    def test_off_by_default(self):
        self.assertIsNone(P.from_config(None, self.dir))
        self.assertIsNone(P.from_config({}, self.dir))
        self.assertIsNone(P.from_config({"command": ["x"], "enabled": False}, self.dir))

    def test_library_import_with_policy(self):
        lib = Library(os.path.join(self.dir, "lib"))
        warn = self.program("""
            print(json.dumps({"decision": "warn", "reason": "r", "findings": [
                {"ruleId": "net", "severity": "medium", "message": "calls the web", "file": "SKILL.md", "line": 3}]}))
        """, "warn.py")
        lib.policy = P.Policy(warn, os.path.join(self.dir, "approvals.json"))
        asked = []
        with self.assertRaises(ValueError):
            lib.add("o/r", "tidy", SKILL, "a" * 40, "MIT", approve=lambda f: asked.append(f) or False)
        self.assertFalse(os.path.exists(os.path.join(lib.folder, "o-r__tidy")))
        entry = lib.add("o/r", "tidy", SKILL, "a" * 40, "MIT", approve=lambda f: asked.append(f) or True)
        self.assertEqual(len(asked), 2)
        lib.add("o/r", "tidy2", SKILL, "a" * 40, "MIT", approve=lambda f: asked.append(f) or False)
        self.assertEqual(len(asked), 2)                       # same finding: approved once, not asked again
        with open(os.path.join(lib.folder, entry, "SOURCE.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["policy"]["decision"], "warn")
        lib.policy = P.Policy(self.program("print(json.dumps({'decision': 'block', 'reason': 'no'}))", "b.py"),
                              os.path.join(self.dir, "approvals.json"))
        with self.assertRaisesRegex(ValueError, "blocked this import: no"):
            lib.add("o/r", "tidy3", SKILL, "a" * 40, "MIT")


if __name__ == "__main__":
    unittest.main()


class Phase18PolicyOutputTest(unittest.TestCase):
    def test_malformed_findings_block(self):
        from core import skillpolicy as P
        for findings in ["oops", 3, [{"ruleId": 1, "severity": "x", "message": "m"}], ["text"]]:
            out = P.parse_output(json.dumps({"decision": "allow", "findings": findings}))
            self.assertEqual(out["decision"], "block", findings)
        ok = P.parse_output(json.dumps({"decision": "allow", "findings": [
            {"ruleId": "r", "severity": "low", "message": "m", "line": 3}]}))
        self.assertEqual(ok["decision"], "allow")
