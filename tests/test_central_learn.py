"""Unit tests for the Central 'learn about me' feature: the trigger and the Wellness profile."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import central


class FakeCentral:
    """Stands in for core.central.Central: answers the two GETs Wellness.profile() makes."""
    def __init__(self, doc, plan):
        self._doc, self._plan = doc, plan

    def request(self, app, method, path, body=None):
        if path == "/api/data":
            return 200, self._doc
        if path == "/api/data?view=plan":
            return 200, self._plan
        raise central.CentralError("unexpected path " + path)


class WellnessProfileTest(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "signedIn": True,
            "habitstack_v3": json.dumps({"days": [
                {"id": "monday", "tasks": [{"title": "Read 20 min"}, {"title": "Stretch"}]},
                {"id": "tuesday", "tasks": [{"title": "Read 20 min"}]},   # duplicate title collapses
            ]}),
            "creatine_v1": json.dumps({"phase": "maintenance", "maintDose": 5, "waterGoal": 3000}),
            "nutr_v1": json.dumps({"goals": {"water": 2500}}),
        }
        self.plan = {"schedule": {
            "0": [{"name": "Vitamin D", "dose": "1000 IU"}],
            "1": [{"name": "Vitamin D", "dose": "1000 IU"}, {"name": "Omega-3"}],
        }}
        self.w = central.Wellness(FakeCentral(self.doc, self.plan))

    def test_supplements_deduped_with_doses(self):
        prof = self.w.profile()
        self.assertEqual(prof["supplements"], ["Vitamin D (1000 IU)", "Omega-3"])

    def test_habits_deduped(self):
        prof = self.w.profile()
        self.assertEqual(prof["habits"], ["Read 20 min", "Stretch"])

    def test_creatine_and_water(self):
        prof = self.w.profile()
        self.assertEqual(prof["creatine"], "maintenance, 5 g/day")
        self.assertEqual(prof["water_goal"], 2500)   # nutr goal overrides creatine waterGoal

    def test_plan_missing_falls_back_to_saved_schedule(self):
        doc = dict(self.doc)
        doc["vitasched_v1"] = json.dumps({"customSchedule": {"3": [{"name": "Magnesium", "dose": "200 mg"}]}})
        w = central.Wellness(FakeCentral(doc, {}))   # empty plan
        self.assertEqual(w.profile()["supplements"], ["Magnesium (200 mg)"])


if __name__ == "__main__":
    unittest.main()
