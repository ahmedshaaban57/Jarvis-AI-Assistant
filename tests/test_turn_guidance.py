import unittest

from core.turn_guidance import guidance


class TurnGuidanceTest(unittest.TestCase):
    def test_exact_format(self):
        for text in ("one line please", "جاوب بنعم فقط", "قول unknown وبس", "المجموع بس"):
            self.assertIn("literal answer", " ".join(guidance(text)))
        self.assertFalse(guidance("explain this in detail"))

    def test_dry_run(self):
        from core.turn_guidance import explain_code
        self.assertTrue(explain_code("trace this without running it"))
        self.assertIn("dry run", " ".join(guidance("trace ده بدون تشغيل")))
        for s in ("PS من غير تنفيذ", "PowerShell متشغلوش"):
            self.assertIn("$LASTEXITCODE", " ".join(guidance(s)))
        self.assertFalse(explain_code("run this script"))

    def test_named_documents(self):
        from core.agent import named_files
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from types import SimpleNamespace
        with TemporaryDirectory() as folder:
            ctx = SimpleNamespace(cwd=lambda: folder)
            for ext in ("xlsx", "xlsm", "pptx", "docx", "pdf"):
                name = "grades." + ext
                Path(folder, name).touch()
                self.assertEqual(named_files(ctx, "اقرا " + name + "، absent.txt"), [name])

    def test_study_in_chat(self):
        from core.turn_guidance import inline_study
        for text in ("make flash crads", "سؤال وجواب من الملف", "flashcards from chapter 2"):
            self.assertTrue(inline_study(text))
            self.assertIn("in chat", " ".join(guidance(text)))
        for text in ("save flashcards", "export flash cards", "احفظ سؤال وجواب", "edit flashcards.py"):
            self.assertFalse(inline_study(text))

    def test_page_links_are_text_only(self):
        from core.web import html_to_text
        page = ('<p><a href="/guide"><b>Guide</b></a></p><a href="javascript:bad()">skip</a>'
                '<a href="?private=yes">query</a><a href="https://bad@site.test">login</a>')
        text = html_to_text(page, "https://example.org/start")[1]
        self.assertIn("Guide (https://example.org/guide)", text)
        for value in ("javascript:", "private=yes", "bad@"):
            self.assertNotIn(value, text)
