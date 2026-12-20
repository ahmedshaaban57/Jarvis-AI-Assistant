import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
from core import agent, releases


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def test_one_update_then_silence(self):
        self.assertTrue(1 <= len(releases.note(self.data).splitlines()) <= 5)
        query = "Do you feel changes from the last time we spoke?"
        answer, mark = releases.answer(query, self.data, None)
        self.assertTrue(mark)
        self.assertIn(releases.changes()[0], answer)
        self.assertFalse(releases.last(self.data))
        releases.acknowledge(self.data)
        self.assertFalse(releases.note(self.data))
        answer, mark = releases.answer(query, self.data, None)
        self.assertFalse(mark)
        self.assertIn("No newer", answer)

    def test_since_and_unknown(self):
        self.assertIn("Rya", releases.whats_new("3.0"))
        self.assertNotIn("Rya can scan", releases.whats_new("3.1"))
        self.assertIn("recognize", releases.whats_new("999"))
        self.assertFalse(releases.intent("What changed in my git repo?"))

    def test_tools_are_local_and_no_folder_is_exposed(self):
        ctx = server.AgentContext(lambda event: None)
        names = {t["function"]["name"] for t in agent.schemas(ctx)}
        self.assertTrue({"about_me", "whats_new"} <= names)
        with patch.object(server, "rya_settings", return_value=dict(rya_found=True, rya_scan=False,
                                                                  rya_folder="PRIVATE_PATH")):
            result = agent.run_tool(ctx, "about_me", {}, "id")["text"]
        self.assertIn("Rya found", result)
        self.assertNotIn("PRIVATE_PATH", result)
        self.assertIn("MCP servers", result)
        self.assertIn("Rya", agent.run_tool(ctx, "whats_new", {"since":"3.0"}, "id")["text"])

    def test_scores(self):
        self.assertIn("No local", releases.score(self.data))
        (self.data / "selftest-report.json").write_text(json.dumps(
            {"results": [{"status": s} for s in ("PASS", "SKIP", "FAIL")]}))
        self.assertIn("1/2 passed, 1 skipped", releases.score(self.data))
        with patch.object(releases, "score", return_value="7/10 passed"):
            self.assertIn("7/10 passed", releases.answer("Are you better now?", self.data, None)[0])

    def test_documented_reply_without_invented_claims(self):
        ctx = server.AgentContext(lambda event: None)
        ctx.release_data = self.data
        text, _ = agent.run(ctx, [{"role":"user","content":"What changed since we last spoke?"}])
        self.assertEqual(text, releases.whats_new())
        self.assertGreaterEqual(len(releases.changes()), 3)
