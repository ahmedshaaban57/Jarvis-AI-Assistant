"""Small fixes from the Dec 13 2026 handoff work.

- Broken tool-call JSON from a small model is repaired instead of being sent as one blob.
- write_file and edit_file only say "Saved/Edited" after reading the file back from disk.
- An edit that changes nothing says so, and counts as not done.
- New phone-alert topics are long enough that nobody can guess them."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import agent, coder, llm  # noqa: E402


class RescueJsonTest(unittest.TestCase):
    def test_good_json(self):
        self.assertEqual(llm.rescue_json('{"path": "a.txt"}'), {"path": "a.txt"})

    def test_trailing_comma_and_fence(self):
        self.assertEqual(llm.rescue_json('```json\n{"path": "a.txt", "n": [1, 2,],}\n```'),
                         {"path": "a.txt", "n": [1, 2]})

    def test_missing_closing_brace(self):
        self.assertEqual(llm.rescue_json('{"command": "dir", "opts": {"x": 1'),
                         {"command": "dir", "opts": {"x": 1}})

    def test_python_style(self):
        self.assertEqual(llm.rescue_json("{'path': 'a.txt', 'force': True, 'n': None}"),
                         {"path": "a.txt", "force": True, "n": None})

    def test_hopeless_text_is_kept(self):
        self.assertEqual(llm.rescue_json("just do it"), {"input": "just do it"})

    def test_list_is_not_a_dict(self):
        self.assertEqual(llm.rescue_json("[1, 2]"), {"input": "[1, 2]"})


class Ctx:
    rya_scan, rya_folder = False, ""

    def __init__(self, cwd):
        self._cwd, self.backup_dir = cwd, os.path.join(cwd, ".bak")

    def cwd(self):
        return self._cwd

    def emit(self, ev):
        pass

    def notice(self, t):
        pass

    def approve(self, card):
        return True


class SavedMeansSavedTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "notes.txt")

    def test_write_reads_back(self):
        res = agent._run_tool(Ctx(self.d), "write_file", {"path": self.p, "content": "hello\n"}, "c1")
        self.assertIn("[on disk ", res["text"])
        self.assertTrue(res["preview"].startswith("saved"))

    def test_write_that_did_not_stick(self):
        with mock.patch.object(coder, "write_with_backup", lambda p, c, d: None):
            res = agent._run_tool(Ctx(self.d), "write_file", {"path": self.p, "content": "hello\n"}, "c1")
        self.assertEqual(res["preview"], "not saved")
        self.assertFalse(os.path.exists(self.p))

    def test_edit_reads_back_and_keeps_crlf(self):
        with open(self.p, "wb") as f:
            f.write(b"one\r\ntwo\r\n")
        res = agent._run_tool(Ctx(self.d), "edit_file", {"path": self.p, "search": "two", "replace": "three"}, "c2")
        self.assertTrue(res["preview"].startswith("edited"), res)
        with open(self.p, "rb") as f:
            self.assertEqual(f.read(), b"one\r\nthree\r\n")

    def test_edit_that_changes_nothing(self):
        with open(self.p, "w") as f:
            f.write("same\n")
        res = agent._run_tool(Ctx(self.d), "edit_file", {"path": self.p, "search": "same", "replace": "same"}, "c3")
        self.assertEqual(res["preview"], "no change")
        self.assertIn("no change", agent.NOT_DONE)
        self.assertIn("not saved", agent.NOT_DONE)


class AlertTopicTest(unittest.TestCase):
    def test_new_topic_is_long(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn('"jarvis-" + secrets.token_hex(16)', src)


if __name__ == "__main__":
    unittest.main()
