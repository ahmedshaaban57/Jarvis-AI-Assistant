"""Optional property checks against synthetic strings only."""

import unittest

from core import arabic_skills, lectures, secretscan

try:
    from hypothesis import given, settings, strategies as st
except ImportError as exc:
    raise unittest.SkipTest("Hypothesis is not installed") from exc


class PropertyChecks(unittest.TestCase):
    @settings(max_examples=80, database=None)
    @given(st.text(alphabet=st.characters(min_codepoint=0, max_codepoint=0x10FFFF), max_size=150))
    def test_arabic_normalizer_is_idempotent(self, text):
        normal = arabic_skills.norm(text)
        self.assertEqual(arabic_skills.norm(normal), normal)
        self.assertIsNone(arabic_skills.DIACRITICS.search(normal))

    @settings(max_examples=80, database=None)
    @given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=20, max_size=38),
           st.sampled_from(["sk-", "gsk_", "ghp_"]))
    def test_synthetic_key_is_redacted(self, token, prefix):
        marker = prefix + token
        clean, count = secretscan.redact("Fixture (" + marker + ")")
        self.assertNotIn(marker, clean)
        self.assertEqual(count, 1)

    @settings(max_examples=80, database=None)
    @given(st.text(max_size=130), st.integers(min_value=1, max_value=999))
    def test_lecture_numbers_in_unusual_filenames(self, text, number):
        filename = f"Lecture {number} - {text.replace('/', '_').replace(chr(92), '_')}.pdf"
        self.assertEqual(lectures.file_number(filename), number)
        parsed = lectures.file_number(text)
        if parsed is not None:
            self.assertIn(parsed, range(1000))
