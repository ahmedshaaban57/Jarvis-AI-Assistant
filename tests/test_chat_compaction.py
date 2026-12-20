import unittest
from types import SimpleNamespace
from unittest import mock

import server
from core import agent, context


def history():
    return [
        {"role": "system", "content": "Answer the question."},
        {"role": "user", "content": "The old decision was to use SQLite.\n" + "details " * 400},
        {"role": "assistant", "content": "The pending item is a backup.\nDo not repeat the whole conversation."},
        {"role": "user", "content": "The backup finished this morning."},
        {"role": "assistant", "content": "Thanks, I have the backup date."},
        {"role": "system", "content": "Another system instruction."},
        {"role": "user", "content": "What remains?", "images": ["fixture"]},
    ]


class ChatCompactionTest(unittest.TestCase):
    def test_folds_whole_older_turn_and_preserves_recent_messages(self):
        messages = history()
        tail = messages[3:]
        system = messages[0]
        summarize = mock.Mock(return_value="SQLite chosen. The backup was still pending.")
        question_at = agent.fit(messages, 6, limit=1200, summarize=summarize)
        self.assertIs(messages[0], system)
        self.assertIs(messages[question_at], tail[-1])
        self.assertEqual(messages[2:], tail)
        self.assertEqual(messages[1], {"role": "assistant", "content": context.COMPACT_PREFIX
                                      + "SQLite chosen. The backup was still pending."})
        summarize.assert_called_once()
        prompt = summarize.call_args.args[0]
        self.assertIn("The pending item is a backup.", prompt)
        self.assertNotIn("The backup finished this morning.", prompt)
        self.assertNotIn("Another system instruction.", prompt)
        self.assertLessEqual(sum(len(m["content"]) for m in messages), 1200)

    def test_model_error_falls_back_to_first_lines(self):
        messages = history()
        agent.fit(messages, 6, limit=1200, summarize=mock.Mock(side_effect=RuntimeError("offline")))
        self.assertEqual(messages[1]["content"], context.COMPACT_PREFIX
                         + "user: The old decision was to use SQLite.\nassistant: The pending item is a backup.")

    def test_large_current_turn_is_bounded_and_does_not_summarize_the_question(self):
        messages = [
            {"role": "system", "content": "System"},
            {"role": "user", "content": "Question"},
            {"role": "assistant", "content": "long trace " * 120, "tool_calls": [{"function": {"name": "read_file"}}]},
            {"role": "tool", "content": "result " * 260},
        ]
        calls = messages[2]["tool_calls"]
        before = messages[1].copy()
        summarize = mock.Mock()
        self.assertEqual(agent.fit(messages, 1, limit=260, summarize=summarize), 1)
        self.assertEqual(messages[1], before)
        self.assertIs(messages[2]["tool_calls"], calls)
        self.assertLessEqual(sum(len(m["content"]) for m in messages), 260)
        summarize.assert_not_called()

    def test_oversized_protected_messages_are_rejected_intact(self):
        messages = [{"role": "system", "content": "System."}, {"role": "user", "content": "Long question."}]
        before = [m.copy() for m in messages]
        with self.assertRaisesRegex(RuntimeError, "Shorten the question"):
            agent.fit(messages, 1, limit=10)
        self.assertEqual(messages, before)

    def test_agent_summarizes_with_the_model_already_answering(self):
        # The summary uses the loaded model with the same context size, so the main model isn't pushed out
        # of the graphics card by another model (final test, 18 Dec: "Waking up shosho" on most questions).
        messages = history()
        messages[1]["content"] *= 20
        ctx = SimpleNamespace(base="http://127.0.0.1:11434", model="shosho", ctx_tokens=16384,
                              skills=mock.Mock(), emit=mock.Mock(), cancelled=lambda: False)

        def stream(base, model, sent, **kwargs):
            self.assertEqual(model, "shosho")
            if "use SQLite" in sent[-1]["content"]:
                self.assertEqual(kwargs["timeout"], 25)
                self.assertEqual(kwargs["ctx"], 16384)
                self.assertNotIn("keep_alive", kwargs)
                yield "text", "SQLite was chosen."
            else:
                self.assertEqual(model, "shosho")
                self.assertTrue(any(m["content"] == context.COMPACT_PREFIX + "SQLite was chosen." for m in sent))
                self.assertIn("What remains?", sent[-1]["content"])
                yield "text", "The backup was the last pending item."

        with mock.patch.object(agent, "schemas", return_value=[]), \
                mock.patch.object(agent, "sure_skills", return_value=[]), \
                mock.patch.object(agent, "pick_skill", return_value=None), \
                mock.patch.object(agent.llm, "chat_stream", side_effect=stream) as request:
            answer, _ = agent.run(ctx, messages)
        self.assertEqual(request.call_count, 2)
        self.assertIn("backup", answer)

    def test_agent_window_leaves_old_history_for_compaction(self):
        messages = history()[1:]
        state = {"_history": messages}
        with mock.patch.dict(server.S.__dict__, state), \
                mock.patch.object(server, "system_prompt", return_value="System"), \
                mock.patch.object(server.E, "PROMPT_BUDGET", 100):
            self.assertIs(server.window(tools=True, for_agent=True)[1], messages[0])
            self.assertNotIn(messages[0], server.window())

    def test_remote_model_base_does_not_receive_the_summary(self):
        with mock.patch.object(agent.llm, "chat_stream") as request:
            self.assertEqual(agent.summarize_old_chat("https://example.org", "old conversation"), "")
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
