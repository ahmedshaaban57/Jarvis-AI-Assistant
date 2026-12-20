"""A lone "What?" heard from near-silence is dropped; real speech, and a clear "What?", are kept."""
import io
import os
import sys
import unittest
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import voice_in  # noqa: E402


def wav(peak, seconds=2.0):
    t = np.arange(int(16000 * seconds)) / 16000
    pcm = (np.sin(2 * np.pi * 220 * t) * peak * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class Mishearing(unittest.TestCase):
    def make(self, text, doubt):
        logs = []
        stt = voice_in.STT("unused", "small", "en", log=logs.append)
        stt.load = lambda: object()

        def fake_pass(model, audio, lang, prompt):
            stt.last_doubt = doubt
            return text, type("Info", (), {"language": "en"})()

        stt._pass = fake_pass
        return stt, logs

    def test_quiet_what_is_dropped_and_logged_without_words(self):
        stt, logs = self.make("What?", 0.1)
        result = stt.transcribe(wav(0.01))
        self.assertEqual(result["text"], "")
        self.assertTrue(result["quiet"])
        self.assertIn("dropped", logs[-1])
        self.assertNotIn("What", logs[-1])

    def test_unsure_what_is_dropped_even_when_loud(self):
        stt, _ = self.make("What?", 0.7)
        self.assertEqual(stt.transcribe(wav(0.5))["text"], "")

    def test_clear_what_and_real_sentences_are_kept(self):
        stt, _ = self.make("What?", 0.05)
        self.assertEqual(stt.transcribe(wav(0.5))["text"], "What?")
        stt, logs = self.make("What time is it?", 0.1)
        self.assertEqual(stt.transcribe(wav(0.01))["text"], "What time is it?")
        self.assertIn("4 words", logs[-1])


if __name__ == "__main__":
    unittest.main()
