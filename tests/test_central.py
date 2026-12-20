"""Central and Wellness from Jarvis, against tests/mock_central.py.  python -m pytest tests/test_central.py"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import mock_central as MC  # noqa: E402
from core import accounts, central as C  # noqa: E402

KEY = "cj_" + "a" * 43
FRIEND = "cj_" + "b" * 43
TUE = dt.date(2026, 11, 24)            # a Tuesday: getDay() == 2


class CentralTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.base = MC.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        MC.reset()
        MC.PLAN.update({str(d): [] for d in range(7)})
        MC.PLAN["2"] = [
            {"id": "vitd", "name": "Vitamin D3", "dose": "1 cap", "timing": "Morning"},
            {"id": "omega", "name": "Omega 3", "dose": "2 caps", "timing": "Morning"},
            {"id": "zinc", "name": "Zinc", "dose": "1 tab", "timing": "Midday"},
            {"id": "mag", "name": "Magnesium Glycinate", "dose": "2 caps", "timing": "Evening", "note": "before bed"}]
        self.dir = tempfile.mkdtemp()
        self.acc = accounts.Accounts(self.dir)
        C.today = lambda: TUE                         # the tests live on one fixed Tuesday
        self.yes = lambda *a: True
        self.asked = []

        def ask(service, action, summary, ok):
            self.asked.append(summary)
            return True
        self.ask = ask

    def connect(self, key=KEY):
        return self.acc.connect_central(key, self.base)

    # ---- connecting -----------------------------------------------------------------------
    def test_connect_and_status(self):
        self.assertEqual(self.connect(), "ahmed")
        st = self.acc.status()["central"]
        self.assertTrue(st["connected"]) and self.assertEqual(st["apps"], ["Wellness"])
        self.assertIn("wellness", self.acc.connected())
        self.assertTrue(any(t["function"]["name"] == "wellness" for t in self.acc.schemas(
            lambda n, d, p, r: {"function": {"name": n}})))
        self.assertNotIn(KEY, json.dumps(st))                      # the key never goes back to the window

    def test_wrong_key_shapes_and_refused_keys(self):
        with self.assertRaises(accounts.AccountError):
            self.acc.connect_central("sk-not-central", self.base)
        with self.assertRaises(accounts.AccountError) as e:
            self.acc.connect_central("cj_" + "z" * 43, self.base)
        self.assertIn("revoked", str(e.exception))
        self.assertNotIn("wellness", self.acc.connected())

    def test_key_is_stored_encrypted_or_at_least_not_in_status(self):
        self.connect()
        raw = open(os.path.join(self.dir, "central.json"), encoding="utf-8").read()
        self.assertNotIn("aaaaaaaaaaaaaaaaaaaa", raw)               # base64 at the least, DPAPI on Windows

    # ---- reading --------------------------------------------------------------------------
    def test_today_lists_the_plan_by_time_of_day(self):
        self.connect()
        text, _ = self.acc._wellness("today", {}, self.yes)
        self.assertIn("Supplements: 0 of 4 taken.", text)
        self.assertIn("Morning: ✗ Vitamin D3 (1 cap); ✗ Omega 3 (2 caps)", text)
        self.assertIn("— before bed", text)
        self.assertTrue(text.startswith(C.DATA_NOTE))

    def test_each_person_sees_only_their_own(self):
        self.connect()
        self.acc._wellness("take", {"items": "all"}, self.yes)
        friend = accounts.Accounts(tempfile.mkdtemp())
        friend.connect_central(FRIEND, self.base)
        text, _ = friend._wellness("today", {}, self.yes)
        self.assertIn("nothing scheduled", text)                     # the built-in plan is Ahmed's alone
        self.assertEqual(MC.DOCS["friend"], {})                      # and nothing was written to the friend
        self.assertIn("vitasched_v1", MC.DOCS["ahmed"])

    def test_older_wellness_without_plan_view_says_so(self):
        MC.STATE["plan_view"] = False
        self.connect()
        text, _ = self.acc._wellness("today", {}, self.yes)
        self.assertIn("needs its latest update", text)

    # ---- changing -------------------------------------------------------------------------
    def test_take_morning_asks_then_ticks_only_those(self):
        self.connect()
        out, _ = self.acc._wellness("take", {"items": "my morning vitamins"}, self.ask)
        self.assertIn("Saved in Wellness", out)
        self.assertEqual(self.asked, ["Tick as taken on 2026-11-24: Vitamin D3, Omega 3"])
        vs = json.loads(MC.DOCS["ahmed"]["vitasched_v1"])
        self.assertEqual(vs["days"]["2026-11-24"]["checked"], {"vitd": True, "omega": True})
        again, _ = self.acc._wellness("take", {"items": "omega"}, self.ask)
        self.assertIn("Already ticked", again)                       # no second approval for nothing
        self.assertEqual(len(self.asked), 1)

    def test_take_by_names_and_declined(self):
        self.connect()
        out, _ = self.acc._wellness("take", {"items": "zinc and magnesium"}, lambda *a: False)
        self.assertEqual(out, "Not done: Ahmed declined.")
        self.assertNotIn("vitasched_v1", MC.DOCS["ahmed"])
        out, _ = self.acc._wellness("take", {"items": "zinc and magnesium"}, self.yes)
        vs = json.loads(MC.DOCS["ahmed"]["vitasched_v1"])
        self.assertEqual(set(vs["days"]["2026-11-24"]["checked"]), {"zinc", "mag"})

    def test_take_unknown_name_lists_today(self):
        self.connect()
        out, _ = self.acc.run("wellness", {"action": "take", "items": "iron"}, self.yes)
        self.assertIn("no supplement today matches", out)
        self.assertIn("Vitamin D3", out)

    def test_creatine_default_dose_then_guard_then_again(self):
        self.connect()
        self.acc._wellness("creatine", {}, self.ask)
        cs = json.loads(MC.DOCS["ahmed"]["creatine_v1"])
        dose = cs["days"]["2026-11-24"]["doses"][0]
        self.assertEqual((dose["g"], dose["note"]), (5.0, "via Jarvis"))
        out, _ = self.acc._wellness("creatine", {}, self.ask)
        self.assertIn("already logged", out)
        self.acc._wellness("creatine", {"grams": 3, "again": True}, self.ask)
        cs = json.loads(MC.DOCS["ahmed"]["creatine_v1"])
        self.assertEqual([d["g"] for d in cs["days"]["2026-11-24"]["doses"]], [5.0, 3.0])
        text, _ = self.acc._wellness("today", {}, self.yes)
        self.assertIn("Creatine (maintenance): 8 g of 5 g — done.", text)

    def test_water_adds_up(self):
        self.connect()
        self.acc._wellness("water", {"ml": 500}, self.yes)
        self.acc._wellness("water", {"ml": 250}, self.yes)
        ns = json.loads(MC.DOCS["ahmed"]["nutr_v1"])
        self.assertEqual(ns["days"]["2026-11-24"]["water"], 750)

    def test_habit_ticks_today_and_clears_last_weeks(self):
        MC.DOCS["ahmed"]["habitstack_v3"] = json.dumps({
            "days": [{"id": "tuesday", "tasks": [{"id": "t1", "title": "Gym", "done": True},
                                                 {"id": "t2", "title": "Read 20 pages", "done": False}]}],
            "dayStamp": {"tuesday": "2026-11-17"}, "streak": 3, "lastCompleted": "2026-11-17"})
        self.connect()
        self.acc._wellness("habit", {"items": "read"}, self.yes)
        hs = json.loads(MC.DOCS["ahmed"]["habitstack_v3"])
        tasks = {t["id"]: t["done"] for t in hs["days"][0]["tasks"]}
        self.assertEqual(tasks, {"t1": False, "t2": True})            # last Tuesday's Gym tick is gone
        self.assertEqual(hs["dayStamp"]["tuesday"], "2026-11-24")
        self.assertEqual(hs["streak"], 0)                             # the streak broke a week ago

    def test_habit_whole_day_starts_streak(self):
        MC.DOCS["ahmed"]["habitstack_v3"] = json.dumps({
            "days": [{"id": "tuesday", "tasks": [{"id": "t1", "title": "Gym", "done": False}]}],
            "dayStamp": {"tuesday": "2026-11-24"}, "streak": 2, "lastCompleted": "2026-11-23"})
        self.connect()
        self.acc._wellness("habit", {"items": "gym"}, self.yes)
        hs = json.loads(MC.DOCS["ahmed"]["habitstack_v3"])
        self.assertEqual((hs["streak"], hs["lastCompleted"], hs["hadPerfect"]), (3, "2026-11-24", True))

    # ---- safety and robustness ------------------------------------------------------------
    def test_a_write_from_the_phone_meanwhile_is_kept(self):
        self.connect()
        MC.STATE["conflict_once"] = True
        out, _ = self.acc._wellness("take", {"items": "zinc"}, self.yes)
        self.assertIn("Saved", out)
        vs = json.loads(MC.DOCS["ahmed"]["vitasched_v1"])
        self.assertEqual(vs["changed"], "elsewhere")                  # the other device's change survived
        self.assertTrue(vs["days"]["2026-11-24"]["checked"]["zinc"])

    def test_expired_session_signs_in_again(self):
        self.connect()
        self.acc._wellness("today", {}, self.yes)
        MC.STATE["expire_sessions"] = True
        text, _ = self.acc._wellness("today", {}, self.yes)
        self.assertIn("Supplements", text)
        self.assertEqual(sum(1 for c in MC.CALLS if c[1].startswith("/w/api/sso")), 2)

    def test_sign_in_link_for_another_address_is_not_followed(self):
        self.connect()
        MC.STATE["wrong_link"] = True
        out, _ = self.acc.run("wellness", {"action": "today"}, self.yes)
        self.assertIn("different address", out)

    def test_revoked_key_explains_what_to_do(self):
        self.connect()
        MC.KEYS.pop(KEY)
        try:
            out, _ = self.acc.run("wellness", {"action": "today"}, self.yes)
        finally:
            MC.KEYS[KEY] = "ahmed"
        self.assertIn("Connect Jarvis", out)

    def test_days_allowed(self):
        self.assertEqual(C.parse_day("yesterday"), TUE - dt.timedelta(days=1))
        self.assertEqual(C.parse_day(""), TUE)
        with self.assertRaises(C.CentralError):
            C.parse_day("2026-12-01")                                 # the future
        with self.assertRaises(C.CentralError):
            C.parse_day("2026-10-01")                                 # too long ago

    def test_matching(self):
        s = MC.PLAN["2"]
        self.assertEqual([x["id"] for x in C.match_supplements(s, "evening")], ["mag"])
        self.assertEqual([x["id"] for x in C.match_supplements(s, "vitamin d")], ["vitd"])
        self.assertEqual([x["id"] for x in C.match_supplements(s, "omega 3, zinc")], ["omega", "zinc"])
        self.assertEqual(len(C.match_supplements(s, "all")), 4)
        self.assertEqual(C.match_supplements(s, "iron"), [])

    def test_disconnect(self):
        self.connect()
        self.acc.disconnect("central")
        self.assertNotIn("wellness", self.acc.connected())
        self.assertFalse(os.path.exists(os.path.join(self.dir, "central.json")))


if __name__ == "__main__":
    unittest.main()
