import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.agent import drop_cd_to_cwd  # noqa: E402


class DropCdToWorkingFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ctx = types.SimpleNamespace(cwd=lambda: self.tmp)

    def test_quoted_cd_to_working_folder_is_dropped(self):
        self.assertEqual(drop_cd_to_cwd(f'cd "{self.tmp}" ; python scores.py', self.ctx), "python scores.py")

    def test_set_location_and_double_ampersand(self):
        self.assertEqual(drop_cd_to_cwd(f"Set-Location {self.tmp} && python last.py", self.ctx), "python last.py")

    def test_dot_is_the_working_folder(self):
        self.assertEqual(drop_cd_to_cwd("cd . ; dir", self.ctx), "dir")

    def test_cd_elsewhere_is_kept(self):
        other = tempfile.mkdtemp()
        cmd = f'cd "{other}" ; python scores.py'
        self.assertEqual(drop_cd_to_cwd(cmd, self.ctx), cmd)

    def test_cd_alone_or_no_cd_is_kept(self):
        self.assertEqual(drop_cd_to_cwd(f'cd "{self.tmp}"', self.ctx), f'cd "{self.tmp}"')
        self.assertEqual(drop_cd_to_cwd("python scores.py", self.ctx), "python scores.py")


if __name__ == "__main__":
    unittest.main()
