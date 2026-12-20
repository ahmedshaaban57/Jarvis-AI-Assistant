"""'No voice installed' must only show when no voice is installed (final review, 17 Dec 2026).

The work copy had en_US-lessac-medium on disk while its settings asked for Kokoro and
en_GB-alan-medium, so the sidebar said "No voice installed" although Jarvis could speak."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tts import TTS  # noqa: E402


class VoiceFallbackTest(unittest.TestCase):
    def make(self, *names):
        folder = tempfile.mkdtemp()
        for name in names:
            open(os.path.join(folder, name + ".onnx"), "wb").close()
        return TTS(folder, engine="kokoro", piper_voice="en_GB-alan-medium", log=lambda *a: None)

    def test_other_installed_voice_is_used(self):
        tts = self.make("en_US-lessac-medium")
        self.assertTrue(tts.available())
        self.assertEqual(tts.describe(), "Piper en_US-lessac-medium")

    def test_configured_voice_wins(self):
        self.assertEqual(self.make("en_GB-alan-medium", "en_US-lessac-medium").piper_name(), "en_GB-alan-medium")

    def test_arabic_only_is_not_an_english_voice(self):
        self.assertFalse(self.make("ar_JO-kareem-medium").available())

    def test_nothing_installed(self):
        self.assertFalse(self.make().available())


if __name__ == "__main__":
    unittest.main()
