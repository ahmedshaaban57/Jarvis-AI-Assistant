"""Starting Jarvis must not load the speech library (about a second): the model folder name and the
"is it installed" check work without importing faster-whisper (30 Dec)."""
import subprocess
import sys
import unittest
from unittest.mock import patch

from core import voice_in


class LazySpeechImport(unittest.TestCase):
    def test_model_folder_names_without_the_library(self):
        self.assertEqual(voice_in.repo_folder("small"), "models--Systran--faster-whisper-small")
        self.assertEqual(voice_in.repo_folder("large"), "models--Systran--faster-whisper-large-v3")
        self.assertEqual(voice_in.repo_folder("turbo"), "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo")
        self.assertEqual(voice_in.repo_folder("medium.en"), "models--Systran--faster-whisper-medium.en")

    def test_installed_is_false_when_the_library_is_blocked(self):
        with patch.dict(sys.modules, {"faster_whisper": None}):
            self.assertFalse(voice_in.STT.installed())

    def test_checks_do_not_import_the_library(self):
        code = ("import sys; from core import voice_in; voice_in.repo_folder('small'); voice_in.STT.installed(); "
                "print('faster_whisper' in sys.modules)")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)


if __name__ == "__main__":
    unittest.main()
