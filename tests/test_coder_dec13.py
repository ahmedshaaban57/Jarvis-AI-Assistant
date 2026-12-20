"""File editing keeps the file's encoding and line endings (Dec 13 2026 review).

Before: an Arabic Windows (cp1256) file of even length was read as UTF-16 garbage, CRLF files got
LF lines mixed in, and two edits in the same second overwrote the first backup."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import coder  # noqa: E402


class EncodingTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def _file(self, raw, name="t.py"):
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(raw)
        return p

    def test_arabic_codepage_reads_right_at_any_length(self):
        for txt in ["# تعليق عربي\nx = 1\n", "# ملاحظة\nprint('مرحبا')\n"]:
            self.assertEqual(coder.read_text(self._file(txt.encode("cp1256"))), txt)

    def test_utf16_with_bom_still_reads(self):
        txt = "Write-Host 'مرحبا'\r\n"
        self.assertEqual(coder.read_text(self._file(txt.encode("utf-16"), "a.ps1")), txt)

    def test_write_keeps_encoding(self):
        for enc in ("utf-8-sig", "utf-16", "cp1256"):
            p = self._file("x = 'مرحبا'\n".encode(enc), f"{enc}.py")
            coder.write_with_backup(p, "x = 'أهلا'\n", os.path.join(self.d, "bk"))
            with open(p, "rb") as f:
                self.assertEqual(f.read(), "x = 'أهلا'\n".encode(enc), enc)

    def test_two_backups_in_one_second(self):
        p = self._file(b"v1\n")
        b1 = coder.write_with_backup(p, "v2\n", os.path.join(self.d, "bk"))
        b2 = coder.write_with_backup(p, "v3\n", os.path.join(self.d, "bk"))
        self.assertNotEqual(b1, b2)
        with open(b1, "rb") as f:
            self.assertEqual(f.read(), b"v1\n")

    def test_crlf_stays_crlf(self):
        c = "def f():\r\n    return 1\r\n\r\nprint(f())\r\n"
        new = coder.apply_block(c, "    return 1\n", "    return 2\n    # two\n")
        self.assertEqual(new, "def f():\r\n    return 2\r\n    # two\r\n\r\nprint(f())\r\n")


if __name__ == "__main__":
    unittest.main()
