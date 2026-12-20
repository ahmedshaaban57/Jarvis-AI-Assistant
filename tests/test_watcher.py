import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.watcher import Watcher  # noqa: E402


def fresh():
    w = Watcher(os.path.join(tempfile.mkdtemp(), "watchers.json"))
    w.stop()                                   # don't let the background poll race the test
    return w


def append(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.log = os.path.join(tempfile.mkdtemp(), "auth.log")
        append(self.log, "old line, an error from before\n")   # pre-existing content

    def test_only_new_matching_lines_are_reported(self):
        w = fresh()
        w.add(self.log, "error")
        self.assertEqual(w.check_once(), [])                    # nothing new yet; the old line is ignored
        append(self.log, "all good here\n")
        append(self.log, "Failed: an ERROR occurred\n")
        append(self.log, "fine again\n")
        hits = w.check_once()
        self.assertEqual([line for _, line in hits], ["Failed: an ERROR occurred"])

    def test_partial_line_waits_for_the_newline(self):
        w = fresh()
        w.add(self.log, "error")
        append(self.log, "an error with no newline yet")       # no trailing \n
        self.assertEqual(w.check_once(), [])                    # held back
        append(self.log, "\n")
        self.assertEqual([l for _, l in w.check_once()], ["an error with no newline yet"])

    def test_rotation_resets_and_keeps_watching(self):
        w = fresh()
        w.add(self.log, "error")
        append(self.log, "first error\n")
        w.check_once()
        with open(self.log, "w", encoding="utf-8") as f:        # rotated/truncated
            f.write("fresh error after rotate\n")
        self.assertEqual([l for _, l in w.check_once()], ["fresh error after rotate"])

    def test_regex_and_plain_text_both_work(self):
        w = fresh()
        w.add(self.log, r"Failed password for \w+")            # a real regex
        append(self.log, "Failed password for root from 10.0.0.9\n")
        append(self.log, "accepted password for ahmed\n")
        self.assertEqual(len(w.check_once()), 1)

    def test_invalid_regex_falls_back_to_substring(self):
        w = fresh()
        w.add(self.log, "cost (is) [high")                     # not a valid regex
        append(self.log, "the cost (is) [high today\n")
        self.assertEqual(len(w.check_once()), 1)

    def test_add_validation_remove_and_list(self):
        w = fresh()
        self.assertIn("error", w.add("", "x"))                 # missing path
        self.assertIn("error", w.add(self.log, ""))            # missing pattern
        jid = w.add(self.log, "error")["job"]["id"]
        self.assertEqual(len(w.list()), 1)
        w.remove(jid)
        self.assertEqual(w.list(), [])

    def test_on_match_callback_fires(self):
        got = []
        w = Watcher(os.path.join(tempfile.mkdtemp(), "w.json"), on_match=lambda job, line: got.append(line))
        w.stop()
        w.add(self.log, "error")
        append(self.log, "boom error\n")
        for job, line in w.check_once():
            w.on_match(job, line)
        self.assertEqual(got, ["boom error"])


if __name__ == "__main__":
    unittest.main()
