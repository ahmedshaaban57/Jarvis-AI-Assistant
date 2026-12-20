"""Sonnet's 120 labelled routing cases (task 21) must keep passing."""
import json
import os
import unittest

from core import agent


class RoutingCasesTest(unittest.TestCase):
    def test_all_cases(self):
        path = os.path.join(os.path.dirname(__file__), "routing_cases.json")
        cases = json.load(open(path, encoding="utf-8"))
        wrong = [c["text"] for c in cases if getattr(agent, c["fn"])(c["text"]) != c["want"]]
        self.assertEqual(wrong, [])
