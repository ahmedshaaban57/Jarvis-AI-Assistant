from pathlib import Path
import tempfile
from unittest import TestCase, mock

from core import agent, repair
import server


class RepairTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "calc.py").write_text("from helper import Unit\ndef total(): return 999")
        (self.root / "helper.py").write_text("class Unit: pass")
        (self.root / "venv").mkdir()
        (self.root / "venv/private.py").write_text("def ignore(): pass")

    def test_map(self):
        outline = repair.project_map(self.root, "fix calc.py", 80)
        self.assertTrue(outline.startswith("calc.py"))
        self.assertIn("total()", outline)
        self.assertIn("Unit", outline)
        self.assertNotIn("999", outline)
        self.assertNotIn("private", outline)
        self.assertLessEqual(len(outline), 80)

    def test_fake_model_retries_failed_test(self):
        events = []
        ctx = server.AgentContext(events.append)
        ctx.cwd = lambda: str(self.root)
        ctx.backup_dir = str(self.root / "backs")
        ctx.approve = mock.Mock(return_value=True)
        ctx.run_command = mock.Mock(side_effect=[(1, "wrong value"), (0, "ran two checks")])
        attempts = iter([
            ("edit_file", {"path":"calc.py", "search":"def total(): return 999", "replace":"def total(): return 2"}),
            ("run_command", {"command":"python -m pytest"}),
            ("edit_file", {"path":"calc.py", "search":"def total(): return 2", "replace":"def total(): return 3"}),
            ("run_command", {"command":"python -m pytest"}),
        ])
        def fake(base, model, messages, **kwargs):
            self.assertTrue(any("total()" in m["content"] for m in messages))
            pair = next(attempts, None)
            if pair:
                yield "tool_calls", [{"name": pair[0], "arguments": pair[1]}]
            else:
                yield "text", "Fixed."

        with mock.patch.object(agent.llm, "chat_stream", side_effect=fake):
            answer, _ = agent.run(ctx, [{"role":"system", "content":"test"},
                                        {"role":"user", "content":"Fix the bug in calc.py"}])
        self.assertIn("ran two checks", answer)
        self.assertIn("return 3", (self.root / "calc.py").read_text())
        self.assertTrue(list(Path(ctx.backup_dir).iterdir()))
        self.assertEqual(ctx.approve.call_count, 4)

    def test_limit_and_proof(self):
        job = repair.Repair()
        for n in range(4):
            job.observe("edit_file", {"path":"a.py"}, {"preview":"edited a.py"})
            job.observe("run_command", {"command":"python a.py"}, {"code":1, "text":"failure"})
        self.assertTrue(job.blocked("edit_file"))
        self.assertTrue(job.blocked("run_command"))
        self.assertNotIn("Fixed", job.summary("Fixed!"))

    def test_stale_and_unrelated_results(self):
        job = repair.Repair()
        job.observe("edit_file", {"path":"a.py"}, {"preview":"edited a.py"})
        job.observe("run_command", {"command":"python b.py"}, {"code":0})
        self.assertFalse(job.passed)
        job.observe("run_command", {"command":"python other/a.py"}, {"code":0})
        self.assertFalse(job.passed)
        job.observe("run_command", {"command":"python a.py"}, {"code":0, "text":"good"})
        self.assertTrue(job.passed)
        job.observe("edit_file", {"path":"a.py"}, {"preview":"edited a.py"})
        self.assertFalse(job.passed)
        job.observe("run_command", {"command":"pytest"}, {"code":0, "text":"no tests ran"})
        self.assertFalse(job.passed)
        job.observe("run_command", {}, {"preview":"declined"})
        self.assertTrue(job.blocked("edit_file"))
