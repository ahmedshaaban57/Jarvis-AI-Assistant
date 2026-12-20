import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.quiz import Quiz, parse_cards, INTERVALS, DAY  # noqa: E402

Q = "What port does SSH use by default?"
A = "TCP port 22."


def fresh():
    return Quiz(os.path.join(tempfile.mkdtemp(), "quiz.db"))


class SchedulingTest(unittest.TestCase):
    def test_new_card_is_due_now(self):
        q = fresh()
        cid = q.add(Q, A, "ssh.pdf", "ssh", now=1000)
        self.assertTrue(cid)
        due = q.due(now=1000)
        self.assertEqual([c["id"] for c in due], [cid])
        self.assertEqual(due[0]["box"], 0)

    def test_correct_moves_up_and_pushes_due_out(self):
        q = fresh()
        cid = q.add(Q, A)
        card = q.grade(cid, True, now=1000)
        self.assertEqual(card["box"], 1)
        self.assertEqual(card["due"], 1000 + INTERVALS[1] * DAY)
        self.assertEqual(q.due(now=1000), [])                       # not due anymore
        self.assertEqual([c["id"] for c in q.due(now=1000 + INTERVALS[1] * DAY)], [cid])  # due later

    def test_wrong_moves_down_and_counts_a_lapse(self):
        q = fresh()
        cid = q.add(Q, A)
        q.grade(cid, True, now=1000)                                # box 1
        card = q.grade(cid, False, now=2000)                        # wrong -> back to box 0
        self.assertEqual(card["box"], 0)
        self.assertEqual(card["due"], 2000 + INTERVALS[0] * DAY)
        self.assertEqual(card["lapses"], 1)
        self.assertEqual(card["reviews"], 2)

    def test_climbs_to_learned_and_caps(self):
        q = fresh()
        cid = q.add(Q, A)
        t = 1000
        for _ in range(10):                                        # many correct in a row
            card = q.grade(cid, True, now=t)
            t = card["due"]
        self.assertEqual(card["box"], len(INTERVALS) - 1)          # capped at the top box
        self.assertEqual(q.stats()["learned"], 1)

    def test_duplicate_questions_are_skipped(self):
        q = fresh()
        self.assertTrue(q.add(Q, A))
        self.assertIsNone(q.add("  what PORT does ssh USE by default??? ", "22"))  # same, normalized
        self.assertEqual(q.stats()["total"], 1)

    def test_thin_cards_rejected(self):
        q = fresh()
        self.assertIsNone(q.add("short", A))                       # question too short
        self.assertIsNone(q.add(Q, ""))                            # no answer

    def test_topic_filter_and_clear(self):
        q = fresh()
        q.add(Q, A, "", "ssh", now=1000)
        q.add("What is ARP used for?", "Mapping IP to MAC addresses.", "", "arp", now=1000)
        self.assertEqual(len(q.due(topic="ssh", now=1000)), 1)
        self.assertEqual(q.clear(topic="ssh"), 1)
        self.assertEqual(q.stats()["total"], 1)                    # arp card remains


class ParseTest(unittest.TestCase):
    def test_parses_q_a_pairs(self):
        text = "Here you go:\n\nQ: What port does SSH use?\nA: TCP 22.\n\nQ: What bans brute force?\nA: fail2ban.\n"
        self.assertEqual(parse_cards(text),
                         [("What port does SSH use?", "TCP 22."), ("What bans brute force?", "fail2ban.")])

    def test_ignores_junk_and_thin(self):
        self.assertEqual(parse_cards("no cards here"), [])
        self.assertEqual(parse_cards("Q: hi\nA: x"), [])           # too short to keep


if __name__ == "__main__":
    unittest.main()
