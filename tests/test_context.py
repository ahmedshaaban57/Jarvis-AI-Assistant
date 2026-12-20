import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import context  # noqa: E402


def convo(n):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": f"msg {i}"} for i in range(n)]


class ContextLogicTest(unittest.TestCase):
    def test_older_messages_keeps_the_recent_tail(self):
        msgs = convo(20)
        old = context.older_messages(msgs, keep=8)
        self.assertEqual(len(old), 12)
        self.assertEqual(old[-1]["content"], "msg 11")          # last kept-out message

    def test_older_messages_empty_for_short_chats(self):
        self.assertEqual(context.older_messages(convo(5), keep=8), [])

    def test_due_only_once_long_enough(self):
        self.assertFalse(context.due_for_summary(10, 0))         # below THRESHOLD
        self.assertTrue(context.due_for_summary(14, 0))          # 14-8 = 6 older, >= STEP

    def test_due_waits_for_enough_new_material(self):
        # already summarized up to 6 older messages; now 16 total -> 8 older, only 2 new (< STEP)
        self.assertFalse(context.due_for_summary(16, 6))
        self.assertTrue(context.due_for_summary(20, 6))          # 12 older, 6 new -> due again

    def test_build_prompt_carries_prev_and_messages(self):
        p = context.build_prompt("earlier facts", convo(3))
        self.assertIn("earlier facts", p)
        self.assertIn("msg 0", p)
        self.assertIn("1600", p)                                 # the cap is passed into the instruction

    def test_summary_note_is_a_system_message(self):
        note = context.summary_note("Ahmed runs an 8 GB laptop.")
        self.assertEqual(note["role"], "system")
        self.assertIn("8 GB laptop", note["content"])


if __name__ == "__main__":
    unittest.main()


class SummaryRefreshTest(unittest.TestCase):
    """codex #63: a refresh folds in only the messages added since the last summary, so the prompt
    stays small and never asks Ollama for a bigger context (which reloads the model)."""

    def test_second_refresh_sends_only_new_messages(self):
        from unittest import mock
        import server as SV
        sent = []

        class Inline:
            def __init__(self, target, daemon=None):
                self.target = target

            def start(self):
                self.target()

        def fake_stream(messages, think, model=None):
            sent.append(messages[0]["content"])
            yield ("text", "summary v2")

        hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"msg-{i:03d}"} for i in range(74)]
        with mock.patch.dict(SV.S.__dict__, {"_session": "t1", "_history": hist}), \
                mock.patch.dict(SV.S.summaries, {"t1": "summary v1"}), mock.patch.dict(SV.S.sum_at, {"t1": 60}), \
                mock.patch.object(SV.threading, "Thread", Inline), mock.patch.object(SV.E, "ollama_stream", fake_stream):
            SV.summarize_in_background()
            covered = SV.S.sum_at["t1"]
        prompt = sent[0]
        self.assertIn("summary v1", prompt)
        for i in range(60, 66):
            self.assertIn(f"msg-{i:03d}", prompt)
        self.assertNotIn("msg-059", prompt)
        self.assertNotIn("msg-066", prompt)
        self.assertEqual(covered, 66)
