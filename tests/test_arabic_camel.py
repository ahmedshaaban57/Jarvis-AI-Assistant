"""Phase 24 left the optional CAMeL Tools normaliser for later. Jarvis's own norm() already does
everything CAMeL's alef / alef-maqsura / ta-marbuta / diacritics normalising does (and also folds
hamza seats and tatweel), so CAMeL (which pulls in torch) is not needed. This test proves it
whenever CAMeL happens to be installed."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.arabic_skills import norm  # noqa: E402

try:
    from camel_tools.utils.dediac import dediac_ar
    from camel_tools.utils.normalize import (normalize_alef_ar, normalize_alef_maksura_ar,
                                             normalize_teh_marbuta_ar, normalize_unicode)
except ImportError:      # optional: most installs don't have it
    dediac_ar = None

SAMPLES = ["صِيَانَةُ الشَّبَكَةِ", "أَإِآٱ", "مُسْتَشْفى المدرسة", "لؤلؤ على شاطئ البحر",
           "إكسيل والمراجعة", "ســـلام", "مكتبة القاهرة الكبرى"]


@unittest.skipIf(dediac_ar is None, "CAMeL Tools not installed")
class CamelAgreementTest(unittest.TestCase):
    def camel(self, text):
        return normalize_teh_marbuta_ar(normalize_alef_maksura_ar(normalize_alef_ar(dediac_ar(
            normalize_unicode(text)))))

    def test_jarvis_norm_covers_camel_normalising(self):
        for text in SAMPLES:
            with self.subTest(text=text):
                self.assertEqual(norm(self.camel(text)), norm(text))


class JarvisNormTest(unittest.TestCase):
    def test_folds_the_same_letters_without_camel(self):
        self.assertEqual(norm("مُسْتَشْفى المدرسة"), "مستشفي المدرسه")
        self.assertEqual(norm("أَإِآٱ"), "اااا")


if __name__ == "__main__":
    unittest.main()
