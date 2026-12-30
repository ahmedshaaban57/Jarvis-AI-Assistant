"""An Arabic reply uses the installed offline Piper Arabic voice when the online voice gives no audio
(live check 30 Dec: the online voice returned nothing and the reply was read English-only)."""
import os
import tempfile
import unittest
from unittest import mock

from core import tts


class ArabicVoiceOrder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = tts.TTS(self.tmp.name, log=lambda *_: None)

    def test_online_voice_first(self):
        with mock.patch.object(self.t, "_edge_wav", return_value=b"edge"), \
                mock.patch.object(self.t, "_load_arabic") as offline:
            self.assertEqual(self.t._speak_arabic("مرحبا"), b"edge")
            offline.assert_not_called()

    def test_offline_piper_voice_when_online_gives_nothing(self):
        with mock.patch.object(self.t, "_edge_wav", return_value=None), \
                mock.patch.object(self.t, "_load_arabic", return_value=object()), \
                mock.patch.object(self.t, "_piper_wav", return_value=b"kareem") as piper, \
                mock.patch.object(self.t, "_windows_arabic_wav") as windows:
            self.assertEqual(self.t._speak_arabic("مرحبا"), b"kareem")
            self.assertEqual(piper.call_args[0][1], "مرحبا")
            windows.assert_not_called()

    def test_windows_voice_last(self):
        with mock.patch.object(self.t, "_edge_wav", return_value=None), \
                mock.patch.object(self.t, "_load_arabic", return_value=None), \
                mock.patch.object(self.t, "_windows_arabic_wav", return_value=b"win"):
            self.assertEqual(self.t._speak_arabic("مرحبا"), b"win")

    def test_a_broken_offline_voice_falls_through(self):
        with mock.patch.object(self.t, "_edge_wav", return_value=None), \
                mock.patch.object(self.t, "_load_arabic", return_value=object()), \
                mock.patch.object(self.t, "_piper_wav", side_effect=RuntimeError("bad model")), \
                mock.patch.object(self.t, "_windows_arabic_wav", return_value=None):
            self.assertIsNone(self.t._speak_arabic("مرحبا"))

    def test_no_arabic_voice_file_means_none_loaded(self):
        self.assertFalse(self.t.arabic_ok())
        self.assertIsNone(self.t._load_arabic())
        self.assertFalse(os.listdir(self.tmp.name))


if __name__ == "__main__":
    unittest.main()
