import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core import agent
from core.skills import Skills


class ChatSkillRoutingTest(unittest.TestCase):
    def test_routes_keyboard_layout_before_language_note(self):
        skills = Skills(str(Path(__file__).resolve().parents[1] / "skills"))
        cases = [
            ("قثرهثص حغفاخى ؤخيث", ["Using skill: code-review"]),
            ("لهف ؤخةةهف ؤاشىلثس", ["Using skill: github-repo-work"]),
            ("راجعلي الأخطاء في الفاتورة", []),
        ]
        for request, expected in cases:
            with self.subTest(request=request):
                events, seen = [], []
                ctx = SimpleNamespace(
                    base="", model="stub", ctx_tokens=16384, skills=skills,
                    lab=None, mcp=None, emit=events.append,
                    cancelled=lambda: False, cwd=lambda: ".",
                )

                def fake_stream(base, model, messages, **kwargs):
                    seen.append([dict(message) for message in messages])
                    yield "text", "Here is the explanation."

                messages = [
                    {"role": "system", "content": "System prompt."},
                    {"role": "user", "content": request},
                ]
                with patch.object(skills, "library_count", return_value=0), \
                        patch.object(agent.llm, "chat_stream", side_effect=fake_stream):
                    result, tools_used = agent.run(ctx, messages)
                self.assertEqual(result, "Here is the explanation.")
                self.assertEqual(tools_used, [])
                statuses = [e["v"] for e in events if e["t"] == "status" and e["v"].startswith("Using skill:")]
                self.assertEqual(statuses, expected)
                prompt = seen[0]
                self.assertTrue(prompt[-1]["content"].startswith(request))
                self.assertIn("(Reply in English.)", prompt[-1]["content"])
                injected = [m["content"] for m in prompt
                            if m["role"] == "system" and m["content"].startswith("A skill matches this request.")]
                self.assertEqual(len(injected), len(expected))
                if expected:
                    self.assertIn("name: " + expected[0].removeprefix("Using skill: "), injected[0])
