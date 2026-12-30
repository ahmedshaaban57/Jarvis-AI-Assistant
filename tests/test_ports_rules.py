"""/ports groups the listening ports by fixed rules and keeps every number exactly as Windows gave it (29 Dec)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from plugins import ports  # noqa: E402

OUT = """135    0.0.0.0            svchost
445    ::                 System
6805   127.0.0.1          llama-server
11434  127.0.0.1          ollama
42050  ::1                OneDrive.Sync.Service
49664  0.0.0.0            lsass
49692  0.0.0.0            GlideXService
57100  0.0.0.0            GlideXService
33298  100.69.0.1         tailscaled
60000  0.0.0.0            mystery"""


class PortRules(unittest.TestCase):
    def test_groups_and_exact_numbers(self):
        text = ports.report(OUT)
        self.assertIn("**10 listening ports.** 3 can only be reached from this laptop", text)
        self.assertIn("1 are Windows' own background ports", text)
        self.assertIn("| GlideXService | 49692, 57100 |", text)
        self.assertIn("| mystery | 60000 | not known", text)
        self.assertIn("| tailscaled | 33298 |", text)
        self.assertNotIn("6805", text)               # local only: not in the reachable table
        self.assertNotIn("42050", text)

    def test_nothing_reachable(self):
        self.assertIn("Nothing is reachable", ports.report("11434  127.0.0.1          ollama"))

    def test_unreadable_output(self):
        self.assertIsNone(ports.report("garbage"))


if __name__ == "__main__":
    unittest.main()
