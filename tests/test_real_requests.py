"""Keep the real-use cases available to the phase 8 benchmark without running a model in CI."""
import json
from pathlib import Path
import unittest


class RealUseCases(unittest.TestCase):
    def test_cases(self):
        cases = json.loads(Path(__file__).with_name("real_requests.json").read_text(encoding="utf8"))
        self.assertEqual([case["id"] for case in cases], list(range(1, 31)))
        self.assertEqual(len({case["prompt"] for case in cases}), 30)
        for case in cases:
            self.assertTrue(case["prompt"].strip())
            self.assertTrue(case["expected"])
            self.assertTrue(all(isinstance(term, str) and term for term in case["expected"]))
