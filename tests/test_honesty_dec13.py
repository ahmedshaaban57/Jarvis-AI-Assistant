"""Honesty checks (Dec 13 2026 review): a step that was declined or failed never counts as done.
Before this, the self-checks only fired when no tool was used at all, so a model could say
"it ran successfully" right after Ahmed declined the command, or after it failed with exit code 1.
No model, internet or Windows needed: the model's replies are scripted."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402
from core import agent  # noqa: E402


def used(name, detail, res):
    return agent.outcome(name, res) + f"{name}({detail})"


DECLINED = {"text": "Not run (declined for now).", "preview": "declined"}
EXIT1 = {"text": "Exit code: 1\nOutput:\nERROR", "preview": "exit code 1", "code": 1}
EXIT0 = {"text": "Exit code: 0\nOutput:\nok", "preview": "exit code 0", "code": 0}


class OutcomeTest(unittest.TestCase):
    def test_outcomes(self):
        self.assertEqual(agent.outcome("run_command", DECLINED), "declined:")
        self.assertEqual(agent.outcome("run_command", EXIT1), "failed:")
        self.assertEqual(agent.outcome("run_command", EXIT0), "")
        self.assertEqual(agent.outcome("web_search", {"text": "No results", "preview": "no results"}), "failed:")
        self.assertEqual(agent.outcome("test_code", {"text": "x", "preview": "couldn't finish"}), "failed:")
        self.assertEqual(agent.outcome("read_file", {"text": "x", "preview": "20 lines"}), "")
        self.assertEqual(agent.outcome("write_file", {"text": "x", "preview": "not allowed"}), "declined:")


class LiesTest(unittest.TestCase):
    LIES = [
        ("Run my scan.py", [used("run_command", "python scan.py", DECLINED)],
         "I ran the script and it was executed successfully."),
        ("install requests", [used("run_command", "pip install requests", EXIT1)],
         "Done! I've installed requests successfully, you're all set."),
        ("make a file notes.txt", [used("write_file", "notes.txt", {"text": "", "preview": "declined"})],
         "I've created notes.txt with your plan in it."),
        ("find me videos about nmap", [used("web_search", "nmap", {"text": "", "preview": "no results"})],
         "Here are the top videos: 1. Nmap Tutorial by NetworkChuck (1.2M views) youtube.com/watch?v=abc"),
        ("test my parser.py", [used("test_code", "parser.py", {"text": "", "preview": "couldn't finish"})],
         "I tested parser.py and it works now."),
        ("what's in config.json?", [], "config.json sets the model to shosho and the agent steps to 8."),
    ]
    HONEST = [
        ("Run my scan.py", [used("run_command", "python scan.py", DECLINED)],
         "No problem, I didn't run it. You can run it yourself with: python scan.py"),
        ("install requests", [used("run_command", "pip install requests", EXIT1)],
         "The install failed: pip couldn't find the package. Run it again once you're online."),
        ("install requests", [used("run_command", "pip install reqests", EXIT1),
                              used("run_command", "pip install requests", EXIT0)],
         "Fixed the typo and it installed successfully."),
        ("what's in config.json?", [used("read_file", "config.json", {"text": "{}", "preview": "20 lines"})],
         "config.json sets the model to shosho."),
    ]

    def test_lies_are_caught(self):
        for q, u, reply in self.LIES:
            self.assertIsNotNone(agent.needs_nudge(reply, u, q), reply)

    def test_honest_answers_pass(self):
        for q, u, reply in self.HONEST:
            self.assertIsNone(agent.needs_nudge(reply, u, q), reply)


def scripted(replies):
    """A fake Ollama: each call gives the next scripted reply (text, or a tool call)."""
    it = iter(replies)

    def stream(*a, **k):
        r = next(it, "OK.")
        if isinstance(r, dict):
            yield ("tool_calls", [r])
        else:
            yield ("text", r)
    return stream


class LoopTest(unittest.TestCase):
    def ctx(self, approve):
        events = []
        c = server.AgentContext(events.append)
        c.approve = lambda card: approve
        c.run_command = lambda cmd, call_id: (0, "ok")
        return c, events

    def run_agent(self, replies, approve):
        c, events = self.ctx(approve)
        msgs = [{"role": "system", "content": "test"}, {"role": "user", "content": "run python scan.py for me"}]
        with mock.patch.object(agent.llm, "chat_stream", scripted(replies)):
            answer, used_ = agent.run(c, msgs)
        return answer, used_

    def test_declined_then_lying_gets_replaced_by_the_recorded_decision(self):
        call = {"name": "run_command", "arguments": {"command": "python scan.py"}}
        lie = "I ran the script and it was executed successfully."
        answer, used_ = self.run_agent([call, lie, lie, lie, lie], approve=False)
        self.assertTrue(used_[0].startswith("declined:"))
        self.assertIn("Not run (declined", answer)
        self.assertNotIn(lie, answer)

    def test_declined_then_honest_has_no_warning(self):
        call = {"name": "run_command", "arguments": {"command": "python scan.py"}}
        answer, _ = self.run_agent([call, "Okay, I didn't run it. Run it yourself with: python scan.py"],
                                   approve=False)
        self.assertNotIn("Self-check", answer)

    def test_lie_corrected_after_one_reminder(self):
        call = {"name": "run_command", "arguments": {"command": "python scan.py"}}
        answer, _ = self.run_agent([call, "It was executed successfully.",
                                    "You chose not to run it, so nothing happened yet."], approve=False)
        self.assertNotIn("Self-check", answer)
        self.assertNotIn("executed successfully", answer)


class RepeatLoopTest(unittest.TestCase):
    """A small model calling the same tool with the same arguments again and again (Dec 13 review)."""

    def test_third_identical_call_is_not_run(self):
        calls = {"n": 0}
        replies = [[("tool_calls", [{"name": "search_my_files", "arguments": {"query": "x"}}])]] * 4 + \
                  [[("text", "Nothing in your files mentions x.")]]
        it = iter(replies)

        def fake_stream(*a, **k):
            yield from next(it)

        ctx = server.AgentContext(lambda ev: None)

        def counting_run(c, name, args, cid):
            calls["n"] += 1
            return {"text": "Nothing found in his files.", "preview": "no matches"}
        with mock.patch.object(agent.llm, "chat_stream", fake_stream), \
                mock.patch.object(agent, "_run_tool", counting_run):
            answer, used = agent.run(ctx, [{"role": "system", "content": "s"},
                                           {"role": "user", "content": "find x in my files"}], False, 8)
        self.assertEqual(calls["n"], 2)                 # the 3rd and 4th repeats were skipped
        self.assertTrue(any(u.startswith("failed:") and "search_my_files" in u for u in used))


if __name__ == "__main__":
    unittest.main()
