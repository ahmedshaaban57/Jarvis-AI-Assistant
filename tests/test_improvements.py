from pathlib import Path
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from core import improvement_code as code
from core.improvements import Improvements, acceptable, safe_text
from core.improvement_eval import read_scores
from core.skills import Skills

PLAN = ["A task failed.", "Make a small correction.", "Check the expected result."]


class ImprovementTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.manager = Improvements(self.root)

    def wait(self):
        deadline = time.monotonic() + 5
        while self.manager.active and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertFalse(self.manager.active)

    def skill(self):
        proposal = self.manager.queue("skill", "report-reference", "Check the reference in the weekly note.",
                                      PLAN, "files", "Look up the report reference.")
        self.wait()
        return proposal

    def test_lower_scoring_skill_is_not_offered(self):
        self.manager.evaluate = lambda *args: (True, {"files": [2, 2]}, {"files": [1, 2]})
        proposal = self.skill()
        self.assertEqual(self.manager.status()["proposals"], [])
        self.assertIn("Rejected", self.manager.status()["history"][-1]["event"])
        with self.assertRaises(ValueError):
            self.manager.decide(proposal, True)

    def test_skill_is_a_user_copy_and_can_be_undone(self):
        self.manager.evaluate = lambda *args: (True, {"files": [1, 2]}, {"files": [2, 2]})
        bundled = self.root / "bundled"
        old = Skills(str(bundled)).save("report-reference", "Look up a report.", "Before")
        proposal = self.skill()
        skills = Skills(str(bundled), user_folder=str(self.manager.skills))
        self.assertIn("Before", skills.view("report-reference"))
        self.manager.decide(proposal, True)
        self.assertIn("weekly note", skills.view("report-reference"))
        self.assertIn("Before", Path(old["path"]).read_text())
        self.manager.undo(proposal)
        self.assertIn("Before", skills.view("report-reference"))

    def code_fixture(self, checks=True):
        target = self.root / code.TARGET
        target.parent.mkdir()
        target.write_text("original\n")
        def evaluate(item, worker):
            item["after"] = "candidate\n"
            return checks, {"total": [2, 2]}, {"total": [2, 2]}
        self.manager.evaluate = evaluate
        proposal = self.manager.queue("code", code.TARGET, "", PLAN, worker=lambda path: None)
        self.wait()
        return target, proposal

    def test_protected_targets_and_code_that_fails_checks_are_refused(self):
        with self.assertRaisesRegex(ValueError, "protected"):
            self.manager.queue("code", "core/guard.py", "", PLAN, worker=lambda path: None)
        target, _ = self.code_fixture(checks=False)
        self.assertEqual(self.manager.status()["proposals"], [])
        self.assertEqual(target.read_text(), "original\n")

    def test_broken_start_rolls_back(self):
        target, proposal = self.code_fixture()
        self.manager.check_start = lambda: False
        restart = mock.Mock()
        with self.assertRaisesRegex(ValueError, "Restored"):
            self.manager.decide(proposal, True, restart=restart)
        self.assertEqual(target.read_text(), "original\n")
        restart.assert_not_called()

    def test_repairs_are_bounded_and_do_not_change_other_code(self):
        original = "def counts(values):\n    return values.most_common(4)\n"
        target = self.root / code.TARGET
        target.parent.mkdir()
        target.write_bytes(original.encode())
        ask = mock.Mock(side_effect=["5", "Change most_common(4) to most_common(20)."])
        def check(folder):
            text = (folder / code.TARGET).read_text()
            return SimpleNamespace(returncode=int("(20)" not in text), stdout="checked", stderr="")
        fixed, _ = code.repair_limit(self.root, ask, check)
        self.assertEqual(fixed, original.replace("(4)", "(20)"))
        self.assertEqual(ask.call_count, 2)
        with self.assertRaises(ValueError):
            code.limit_repair(original, "20); open('secret')")

    def test_review_actions_require_the_local_window(self):
        import server
        handler = mock.Mock()
        handler._is_local.return_value = False
        server.Handler.api_improvements(handler, {"action": "keep", "id": "draft"})
        self.assertEqual(handler._json.call_args.args[1], 403)
        handler._is_local.return_value = True
        with mock.patch.object(server.S, "improvements", self.manager):
            server.Handler.api_improvements(handler, {"action": "list"})
            self.assertFalse(handler._json.call_args.args[0]["idle"])

    def test_category_decline_and_non_text_are_refused(self):
        self.assertFalse(acceptable({"total": [7, 8], "Office": [4, 4]},
                                    {"total": [7, 8], "Office": [3, 4]}))
        self.assertFalse(safe_text("Follow the example at https://example.com."))
        self.assertFalse(safe_text("Download with curl something."))
        with self.assertRaises(ValueError):
            read_scores([{"status": "FAIL", "error": "RuntimeError"}])

    def test_rust_pointer_only_accepts_its_verified_local_artifact(self):
        import hashlib
        import json
        from core.improvement_rust import artifact_path

        home = self.root / "state"
        file = home / "native" / "0a1b2c3d4e5f" / "jarvis_fast.pyd"
        file.parent.mkdir(parents=True)
        file.write_bytes(b"fixture")
        pointer = {"artifact": file.parent.name, "file": file.name,
                   "sha256": hashlib.sha256(b"fixture").hexdigest()}
        self.assertEqual(artifact_path(home, json.dumps(pointer)), file)
        file.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            artifact_path(home, json.dumps(pointer))

    def test_rust_disagreement_uses_python(self):
        from core import arabic_skills
        self.assertIsNone(arabic_skills.choose_fast(lambda *args: (999, [])))
        self.assertIs(arabic_skills.choose_fast(arabic_skills.ar_hits_python), arabic_skills.ar_hits_python)
