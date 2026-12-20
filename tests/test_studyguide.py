"""Offline study-guide engine.  python -m pytest tests/test_studyguide.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import studyguide as SG  # noqa: E402

SECTION = (
    "A subnet splits one network into smaller ones.\n\n"
    "The mask marks network vs host bits.\n\n"
    "**In practice:** In Wireshark, ARP stays inside a subnet; a /26 gives 62 hosts.\n\n"
    "**Key terms:** Subnet — a slice of a network; Mask — marks the network bits")

QUIZ = (
    "Q: How many host bits in a /26?\n"
    "A) 4\nB) 6\nC) 8\nD) 2\n"
    "Answer: B\nWhy: 32 minus 26 is 6.\n\n"
    "Q: What does the mask do?\n"
    "A) Encrypts\nB) Splits network and host\nC) MACs\nD) Routes\n"
    "Answer: B\nWhy: It marks network vs host bits.")


class ParseTest(unittest.TestCase):
    def test_outline_cleans_numbering_and_dedupes(self):
        raw = "1. What it is\n2. The mask\n- The mask\n* VLSM\nHere are the headings"
        titles = SG.outline("Subnetting", lambda p, s="": raw)
        self.assertEqual(titles[:3], ["What it is", "The mask", "VLSM"])
        self.assertNotIn("Here are the headings", titles)

    def test_section_splits_body_practice_terms(self):
        s = SG.section("Subnetting", "The mask", ["The mask"], lambda p, sy="": SECTION)
        self.assertNotIn("In practice", s["body"])          # callout pulled out of the body
        self.assertNotIn("Key terms", s["body"])
        self.assertTrue(s["practice"].startswith("In Wireshark"))
        self.assertEqual(s["terms"][0], ("Subnet", "a slice of a network"))
        self.assertEqual(len(s["terms"]), 2)

    def test_quiz_parses_each_question(self):
        q = SG.quiz("Subnetting", "text", lambda p, sy="": QUIZ)
        self.assertEqual(len(q), 2)
        self.assertEqual(q[0]["answer"], 1)                 # 'B'
        self.assertEqual(len(q[0]["options"]), 4)
        self.assertIn("32 minus 26", q[0]["explain"])

    def test_quiz_empty_when_unparseable(self):
        self.assertEqual(SG.quiz("x", "t", lambda p, sy="": "no questions here"), [])


class AssembleTest(unittest.TestCase):
    def setUp(self):
        self.secs = [SG.section("Subnetting", "The mask", ["The mask"], lambda p, sy="": SECTION)]
        self.qz = SG.quiz("Subnetting", "t", lambda p, sy="": QUIZ)

    def test_markdown_has_no_quiz_but_has_terms_table(self):
        md = SG.to_markdown("Subnetting", self.secs)
        self.assertIn("## The mask", md)
        self.assertIn("| Term | Meaning |", md)
        self.assertIn("**In practice:**", md)
        self.assertNotIn("host bits in a /26", md)          # quiz stays out of the Word source

    def test_html_has_quiz_and_sections(self):
        h = SG.to_html("Subnetting", self.secs, self.qz)
        self.assertIn("QUIZ=", h)
        self.assertIn("host bits in a /26", h)              # quiz IS in the HTML
        self.assertIn("<section>", h)
        self.assertIn("In practice", h)

    def test_html_escapes_content(self):
        secs = [{"title": "A <b>x</b>", "body": "1 < 2 & 3", "practice": "", "terms": []}]
        h = SG.to_html("T & <i>", secs, [])
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("&lt;b&gt;", h)

    def test_build_writes_both_files(self):
        d = tempfile.mkdtemp()

        def fake_office_make(path, md):
            open(path, "w").write(md)                       # stand in for office.make
        out = SG.build("Subnetting Basics", self.secs, self.qz, d, fake_office_make)
        self.assertTrue(os.path.isfile(out["docx"]))
        self.assertTrue(os.path.isfile(out["html"]))
        self.assertTrue(out["docx"].endswith(".docx"))
        self.assertTrue(out["html"].endswith(".html"))


class FolderTest(unittest.TestCase):
    def test_numbered_subfolders_increment(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "01_Old"))
        os.makedirs(os.path.join(root, "02_Older"))
        p, n = SG.next_primer_dir(root, "VLSM & Subnetting!")
        self.assertEqual(n, 3)
        self.assertEqual(os.path.basename(p), "03_VLSM_Subnetting")
        self.assertTrue(os.path.isdir(p))

    def test_first_primer_is_01(self):
        _, n = SG.next_primer_dir(tempfile.mkdtemp(), "First")
        self.assertEqual(n, 1)

    def test_primers_root_uses_onedrive_desktop_when_present(self):
        home = tempfile.mkdtemp()
        os.makedirs(os.path.join(home, "OneDrive", "Desktop"))
        root = SG.primers_root(home)
        self.assertIn(os.path.join("OneDrive", "Desktop", "Learning Primers"), root)


if __name__ == "__main__":
    unittest.main()
