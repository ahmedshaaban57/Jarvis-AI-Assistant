"""The online routing table: Auto levels, the plan for each picker choice, and the 8-second grace race."""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server as SV  # noqa: E402
from core import online  # noqa: E402

IDS = ["gemini", "groq", "openrouter", "nvidia", "mistral"]


class RouteLevelTest(unittest.TestCase):
    def test_quick_live_facts_are_trivial(self):
        for q in ["What is one euro worth in Egyptian pounds today?", "سعر جرام الذهب عيار ٢١ النهارده؟",
                  "1 USD yesawe kam EGP elnaharda?", "el gaw fi Giza bokra 3amel ezay?", "ya3ni eh cache?"]:
            self.assertEqual(SV.route_level(q), "trivial", q)

    def test_own_files_and_code_are_never_trivial(self):
        for q in ["صلّح تقريب سعر الصرف في الكود اللي عندي.", "Check the total in my saved gold-price spreadsheet.",
                  "warreeni el files elli fe folder el mashroo3", "What time is it on my laptop?"]:
            self.assertNotEqual(SV.route_level(q), "trivial", q)

    def test_reasoning_is_hard_and_two_cues_very_hard(self):
        self.assertEqual(SV.route_level("Online, compare two ways to invalidate cached weather forecasts."), "hard")
        self.assertEqual(SV.route_level("Compare public guidance for migrating a database. Explain the trade-offs."),
                         "very_hard")

    def test_long_or_explicit_is_very_hard(self):
        self.assertEqual(SV.route_level("x " * 700), "very_hard")
        self.assertEqual(SV.route_level("ask them all: what is a mutex?"), "very_hard")
        self.assertEqual(SV.route_level("اسألهم كلهم: يعني إيه mutex؟"), "very_hard")

    def test_reasons_and_safety_are_not_trivial(self):
        for q in ["Should a cache expire on access or in a background task?", "ليه حساب الضريبة بيطلع فرق قرش بعد التقريب؟",
                  "I smell gas indoors. What should I do?", "My child swallowed a button battery. What now?",
                  "leh el total byetghayar lama a3mel rounding?"]:
            self.assertEqual(SV.route_level(q), "hard", q)

    def test_asking_for_every_provider_is_very_hard(self):
        for q in ["Ask every available provider to assess this plan for migrating a live database.",
                  "اسأل كل النماذج عن تصميم نظام دفع يمنع الخصم المكرر عند انقطاع الشبكة."]:
            self.assertEqual(SV.route_level(q), "very_hard", q)

    def test_decision_is_fast(self):
        t = time.perf_counter()
        for _ in range(200):
            SV.route_level("Compare public guidance for migrating a large database while writes continue.")
        self.assertLess((time.perf_counter() - t) / 200, 0.01)


class SearchQueryTest(unittest.TestCase):
    def test_franco_becomes_english(self):
        self.assertEqual(SV.search_query("el gaw fi Giza bokra 3amel ezay?"), "weather in Giza tomorrow")

    def test_price_with_no_place_is_looked_up_for_egypt(self):
        self.assertTrue(SV.search_query("سعر جرام الذهب عيار ٢١ النهارده؟").endswith("مصر"))
        self.assertTrue(SV.search_query("How much is a gram of silver in the market today?").endswith("Egypt"))

    def test_a_named_place_is_kept(self):
        for q in ["gold price in Dubai today", "سعر الذهب في السعودية", "What is one euro worth in Egyptian pounds today?"]:
            self.assertEqual(SV.search_query(q), q)


class EmergencyNoticeTest(unittest.TestCase):
    def test_numbers_are_egypts(self):
        n = SV.emergency_notice("I smell gas indoors. What should I do?")
        for num in ("Ambulance 123", "Fire 180", "Police 122", "129"):
            self.assertIn(num, n)
        self.assertNotIn("Ambulance 122", n)

    def test_each_kind_gets_its_steps(self):
        self.assertIn("Don't make them vomit", SV.emergency_notice("My child swallowed a button battery. What now?"))
        co = SV.emergency_notice("My carbon monoxide alarm just went off.")
        self.assertIn("even if nobody feels ill", co)
        self.assertIn("fire service (180)", co)
        self.assertIn("(180)", SV.emergency_notice("the kitchen is on fire"))

    def test_arabic_message_gets_arabic_steps(self):
        n = SV.emergency_notice("في ريحة غاز في المطبخ")
        self.assertIn("اخرج من المكان فورًا", n)
        self.assertIn("الإسعاف 123", n)
        self.assertIn("طوارئ الغاز 129", n)

    def test_not_breathing_is_never_pushed_out(self):
        n = SV.emergency_notice("gas leak, fumes everywhere, someone is unconscious and not breathing")
        body = n.split("**", 2)[2].strip()
        self.assertTrue(body.startswith("Call emergency services from a safe place"))     # rescuer safety first
        self.assertLess(body.index("Leave the place now"), body.index("chest compressions"))
        self.assertIn("Call the ambulance (123) now", n)
        self.assertTrue(SV.emergency_notice("he is unconscious and not breathing").split("**", 2)[2].strip()
                        .startswith("Call the ambulance (123) now"))                    # safe scene: straight in

    def test_fire_and_fumes_do_not_give_opposite_door_advice(self):
        n = SV.emergency_notice("fire alarm going off and there are fumes")
        self.assertIn("close doors", n)
        self.assertNotIn("doors open", n)

    def test_coding_words_do_not_raise_an_alarm(self):
        for q in ["my code swallowed the exception", "explain DNS cache poisoning", "fire up the dev server",
                  "what is bleeding edge tech", "what is the gas price today"]:
            self.assertIsNone(SV.emergency_notice(q), q)


class OnlinePlanTest(unittest.TestCase):
    def test_trivial_goes_to_groq_first_openrouter_last(self):
        mode, prov, how = SV.online_plan("auto", "سعر الدولار النهارده؟", IDS)
        self.assertEqual((mode, how, prov[0], prov[-1]), ("trivial", "one", "groq", "openrouter"))

    def test_hard_races_the_three(self):
        mode, prov, how = SV.online_plan("auto", "Use public docs to explain why a SQLite transaction fails.", IDS)
        self.assertEqual((mode, how, prov), ("hard", "race", ["groq", "openrouter", "gemini"]))

    def test_hard_with_few_ready_still_asks_two(self):
        _, prov, _ = SV.online_plan("auto", "Use public docs to explain why a SQLite transaction fails.",
                                    ["groq", "nvidia"])
        self.assertEqual(prov, ["groq", "nvidia"])

    def test_very_hard_and_all_ask_everyone_with_judge(self):
        self.assertEqual(SV.online_plan("auto", "x " * 700, IDS), ("very_hard", IDS, "judge"))
        self.assertEqual(SV.online_plan("all", "hi", IDS), ("all", IDS, "judge"))

    def test_single_pick(self):
        self.assertEqual(SV.online_plan("nvidia", "hi", IDS), ("nvidia", ["nvidia"], "one"))


def _fake_cfg(ids):
    return {"providers": {p: {"key": "k"} for p in ids}}


class AskRaceTest(unittest.TestCase):
    def _run(self, delays, grace):
        def fake(pid, entry, msgs, timeout=90, **_):
            d = delays[pid]
            if d is None:
                raise online.ServiceError("boom")
            time.sleep(d)
            return {"id": pid, "name": pid, "model": "m", "answer": pid + " says"}
        with mock.patch.object(online, "ask_one", side_effect=fake):
            t = time.monotonic()
            got, bad = online.ask_race(_fake_cfg(delays), "q", list(delays), grace=grace, timeout=10)
            return got, bad, time.monotonic() - t

    def test_slow_one_is_dropped_after_grace(self):
        got, bad, secs = self._run({"groq": 0.05, "openrouter": 0.1, "gemini": 3.0}, grace=0.4)
        self.assertEqual(sorted(a["id"] for a in got), ["groq", "openrouter"])
        self.assertLess(secs, 1.5)
        self.assertEqual(bad, [])

    def test_waits_for_all_when_they_finish_inside_grace(self):
        got, _, secs = self._run({"groq": 0.05, "gemini": 0.2}, grace=2.0)
        self.assertEqual([a["id"] for a in got], ["gemini", "groq"])   # strongest first
        self.assertLess(secs, 1.0)

    def test_a_failure_does_not_start_the_grace(self):
        got, bad, _ = self._run({"groq": None, "gemini": 0.6}, grace=0.1)
        self.assertEqual([a["id"] for a in got], ["gemini"])
        self.assertEqual([f["id"] for f in bad], ["groq"])

    def test_deadline_caps_the_wait_without_grace(self):
        got, _, secs = self._run({"groq": 0.05, "gemini": 0.2, "openrouter": 3.0}, grace=None)
        self.assertEqual(sorted(a["id"] for a in got), ["gemini", "groq", "openrouter"])   # no grace: waits for all
        with mock.patch.object(online, "ask_one", side_effect=lambda pid, *a, **k: (time.sleep(
                {"groq": 0.05, "gemini": 3.0}[pid]), {"id": pid, "name": pid, "model": "m", "answer": "x"})[1]):
            t = time.monotonic()
            got, _ = online.ask_race(_fake_cfg(["groq", "gemini"]), "q", ["groq", "gemini"], grace=None,
                                     timeout=10, deadline=0.5)
            self.assertLess(time.monotonic() - t, 1.5)
        self.assertEqual([a["id"] for a in got], ["groq"])

    def test_all_fail(self):
        got, bad, _ = self._run({"groq": None, "gemini": None}, grace=0.1)
        self.assertEqual(got, [])
        self.assertEqual(len(bad), 2)


class RaceIsolationTest(unittest.TestCase):
    def test_a_straggler_cannot_change_config_after_return(self):
        cfg = _fake_cfg(["groq", "gemini"])

        def fake(pid, entry, msgs, timeout=90, **_):
            time.sleep(0.05 if pid == "groq" else 0.6)
            entry["lat"] = [1.0]
            return {"id": pid, "name": pid, "model": "m", "answer": "a"}
        with mock.patch.object(online, "ask_one", side_effect=fake):
            got, _ = online.ask_race(cfg, "q", ["groq", "gemini"], grace=0.1, timeout=5)
            time.sleep(0.8)                          # gemini finishes after the race returned
        self.assertEqual([a["id"] for a in got], ["groq"])
        self.assertEqual(cfg["providers"]["groq"].get("lat"), [1.0])     # in time: learned
        self.assertNotIn("lat", cfg["providers"]["gemini"])              # straggler: ignored


class CloudflareKeyTest(unittest.TestCase):
    ACCT = "0123456789abcdef0123456789abcdef"

    def test_key_needs_account_and_token(self):
        self.assertTrue(online.clean_key("cloudflare", "just-a-token-without-account-1234")[1])
        key, problem = online.clean_key("cloudflare", f"{self.ACCT}:tok_ABCDEFGHIJKLMNOPQRSTUV")
        self.assertEqual(problem, "")

    def test_address_has_the_account_and_only_the_token_is_sent(self):
        entry = {"key": f"{self.ACCT}:tok_ABCDEFGHIJKLMNOPQRSTUV"}
        self.assertEqual(online.info("cloudflare", entry)["base"],
                         f"https://api.cloudflare.com/client/v4/accounts/{self.ACCT}/ai/v1")
        self.assertEqual(online.token(entry), "tok_ABCDEFGHIJKLMNOPQRSTUV")
        self.assertEqual(online.token({"key": "gsk_plain"}), "gsk_plain")
        self.assertEqual(online.pick_model("cloudflare", entry), "@cf/meta/llama-3.3-70b-instruct-fp8-fast")


class OnlineRoutedTest(unittest.TestCase):
    def setUp(self):
        self.status = []
        self.h = mock.Mock()
        self.h._sse = lambda e: self.status.append(e.get("v"))
        self.h._ground_prompt = SV.Handler._ground_prompt
        self.h._judge_prompt = SV.Handler._judge_prompt
        self.h._wait_saying = lambda fn, who: SV.Handler._wait_saying(self.h, fn, who)
        self.cfg = _fake_cfg(["groq", "gemini", "openrouter"])
        self.asked = []

        def fake(pid, entry, msgs, timeout=90, **_):
            self.asked.append((pid, msgs[-1]["content"]))
            return {"id": pid, "name": pid.title(), "model": "m", "answer": pid + " answer"}
        self.patches = [mock.patch.object(online, "ask_one", side_effect=fake),
                        mock.patch.object(online, "save"),
                        mock.patch("core.web.research", return_value={"sources": [
                            {"title": "Rates", "url": "https://example.com/r", "text": "1 EUR = 55 EGP"}]})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def run_routed(self, q, choice):
        # lookup is his own typed question: only it decides whether (and what) to search the web for
        return SV.Handler._online_routed(self.h, self.cfg, ["groq", "gemini", "openrouter"], q, choice, lookup=q)

    def test_hand_pick_that_is_not_ready_sends_nothing(self):
        with self.assertRaises(RuntimeError) as ctx:
            self.run_routed("hi there", "nvidia")
        self.assertIn("nothing was sent", str(ctx.exception))
        self.assertEqual(self.asked, [])

    def test_live_fact_reads_web_pages_and_asks_groq_alone(self):
        text, read = self.run_routed("What is one euro worth in Egyptian pounds today?", "auto")
        self.assertEqual([p for p, _ in self.asked], ["groq"])
        self.assertIn("1 EUR = 55 EGP", self.asked[0][1])            # the page went into the question
        self.assertIn("https://example.com/r", text)
        self.assertIn("Auto, quick question", text)
        self.assertEqual(len(read), 1)

    def test_hand_pick_is_the_only_one_asked(self):
        self.run_routed("Use public docs to explain why a SQLite transaction fails.", "gemini")
        self.assertEqual([p for p, _ in self.asked], ["gemini"])


class ExplainCommandTest(unittest.TestCase):
    """The curated 'what does <command> do' one-liner fires only when the message is about the command,
    not when a question merely mentions one (it used to answer 'what port does SSH use' with the ssh blurb)."""

    def fires(self, q):
        h = mock.Mock()
        h._CMD_AMBIG, h._CMD_ABOUT = SV.Handler._CMD_AMBIG, SV.Handler._CMD_ABOUT
        ans = SV.Handler._explain_command(h, q)
        if ans is not None:
            name = ans.split("`")[1]
            self.assertIn(name, q.lower())
        return ans is not None

    def test_about_the_command(self):
        for q in ("what does ipconfig do", "what does ipconfig do?", "ipconfig", "ssh command?",
                  "what is the nmap command", "explain netstat", "يعني ايه ping", "ping يعني ايه",
                  "what's curl", "Jarvis, what does git do", "what is dir command", "type command", "dir",
                  "Can you explain ipconfig?", "what does ipconfig.exe do?", "What is the ipconfig command used for?",
                  "what does the command ipconfig do?", "اشرح أمر ipconfig", "الأمر ipconfig بيعمل إيه؟"):
            self.assertTrue(self.fires(q), q)

    def test_mentions_go_to_the_model(self):
        for q in ("In Python, what does print(len({1, 2, 2, 3})) print?", "What TCP port does SSH use by default?",
                  "what does git rebase do to my history if I already pushed", "how do I use python to read a csv",
                  "where is python installed", "what does type mean in typescript", "why is ping slow on my wifi",
                  "what is love", "what does ssh stand for", "explain type", "can you explain how git rebase works"):
            self.assertFalse(self.fires(q), q)


if __name__ == "__main__":
    unittest.main()
