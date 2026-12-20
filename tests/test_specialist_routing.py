"""Coding, security and Teacher Mode go to qwen3.5:4b by default; everything else stays on the main model."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
from core.request_routing import specialist_model, specialist_role  # noqa: E402

INSTALLED = {"shosho:latest", "qwen3.5:4b"}


class SpecialistRoutingTest(unittest.TestCase):
    def pick(self, text, cfg=None, installed=INSTALLED):
        return specialist_model(text, cfg or server.DEFAULTS, installed, "shosho")

    def test_defaults(self):
        self.assertEqual(server.DEFAULTS["coding_model"], "qwen3.5:4b")
        self.assertEqual(server.DEFAULTS["security_model"], "qwen3.5:4b")
        self.assertEqual(server.DEFAULTS["teacher_model"], "qwen3.5:4b")
        self.assertEqual(server.DEFAULTS["arabic_model"], "shosho")

    def test_coding_requests(self):
        for text in ("Fix the bug in app.js", "Explain this code: x = 1", "trace print(sum(range(2, 9, 2)))",
                     "Write a PowerShell command that lists hidden files", "اكتب سكريبت بايثون",
                     "Why does my Python script raise an exception?"):
            self.assertEqual(specialist_role(text), "coding_model", text)
            self.assertEqual(self.pick(text), "qwen3.5:4b", text)

    def test_security_requests(self):
        for text in ("Is this SHA256 hash known malware?", "Look up MITRE ATT&CK T1059",
                     "Check the reputation of example.test", "افحص سمعة الرابط ده", "إيه هي الثغرة دي؟"):
            self.assertEqual(specialist_role(text), "security_model", text)
            self.assertEqual(self.pick(text), "qwen3.5:4b", text)

    def test_everything_else_stays_on_the_main_model(self):
        for text in ("What is DNS?", "Summarize lecture.md", "What time is it (roughly)?",
                     "Give me the reference code only", "What device code is on this label?"):
            self.assertEqual(specialist_role(text), "", text)
            self.assertEqual(self.pick(text), "shosho", text)
        self.assertEqual(self.pick("اشرح الفايروول بمثال"), "shosho")

    def test_missing_specialist_falls_back_to_main(self):
        self.assertEqual(self.pick("Fix the bug in app.js", installed={"shosho:latest"}), "shosho")

    def test_fix_and_run_jobs_stay_on_shosho(self):
        self.assertEqual(server.DEFAULTS["debug_model"], "shosho")
        self.assertEqual(specialist_role("Fix the bug in app.js", coding=True), "debug_model")
        self.assertEqual(specialist_model("Fix the bug in app.js", server.DEFAULTS, INSTALLED, "shosho", coding=True),
                         "shosho")

    def test_user_can_send_coding_back_to_shosho(self):
        cfg = dict(server.DEFAULTS, coding_model="shosho")
        self.assertEqual(self.pick("Fix the bug in app.js", cfg), "shosho")

    def test_teacher_job_uses_qwen_by_default(self):
        cfg = dict(server.DEFAULTS)
        old_cfg, old_models, old_main = server.S.cfg, getattr(server.S, "local_models", set()), server.E.MODEL
        try:
            server.S.cfg, server.S.local_models, server.E.MODEL = cfg, INSTALLED, "shosho"
            self.assertEqual(server.job_model("teacher"), "qwen3.5:4b")
            self.assertEqual(server.job_model("chat"), "shosho")
        finally:
            server.S.cfg, server.S.local_models, server.E.MODEL = old_cfg, old_models, old_main


if __name__ == "__main__":
    unittest.main()
