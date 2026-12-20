from unittest import TestCase, mock

import server
from core import agent, answercheck


class DeniedExecutionTests(TestCase):
    def test_declined_script_never_returns_model_output(self):
        events = []
        ctx = server.AgentContext(events.append)
        ctx.approve = mock.Mock(return_value=False)
        ctx.run_command = mock.Mock()

        def script(base, model, messages, **kwargs):
            if not any(m["role"] == "tool" for m in messages):
                yield ("tool_calls", [{"name": "run_command", "arguments": {"command": "python example.py"}}])
                return
            if sum(m["role"] == "tool" for m in messages) == 1:
                yield ("tool_calls", [{"name": "run_command", "arguments": {"command": "python alternative.py"}}])
                return
            yield ("text", "The script ran. Output 721.")

        with mock.patch.object(agent.llm, "chat_stream", side_effect=script):
            final, used = agent.run(ctx, [{"role": "user", "content": "Run example.py"}])
        self.assertIn("Not run", final)
        self.assertIn("python example.py", final)
        self.assertNotIn("721", final)
        self.assertFalse(any("721" in str(e["v"]) for e in events if e["t"] == "text"))
        ctx.run_command.assert_not_called()
        self.assertEqual(ctx.approve.call_count, 1)
        self.assertTrue(used[0].startswith("declined:"))

    def test_actual_prior_results_remain_distinct(self):
        done = answercheck.ToolUse("run_command", "check", {},
                                   {"code": 1, "text": "Exit code 1. Failed to parse."})
        guessed = answercheck.ToolUse("read_file", "test.py", {},
                                      {"text": "print(842)"})
        text = answercheck.execution_reply(("test_code", ""), [done, guessed])
        self.assertIn("declined", text)
        self.assertIn("Failed to parse", text)
        self.assertNotIn("842", text)
