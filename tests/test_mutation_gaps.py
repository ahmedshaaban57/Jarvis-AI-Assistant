"""Tests added after the mutation check (28 Dec): each one catches a small bug the older tests let through."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import datecalc, gpucheck, guard, secretscan  # noqa: E402


class WeekdayWords(unittest.TestCase):
    def test_week_words_and_number_words(self):
        self.assertEqual(datecalc.solve("لو النهارده الاتنين بعد أسبوع يبقى يوم ايه؟"), ("Monday", 7, "Monday"))
        self.assertEqual(datecalc.solve("If today is Monday, what day is it in nine days?"), ("Monday", 9, "Wednesday"))
        self.assertEqual(datecalc.solve("If today is Monday, what day is it the day after tomorrow?"),
                         ("Monday", 2, "Wednesday"))

    def test_a_week_and_a_day_back_counts_both_backwards(self):
        self.assertEqual(datecalc.solve("لو النهارده الاتنين قبل أسبوع ويوم كان يوم ايه؟"), ("Monday", -8, "Sunday"))

    def test_singular_and_plural_wording(self):
        self.assertIn("1 day later", datecalc.answer("If today is Monday, what day is it tomorrow?"))
        self.assertIn("3 days later", datecalc.answer("If today is Monday, what day is it in 3 days?"))
        self.assertIn("بعد يوم ", datecalc.answer("لو النهارده الاتنين بكرة يبقى يوم ايه؟"))
        self.assertIn("بعد 10 أيام", datecalc.answer("لو النهارده الاتنين بعد 10 أيام يبقى يوم ايه؟"))
        self.assertIn("بعد 11 يوم", datecalc.answer("لو النهارده الاتنين بعد 11 يوم يبقى يوم ايه؟"))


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
    return lambda url, timeout=5: Response({"models": tags} if url.endswith("/api/tags") else {"models": ps})


class RoomCheckDetails(unittest.TestCase):
    SHOSHO = [{"name": "shosho:latest", "size": 6247 * 1024 * 1024}]

    def test_another_loaded_model_is_not_mistaken_for_ours(self):
        other = [{"name": "qwen3.5:4b", "size_vram": 3000 * 1024 * 1024}]
        size, held, loaded = gpucheck.ollama_state("http://x", "shosho", ollama(self.SHOSHO, other))
        self.assertEqual((size, held, loaded), (6247, 3000, False))

    def test_apps_are_measured_without_ollamas_own_memory(self):
        seen = []
        other = [{"name": "qwen3.5:4b", "size_vram": 1000 * 1024 * 1024}]
        smi = lambda args, timeout=10: "8151, 4000\n"  # noqa: E731
        gpucheck.check("http://x", "shosho", opener=ollama(self.SHOSHO, other), run=smi, ram=3000,
                       list_apps=lambda used, run: seen.append(used) or [])
        self.assertEqual(seen, [3000])     # 4000 used on the card, 1000 of it Ollama's

    def test_ram_limit_is_exact(self):
        smi = lambda args, timeout=10: "8151, 600\n"  # noqa: E731
        at = gpucheck.check("http://x", "shosho", opener=ollama(self.SHOSHO, []), run=smi, ram=gpucheck.MIN_RAM_MB)
        self.assertTrue(at["ok"])


class CardNumbers(unittest.TestCase):
    def test_thirteen_digit_card_number_is_caught(self):
        self.assertTrue(secretscan.find("my card 4222222222222 expires soon"))


class GuardPaths(unittest.TestCase):
    def test_environment_variable_paths_are_protected(self):
        self.assertTrue(guard.check("Remove-Item -Recurse -Force $env:windir"))
        self.assertTrue(guard.check("rd /s /q %SystemRoot%"))

    def test_plain_path_is_protected_even_if_rewriting_changes_it(self):
        self.assertTrue(guard.check("Remove-Item -Recurse -Force C:/Windows/System32"))


if __name__ == "__main__":
    unittest.main()
