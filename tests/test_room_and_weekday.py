"""Start-up room check on the graphics card (Ahmed's plan, 8 Dec), and weekday sums with "more days"."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import datecalc, gpucheck  # noqa: E402


class Response:
    def __init__(self, data):
        self.data = json.dumps(data).encode()

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ollama(tags, ps):
    def opener(url, timeout=5):
        return Response({"models": tags} if url.endswith("/api/tags") else {"models": ps})
    return opener


SHOSHO = [{"name": "shosho:latest", "size": 6247 * 1024 * 1024}]


def smi(total, used):
    return lambda args, timeout=10: f"{total}, {used}\n" if args[0] == "nvidia-smi" else ""


class RoomCheck(unittest.TestCase):
    def test_room_on_a_quiet_card(self):
        r = gpucheck.check("http://x", "shosho", opener=ollama(SHOSHO, []), run=smi(8151, 608), ram=3000)
        self.assertTrue(r["ok"])
        self.assertEqual(r["need_mb"], 6247)

    def test_full_card_lists_the_apps_and_closes_nothing(self):
        seen = []
        def apps(used, run):
            seen.append(used)
            return [("Brave browser", 1500)]
        r = gpucheck.check("http://x", "shosho", opener=ollama(SHOSHO, []), run=smi(8151, 2600), ram=3000,
                           list_apps=apps)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "card")
        self.assertEqual(r["apps"], [("Brave browser", 1500)])
        text = gpucheck.describe(r, "shosho")
        self.assertIn("Brave browser (1500 MB)", text)
        self.assertIn("Retry", text)
        self.assertIn("load it anyway", text)

    def test_memory_held_by_other_ollama_models_counts_as_free(self):
        held = [{"name": "qwen3.5:4b", "size_vram": 3000 * 1024 * 1024}]
        r = gpucheck.check("http://x", "shosho", opener=ollama(SHOSHO, held), run=smi(8151, 3600), ram=3000,
                           list_apps=lambda used, run: [])
        self.assertTrue(r["ok"])

    def test_model_already_loaded_passes(self):
        loaded = [{"name": "shosho:latest", "size_vram": 5500 * 1024 * 1024}]
        r = gpucheck.check("http://x", "shosho", opener=ollama(SHOSHO, loaded), run=smi(8151, 7900), ram=3000)
        self.assertTrue(r["ok"])

    def test_no_nvidia_card_never_blocks(self):
        r = gpucheck.check("http://x", "shosho", opener=ollama(SHOSHO, []), run=lambda a, timeout=10: "", ram=3000)
        self.assertTrue(r["ok"])

    def test_very_low_ram_warns(self):
        r = gpucheck.check("http://x", "shosho", opener=ollama(SHOSHO, []), run=smi(8151, 608), ram=300)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "ram")
        self.assertIn("RAM", gpucheck.describe(r, "shosho"))

    def test_apps_group_by_name_and_skip_ollama(self):
        out = json.dumps([{"name": "brave", "mb": 70}, {"name": "brave", "mb": 40}, {"name": "llama-server", "mb": 5000},
                          {"name": "dwm", "mb": 500}])
        got = gpucheck.apps(600, run=lambda a, timeout=20: out)
        self.assertEqual(got[0][1], 500)
        self.assertIn(("Brave browser", 110), got)
        self.assertFalse(any("llama" in n for n, _ in got))


class WeekdayMoreDays(unittest.TestCase):
    def test_then_more_days_adds_up(self):
        self.assertEqual(datecalc.solve("If today is Monday, what day is it in 2 days and then 3 more days?"),
                         ("Monday", 5, "Saturday"))
        self.assertEqual(datecalc.solve("لو النهارده الاتنين، بعد يومين وبعدين 3 أيام كمان يبقى ايه؟"),
                         ("Monday", 5, "Saturday"))
        self.assertEqual(datecalc.solve("لو النهارده الجمعة بعد يومين ويومين كمان يبقى ايه؟"), ("Friday", 4, "Tuesday"))

    def test_after_n_more_days_counts_once(self):
        self.assertEqual(datecalc.solve("لو النهارده الاتنين بعد 3 أيام كمان يبقى يوم ايه؟"), ("Monday", 3, "Thursday"))
        self.assertEqual(datecalc.solve("If today is Monday, what day is it in 10 days?"), ("Monday", 10, "Thursday"))


class WeekdayReachesTheReply(unittest.TestCase):
    """28 Dec: the calculator was right but never wired in, so the live model said Tuesday instead of Saturday."""

    def test_server_answers_weekday_sums_without_the_model(self):
        import server as SV
        got = SV.quick_answer("If today is Monday, what day is it in 2 days and then 3 more days?")
        self.assertIn("Saturday", got)
        self.assertIn("السبت", SV.quick_answer("لو النهارده الاتنين، بعد يومين وبعدين 3 أيام كمان يبقى ايه؟"))

    def test_other_questions_still_go_to_the_model(self):
        import server as SV
        self.assertIsNone(datecalc.answer("What is DNS?"))
        self.assertNotIn("Saturday", SV.quick_answer("If today is Monday, remind me to call mum.") or "")

if __name__ == "__main__":
    unittest.main()