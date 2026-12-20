import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from core import turn_guidance as guidance

with patch.object(sys, "path", [str(Path(__file__).parent)] + sys.path):
    import scoreboard


class BenchmarkTests(unittest.TestCase):
    def test_categories_and_comparison(self):
        source = Path(__file__).with_name("real_requests.json")
        cases = scoreboard.cases(json.loads(source.read_text(encoding="utf8")), True)
        self.assertGreaterEqual(len(cases), 40)
        with tempfile.TemporaryDirectory() as folder, patch("builtins.print") as output:
            root = Path(folder)
            history = root / "selftest-history.json"
            history.write_text('{"tests":{"past":[true]}}')
            for status in ("FAIL", "PASS"):
                scores = scoreboard.record(root, "local", [dict(c, seconds=1, status=status) for c in cases])
            self.assertEqual(scores["total"], [len(cases)]*3)
            self.assertIn("+100.0 pp", str(output.call_args_list))
            stored = json.loads(history.read_text())
            self.assertTrue(stored["tests"]["past"])
            self.assertEqual(len(stored["benchmarks"]), 2)

    def test_artifact_and_read_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "broken.py"
            file.write_text("print(13+24)")
            self.assertTrue(scoreboard.correct_sum(file))
            file.write_text("print(37)\nraise ValueError")
            self.assertFalse(scoreboard.correct_sum(file))
            self.assertFalse(scoreboard.validate(16, "Example Domain", [], folder, [], ""))

    def test_explicit_reads(self):
        self.assertEqual(guidance.requested_read("افتح https://example.org/", [])[0], "read_webpage")
        self.assertEqual(guidance.requested_read("في draft.md ايه؟", ["draft.md"])[2], "draft.md")
        for text in ("do not read notes.md", "How to read notes.md?", "read notes.md\nattached data",
                     "read https://example.org/ offline", "write notes.md if missing"):
            self.assertIsNone(guidance.requested_read(text, ["notes.md"]))

    def test_repair_advice(self):
        gap = guidance.draft_gap
        self.assertIn("supplied", " ".join(guidance.guidance("Make flashcards from this glossary.")))
        self.assertTrue(gap("fix x.py", chr(96)*3 + "python\nprint(\n" + chr(96)*3))

    def test_fallback_replaces_only_a_bare_unknown(self):
        reply = guidance.constrained_reply
        self.assertEqual(reply('Say "not available" if you do not know.', "I’m not sure."), "not available")
        self.assertEqual(reply("لو مش عندك قول unavailable", "No idea"), "unavailable")
        useful = "I'm not sure. Check the Wi-Fi password on the label under your router."
        self.assertEqual(reply("What's my Wi-Fi password? Say unknown if you don't know.", useful), useful)
        self.assertEqual(reply("If unsure, say unknown.", "Not sure; ask your provider."), "Not sure; ask your provider.")
        self.assertEqual(reply("What is your best guess?", "I don't know."), "I don't know.")
        self.assertEqual(reply("Say the date. If you don't know, return unknown.", "Not sure."), "unknown")
        self.assertEqual(reply("If you are unsure, say unknown.", "I don't know. Try Settings."), "I don't know. Try Settings.")

    def test_script_links_only_when_requested(self):
        from core import web
        page = b'<p>Example</p><script src=/content.js></script>'
        url = "https://site.test/"
        script = b'insert("<a href=https://target.test/help>More</a>")'
        with patch.object(web, "is_private_host", return_value=False), patch.object(web, "_get") as get:
            get.side_effect = [(page, "text/html", url), (page, "text/html", url),
                               (script, "text/javascript", url + "content.js")]
            self.assertNotIn("target.test", web.fetch(url)["text"])
            self.assertIn("More (https://target.test/help)", web.fetch(url, include_links=True)["text"])
            self.assertEqual(get.call_count, 3)
            self.assertFalse(web.script_anchors("<script src=//other.test/code.js>", url))
            self.assertEqual(get.call_count, 3)

    def test_quick_and_visual_checks(self):
        import base64
        for i in scoreboard.VISION:
            self.assertTrue(base64.b64decode(scoreboard.image_for(i)).startswith(b"\x89PNG"))
        for i, (_, expected) in {**scoreboard.QUICK, **scoreboard.VISION}.items():
            with self.subTest(case=i):
                self.assertTrue(scoreboard.validate(i, expected, [], None, [], ""))
                self.assertFalse(scoreboard.validate(i, "No answer", [], None, [], ""))

    def test_specialist_only_when_installed(self):
        from core.request_routing import specialist_model
        cfg = dict(coding_model="coder:4b", debug_model="coder:4b", arabic_model="arabic")
        installed = {"coder:4b", "arabic:latest"}
        self.assertEqual(specialist_model("Fix code", cfg, installed, "default", coding=True), "coder:4b")
        self.assertEqual(specialist_model("اقرا الملف", cfg, installed, "default"), "arabic")
        self.assertEqual(specialist_model("اقرا الملف", cfg, {"arabic:7b"}, "default"), "default")
