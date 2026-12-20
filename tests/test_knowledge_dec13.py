"""Searching his files must not pass off an unrelated passage as the answer (Dec 13 2026 review).

With meaning-search on, a question his files don't cover still returned 6 passages, shown to the
model as "6 passages" with nothing saying they didn't match."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import agent  # noqa: E402
from core.knowledge import Knowledge  # noqa: E402


class Ctx:
    def __init__(self, kb):
        self.knowledge = kb


class LooseMatchTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "lecture1.txt"), "w", encoding="utf-8") as f:
            f.write("Firewalls filter packets by port and protocol. iptables and nftables are Linux firewalls.")
        self.kb = Knowledge(os.path.join(tempfile.mkdtemp(), "kb.db"))
        with mock.patch.object(Knowledge, "_embed", lambda s, t: [1.0, 0.0]):
            self.kb.add_folder(d)               # starts an index run in the background
            for _ in range(200):
                if not self.kb.job["running"] and self.kb.job["finished"]:
                    break
                time.sleep(0.02)
            self.kb.reindex(wait=True)

    def search(self, q):
        with mock.patch.object(Knowledge, "_embed", lambda s, t: [1.0, 0.0]):
            return agent._run_tool(Ctx(self.kb), "search_my_files", {"query": q}, "c1")

    def test_unrelated_question_is_flagged(self):
        res = self.search("capital of France")
        self.assertIn("loosely related", res["text"])
        self.assertEqual(res["preview"], "1 loose matches")

    def test_real_match_is_not_flagged(self):
        res = self.search("firewalls ports")
        self.assertNotIn("loosely related", res["text"])


class EmbedRetryTest(unittest.TestCase):
    def test_dead_embed_model_is_tried_again_later(self):
        from core import knowledge, recall
        for cls, mod in ((Knowledge, knowledge), (recall.Recall, recall)):
            obj = cls(os.path.join(tempfile.mkdtemp(), "x.db"), ollama="http://127.0.0.1:9")
            self.assertIsNone(obj._embed("hi"))          # nothing listening: fails
            self.assertFalse(obj._embed_ok)
            obj._embed_failed_at -= 301                  # five minutes later
            with mock.patch.object(mod.urllib.request, "urlopen") as op:
                op.return_value.__enter__.return_value.read.return_value = b'{"embedding": [0.5, 0.5]}'
                with mock.patch.object(mod.json, "load", lambda r: {"embedding": [0.5, 0.5]}):
                    self.assertEqual(obj._embed("hi"), [0.5, 0.5])


if __name__ == "__main__":
    unittest.main()
