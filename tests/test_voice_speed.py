"""Hands-free speed settings (20 Dec): the pause that ends a spoken request, Whisper's beam,
and one keep_alive for every model request."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import llm, voice_in  # noqa: E402

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


class FakeStream:
    """One second of talking, then silence, in 80 ms frames."""
    def __init__(self, talk_frames=12):
        self.n, self.talk = 0, talk_frames

    def read(self, frame):
        self.n += 1
        level = 3000 if self.n <= self.talk else 0
        return np.full((frame, 1), level, dtype=np.int16), False


class VoiceSpeedTest(unittest.TestCase):
    def test_end_quiet_is_kept_in_a_safe_range(self):
        self.assertEqual(voice_in.end_quiet_seconds(0.8), 0.8)
        self.assertEqual(voice_in.end_quiet_seconds(0.1), 0.5)
        self.assertEqual(voice_in.end_quiet_seconds(9), 3.0)
        self.assertEqual(voice_in.end_quiet_seconds("bad"), 1.2)
        self.assertEqual(voice_in.end_quiet_seconds(None), 1.2)

    @unittest.skipIf(np is None, "numpy not installed")
    def test_shorter_pause_stops_recording_sooner(self):
        def seconds(end_quiet):
            stream = FakeStream()
            voice_in.record_until_quiet(stream, np, 0.002, lambda: True, end_quiet=end_quiet)
            return stream.n * 1280 / 16000
        self.assertLess(seconds(0.8), seconds(1.2))
        self.assertAlmostEqual(seconds(0.8), 0.96 + 0.8, delta=0.1)

    def test_wake_word_keeps_the_setting(self):
        w = voice_in.WakeWord(lambda: None, 0.3, end_quiet=0.8)
        self.assertEqual(w.end_quiet, 0.8)
        self.assertEqual(voice_in.WakeWord(lambda: None).end_quiet, 1.2)

    def test_whisper_beam_is_clamped(self):
        self.assertEqual(voice_in.STT("x", beam=2).beam, 2)
        self.assertEqual(voice_in.STT("x", beam=0).beam, 5)
        self.assertEqual(voice_in.STT("x", beam=9).beam, 5)
        self.assertEqual(voice_in.STT("x").beam, 5)

    def test_every_request_uses_the_configured_keep_alive(self):
        sent = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def __iter__(self):
                return iter([b'{"message": {"content": "hi"}, "done": true}\n'])

        old_open, old_keep = llm.urllib.request.urlopen, llm.KEEP_ALIVE
        try:
            def fake_open(req, timeout=None):
                import json
                sent.update(json.loads(req.data))
                return Resp()
            llm.urllib.request.urlopen = fake_open
            llm.KEEP_ALIVE = "2h"
            list(llm.chat_stream("http://127.0.0.1:11434", "shosho", [{"role": "user", "content": "hi"}]))
            self.assertEqual(sent.get("keep_alive"), "2h")
            list(llm.chat_stream("http://127.0.0.1:11434", "shosho", [{"role": "user", "content": "hi"}], keep_alive="5m"))
            self.assertEqual(sent.get("keep_alive"), "5m")
        finally:
            llm.urllib.request.urlopen, llm.KEEP_ALIVE = old_open, old_keep


if __name__ == "__main__":
    unittest.main()
