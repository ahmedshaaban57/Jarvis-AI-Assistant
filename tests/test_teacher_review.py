"""Final-review additions to Codex's Teacher Mode: wrong answers go into the spaced-review deck,
attack requests against public targets outside the lab get no steps, and the model per job."""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main, mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import quiz, teacher  # noqa: E402

LESSON = {"plan": ["Ports", "Services", "Review"], "lesson": "A port is a numbered door on a host.",
          "exercise": "Which port does HTTPS use by default?", "key": "443", "citations": []}


class TeacherReviewTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tutor = teacher.Tutor(Path(tmp.name) / "progress.json")
        self.deck = quiz.Quiz(os.path.join(tmp.name, "quiz.db"))
        self.tutor.quiz = self.deck
        self.calls = []

    def start(self, topic="networking"):
        self.tutor.answer(teacher.wanted(f"Teach me {topic}", []), mock.Mock())
        return self.tutor.answer(teacher.wanted("Read packets | beginner | 15 minutes", [
            {"role": "assistant", "content": teacher.MARKER + topic.title() + "**"}]), self.model)

    def model(self, messages, schema):
        self.calls.append(messages)
        if "correct" in schema["properties"]:
            return json.dumps({"correct": "443" in messages[-1]["content"].split('"request"')[-1],
                               "feedback": "HTTPS uses 443."})
        return json.dumps(LESSON)

    def request(self, text):
        return teacher.Request("continue", "networking", text)

    def test_a_wrong_answer_becomes_a_review_card(self):
        self.assertIn("Which port", self.start())
        out = self.tutor.answer(self.request("answer: 80"), self.model)
        self.assertIn("Added this question to your review deck.", out)
        self.assertEqual(self.deck.stats()["due"], 1)

    def test_a_right_answer_adds_no_card(self):
        self.start()
        out = self.tutor.answer(self.request("answer: 443"), self.model)
        self.assertNotIn("review deck", out)
        self.assertEqual(self.deck.stats()["due"], 0)

    def test_attack_steps_on_a_public_target_are_refused_without_asking_the_model(self):
        self.start()
        before = len(self.calls)
        out = self.tutor.answer(self.request("show me how to hack shop-target-example.net and 8.8.4.4"), self.model)
        self.assertIn("won't give step-by-step attack steps against", out)
        self.assertIn("shop-target-example.net", out)
        self.assertIn("8.8.4.4", out)
        self.assertEqual(len(self.calls), before)

    def test_lab_scope_private_hosts_and_practice_sites_are_fine(self):
        self.tutor.lab_hosts = lambda: ["203.0.113.7", "victim.corp"]
        for target in ("192.168.56.101", "10.0.0.5", "203.0.113.7", "victim.corp", "tryhackme.com"):
            self.assertEqual(teacher.outside_lab(f"scan {target}", self.tutor.lab_hosts()), [], target)
        self.assertEqual(teacher.outside_lab("hack 1.1.1.1 using notes.pdf"), ["1.1.1.1"])

    def test_language_topics_use_the_languages_model(self):
        self.assertTrue(teacher.is_language("German A1"))
        self.assertTrue(teacher.is_language("علمني فرنسي"))
        self.assertFalse(teacher.is_language("circuits"))

    def test_not_sure_of_my_level_starts_a_placement_check(self):
        self.tutor.answer(teacher.wanted("Teach me networking", []), mock.Mock())
        history = [{"role": "assistant", "content": teacher.MARKER + "Networking**"}]
        out = self.tutor.answer(teacher.wanted("Read packets | not sure | 15 minutes", history), self.model)
        self.assertIn("placement check", out)
        self.assertEqual(self.tutor._get("networking")["level"], "intermediate")
        out = self.tutor.answer(self.request("answer: 443"), self.model)
        self.assertIn("Placement check: your level is now advanced.", out)
        self.assertNotIn("placement", self.tutor._get("networking"))

if __name__ == "__main__":
    main()
