import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import diagnose, office  # noqa: E402


class NotesTest(unittest.TestCase):
    MD = ("# Deck\nsub\n\n## A\n- x\nNotes: plain\n\n## B\n- y\n**Notes:** bold\n\n"
          "## C\n- z\n*Speaker notes:* italic\n\n## D\n- w\n- Notes: bullet\n\n## E\n- v\n### Notes\nunder heading\n\n"
          "## F\n- Note: a real bullet, not notes\n")

    def test_all_note_styles_are_read(self):
        got = {s["title"]: s["notes"].strip() for s in office._slides(self.MD)}
        self.assertEqual(got["A"], "plain")
        self.assertEqual(got["B"], "bold")
        self.assertEqual(got["C"], "italic")
        self.assertEqual(got["D"], "bullet")
        self.assertEqual(got["E"], "under heading")
        self.assertEqual(got["F"], "")

    def test_result_reports_what_was_built(self):
        p = os.path.join(tempfile.mkdtemp(), "d.pptx")
        r = office.make(p, self.MD)
        self.assertIn("speaker notes on 5 of them", r)
        self.assertIn("0 tables", r)


class NotRecognizedTest(unittest.TestCase):
    def test_pasted_not_recognized_is_not_blamed_on_arguments(self):
        t = diagnose.verdict("python", "python a.py", True, None, None,
                             "python : The term 'python' is not recognized as the name of a cmdlet")
        self.assertIn("NEW", t)
        self.assertNotIn("arguments", t)

    def test_plain_command_keeps_old_answer(self):
        self.assertIn("arguments", diagnose.verdict("python", "python a.py", True, None, None, "python a.py"))


if __name__ == "__main__":
    unittest.main()
