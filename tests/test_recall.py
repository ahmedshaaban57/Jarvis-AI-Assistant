"""Learning database.  python -m pytest tests/test_recall.py"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.recall import Recall, _words  # noqa: E402

SSH_Q = "how do I harden SSH on a Linux server"
SSH_A = "Disable password auth and root login, use key-based auth, run fail2ban, change the default port."


def fresh():
    return Recall(os.path.join(tempfile.mkdtemp(), "recall.db"), embed_model="")  # keyword mode (no Ollama)


class RememberRecallTest(unittest.TestCase):
    def test_recall_by_different_wording(self):
        r = fresh()
        r.remember(SSH_Q, SSH_A, ["https://x"], "general")
        hit = r.recall("how to harden SSH on linux")
        self.assertIsNotNone(hit)
        self.assertIn("fail2ban", hit["answer"])
        self.assertEqual(hit["by"], "keyword")

    def test_unrelated_question_misses(self):
        r = fresh()
        r.remember(SSH_Q, SSH_A, [], "general")
        self.assertIsNone(r.recall("what is the capital of France"))

    def test_thin_answers_are_not_stored(self):
        r = fresh()
        self.assertIsNone(r.remember("q?", "ok", [], "general"))     # answer too short
        self.assertEqual(r.count(), 0)

    def test_current_fact_expires(self):
        r = fresh()
        rid = r.remember("latest stable version of nmap", "The current stable version is nmap 7.99 now.",
                         ["https://nmap.org"], "current")
        with r._db() as db:
            db.execute("UPDATE notes SET created=? WHERE id=?", (time.time() - 10 * 86400, rid))
        self.assertIsNone(r.recall("newest nmap stable version"))   # older than the current-fact TTL

    def test_fresh_current_fact_recalled(self):
        r = fresh()
        r.remember("current stable python version", "The latest stable release is Python 3.13 now.",
                   ["https://python.org"], "current")
        self.assertIsNotNone(r.recall("what is the current stable python version"))

    def test_general_fact_does_not_expire(self):
        r = fresh()
        rid = r.remember(SSH_Q, SSH_A, [], "general")
        with r._db() as db:
            db.execute("UPDATE notes SET created=? WHERE id=?", (time.time() - 400 * 86400, rid))
        self.assertIsNotNone(r.recall("how to harden ssh on linux"))  # stable knowledge is kept

    def test_repeated_word_does_not_hijack_another_note(self):
        # codex #38: repeating one shared word used to push the score past 1.0, so an unrelated
        # question recalled (and then overwrote) a different saved answer.
        r = fresh()
        flask_q = "What is the latest Python version for this Flask project?"
        flask_id = r.remember(flask_q, "Use Python 3.12; Flask 3.x supports it and the project pins it.", [], "general")
        mig_q = ("Latest SQLite database migration instructions: "
                 "Python Python Python Python Python Python Python Python")
        self.assertIsNone(r.recall(mig_q))
        mig_id = r.remember(mig_q, "Back up the file, run the ALTER TABLE steps, then VACUUM.", [], "current")
        self.assertNotEqual(flask_id, mig_id)
        self.assertIn("3.12", r.recall(flask_q)["answer"])

    def test_reremember_updates_in_place(self):
        r = fresh()
        r.remember(SSH_Q, SSH_A, [], "general")
        before = r.count()
        r.remember(SSH_Q, "Updated: also disable X11 forwarding and set MaxAuthTries 3 for safety.", [], "general")
        self.assertEqual(r.count(), before)                         # deduped, not duplicated
        self.assertIn("X11", r.recall("harden ssh linux server")["answer"])

    def test_forget_and_recent_and_count(self):
        r = fresh()
        rid = r.remember(SSH_Q, SSH_A, [], "general")
        self.assertEqual(r.count(), 1)
        self.assertEqual(r.recent()[0]["question"], SSH_Q)
        r.forget(rid)
        self.assertEqual(r.count(), 0)

    def test_uses_counter_increments_on_recall(self):
        r = fresh()
        r.remember(SSH_Q, SSH_A, [], "general")
        r.recall("harden ssh on linux")
        self.assertEqual(r.recent()[0]["uses"], 1)

    def test_recent_carries_answer_and_sources_for_the_viewer(self):
        r = fresh()
        r.remember(SSH_Q, SSH_A, ["https://example.com/ssh"], "general")
        note = r.recent()[0]
        self.assertEqual(note["answer"], SSH_A)
        self.assertEqual(note["sources"], ["https://example.com/ssh"])   # parsed back to a list

    def test_clear_forgets_everything(self):
        r = fresh()
        r.remember(SSH_Q, SSH_A, [], "general")
        r.remember("what port does SSH use", "SSH uses TCP port 22 by default.", [], "general")
        self.assertEqual(r.clear(), 2)
        self.assertEqual(r.count(), 0)


class EmbeddingTest(unittest.TestCase):
    def test_cosine(self):
        self.assertAlmostEqual(Recall._cosine([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(Recall._cosine([1, 0], [0, 1]), 0.0)
        self.assertEqual(Recall._cosine([], [1]), 0.0)

    def test_embed_disabled_returns_none(self):
        r = fresh()
        self.assertIsNone(r._embed("anything"))                     # embed_model="" -> no embeddings

    def test_embed_request_keeps_model_resident(self):
        # the tiny embed model fits beside a big model, so its request asks Ollama to keep it loaded
        import io
        import json
        from unittest import mock
        r = Recall(os.path.join(tempfile.mkdtemp(), "r.db"), embed_model="nomic-embed-text")
        seen = {}

        def fake_urlopen(req, timeout=0):
            seen.update(json.loads(req.data.decode()))
            return io.BytesIO(json.dumps({"embedding": [0.1, 0.2, 0.3]}).encode())

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            vec = r._embed("ARP spoofing")
        from core.recall import EMBED_KEEP_ALIVE
        self.assertEqual(vec, [0.1, 0.2, 0.3])
        self.assertEqual(seen.get("keep_alive"), EMBED_KEEP_ALIVE)   # keep the tiny model resident
        # on the processor, so shosho keeps the whole 8 GB card (Ahmed approved 2026-12-08)
        self.assertEqual(seen.get("options"), {"num_gpu": 0})

    def test_knowledge_embed_runs_on_the_processor(self):
        import io
        import json
        from unittest import mock
        from core.knowledge import Knowledge
        seen = {}

        def fake_urlopen(req, timeout=0):
            seen.update(json.loads(req.data.decode()))
            return io.BytesIO(json.dumps({"embedding": [0.1, 0.2]}).encode())

        k = Knowledge.__new__(Knowledge)
        k.embed_model, k._embed_ok, k.ollama = "nomic-embed-text", None, "http://127.0.0.1:11434"
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            k._embed("subnetting notes")
        self.assertEqual(seen.get("options"), {"num_gpu": 0})

    def test_words_drops_stopwords(self):
        self.assertNotIn("the", _words("what is the latest version"))
        self.assertIn("version", _words("what is the latest version"))


if __name__ == "__main__":
    unittest.main()


class CurrentFactMatchTest(unittest.TestCase):
    """codex #69/#76/#78: time-sensitive answers are reused only for the same question, and Arabic words
    count when questions are compared (they used to be dropped, so different Arabic questions looked equal)."""
    WEATHER_A = "Cairo today: 19 C, clear skies, light north wind, no rain expected."

    def test_arabic_words_are_kept(self):
        self.assertIn("القاهرة", _words("طقس القاهرة النهارده"))
        self.assertNotEqual(set(_words("price الذهب اليوم")), set(_words("price الفضة اليوم")))

    def test_other_city_weather_is_not_reused(self):
        r = fresh()
        r.remember("what's the weather in Cairo today?", self.WEATHER_A, [], "current")
        self.assertIsNone(r.recall("what's the weather in Alexandria today?", current=True))

    def test_arabic_other_city_weather_is_not_reused(self):
        r = fresh()
        r.remember("طقس القاهرة النهارده", self.WEATHER_A, [], "current")
        self.assertIsNone(r.recall("طقس الإسكندرية النهارده", current=True))

    def test_reversed_currency_is_not_reused(self):
        r = fresh()
        r.remember("USD to EGP", "1 USD = 49.6 EGP at today's bank rate, give or take a few piasters.", [], "current")
        self.assertIsNone(r.recall("EGP to USD", current=True))

    def test_extra_place_word_is_not_reused_for_current(self):
        r = fresh()
        r.remember("weather in Cairo today", self.WEATHER_A, [], "current")
        self.assertIsNone(r.recall("weather in Cairo Illinois today", current=True))

    def test_same_current_question_still_hits(self):
        r = fresh()
        r.remember("What's the weather in Cairo today?", self.WEATHER_A, [], "current")
        hit = r.recall("what's the weather in cairo today", current=True)
        self.assertIsNotNone(hit)
        self.assertEqual(hit["score"], 1.0)

    def test_current_query_does_not_take_a_general_row(self):
        r = fresh()
        r.remember("weather in Cairo", "Cairo is hot and dry in summer and mild in winter, with little rain.", [], "general")
        self.assertIsNone(r.recall("weather in Cairo today", current=True))

    def test_saving_a_different_current_fact_never_overwrites(self):
        r = fresh()
        a = r.remember("what's the weather in Cairo today?", self.WEATHER_A, [], "current")
        b = r.remember("what's the weather in Alexandria today?",
                       "Alexandria today: 17 C, cloudy, sea breeze, chance of light rain.", [], "current")
        self.assertNotEqual(a, b)
        self.assertIn("Cairo", r.recall("what's the weather in Cairo today?", current=True)["answer"])

    def test_old_general_row_expires_for_a_current_question(self):
        # codex #91: before this fix Arabic weather was saved as "general", which never expired
        r = fresh()
        rid = r.remember("طقس القاهرة النهارده", self.WEATHER_A, [], "general")
        with r._db() as db:
            db.execute("UPDATE notes SET created=? WHERE id=?", (time.time() - 10 * 86400, rid))
        self.assertIsNone(r.recall("طقس القاهرة النهارده", current=True))

    def test_signs_and_symbols_count(self):
        # codex #89: "-5" and "5", "-2%" and "2%" are different questions
        from core.recall import same_question
        self.assertFalse(same_question("temperature above -5 today", "temperature above 5 today"))
        self.assertFalse(same_question("price of a -2% bond today", "price of a 2% bond today"))
        r = fresh()
        a = r.remember("temperature above -5 today", "Yes, it stays above -5 C all day in Cairo today.", [], "current")
        self.assertIsNone(r.recall("temperature above 5 today", current=True))
        self.assertNotEqual(a, r.remember("temperature above 5 today", "Yes, it stays above 5 C all day today.", [], "current"))

    def test_different_quantity_is_not_reused_or_overwritten(self):
        # codex #85: single-character numbers used to be dropped, so 2 and 9 tickets looked equal
        r = fresh()
        a = r.remember("price of 2 tickets today", "Two tickets cost 400 EGP in total at today's prices.", [], "current")
        self.assertIsNone(r.recall("price of 9 tickets today", current=True))
        b = r.remember("price of 9 tickets today", "Nine tickets cost 1800 EGP in total at today's prices.", [], "current")
        self.assertNotEqual(a, b)
        self.assertIn("400", r.recall("price of 2 tickets today", current=True)["answer"])

    def test_to_versus_in_is_not_reused(self):
        # codex #87: "to" and "in" change the question, so they must count
        r = fresh()
        r.remember("price of tickets to Paris today", "Flights Cairo to Paris start at 14,000 EGP today.", [], "current")
        self.assertIsNone(r.recall("price of tickets in Paris today", current=True))

    def test_leading_question_words_do_not_matter(self):
        from core.recall import same_question
        self.assertTrue(same_question("what's the weather in Cairo today?", "weather in Cairo today"))
        self.assertTrue(same_question("قولي سعر الدولار النهارده", "سعر الدولار النهارده؟"))

    def test_server_marks_arabic_and_currency_questions_current(self):
        import server as SV
        for q in ("طقس القاهرة النهارده", "سعر الذهب اليوم", "USD to EGP", "سعر الدولار دلوقتي",
                  "what's the weather in Cairo today?"):
            self.assertTrue(SV.is_current(q), q)
        self.assertFalse(SV.is_current("how do I harden SSH on a Linux server"))
