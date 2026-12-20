"""Arabic flashcards were all treated as duplicates of the first one (final review, 18 Dec 2026).

quiz._norm kept only a-z and 0-9, so every Arabic question had the same empty key."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.quiz import Quiz  # noqa: E402


class ArabicCardsTest(unittest.TestCase):
    def test_different_arabic_questions_are_both_saved(self):
        q = Quiz(os.path.join(tempfile.mkdtemp(), "quiz.db"))
        self.assertTrue(q.add("ما هو البروتوكول المستخدم في SSH؟", "TCP 22"))
        self.assertTrue(q.add("ما هي وظيفة جدار الحماية؟", "يمنع الاتصالات غير المسموحة"))
        self.assertTrue(q.add("Wie heißt der Bahnhof auf Deutsch?", "der Bahnhof"))
        self.assertEqual(q.stats()["total"] if "total" in q.stats() else len(q.due(limit=50)), 3)

    def test_same_arabic_question_is_still_a_duplicate(self):
        q = Quiz(os.path.join(tempfile.mkdtemp(), "quiz.db"))
        self.assertTrue(q.add("ما هي وظيفة جدار الحماية؟", "تمنع"))
        self.assertIsNone(q.add("ما هي وظيفة  جدار الحماية", "تمنع"))


if __name__ == "__main__":
    unittest.main()
