import unittest
from unittest.mock import patch

import server


class OfflinePluginTests(unittest.TestCase):
    def setUp(self):
        for key in ("plugins", "plugin_errors"):
            p = patch.object(server.S, key, {})
            p.start()
            self.addCleanup(p.stop)
        server.load_plugins()

    def check(self, name, sample, expected):
        run = server.S.plugins[name]["mod"].run
        self.assertIn(expected, run(sample, None)["show"])
        self.assertIn("/" + name, run("invalid", None)["show"])
        self.assertIn("100000", run("x"*100001, None)["show"])

    def test_different_digests(self):
        run = server.S.plugins["checksum"]["mod"].run
        self.assertIn("Mismatch", run("a"*64 + " " + "b"*64, None)["show"])

    def test_loglevels(self):
        self.check("loglevels", "INFO start\nERROR disk full", "First error on line 2")

    def test_eventids(self):
        self.check("eventids", "Event ID,Level\n4625,Warning\n4625,Warning", "4625 = 2")

    def test_ryacount(self):
        self.check("ryacount", "{\"flagged\":[{\"verdict\":\"suspicious\"}]}", "suspicious = 1")

    def test_checksum(self):
        self.check("checksum", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "Match")

    def test_cards(self):
        self.check("cards", "ذاكرة: memory\nCPU: processor", "A1. memory")

    def test_csvcheck(self):
        self.check("csvcheck", "id,total\n1,\n1,\n2", "Duplicates = 1")

    def test_todos(self):
        self.check("todos", "done\n# FIXME: parser\n- [ ] docs", "2. # FIXME")

    def test_protocols(self):
        self.check("protocols", "No.,Protocol\n1,DNS\n2,TLSv1.3\n3,DNS", "DNS = 2")
