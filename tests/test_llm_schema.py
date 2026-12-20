import json
from unittest import TestCase

import mock_ollama
from core import llm, overnight_run


SCHEMA = {
    "type": "object",
    "required": ["summary", "count"],
    "properties": {"summary": {"type": "string"}, "count": {"type": "integer"}},
    "additionalProperties": False,
}


class StructuredReplyTests(TestCase):
    def setUp(self):
        server = mock_ollama.start(0)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"

    def test_ask_sends_the_schema_and_disables_thinking(self):
        answer = llm.ask(self.base, "mock", "Structured reply fixture", think=True, schema=SCHEMA)
        self.assertEqual(json.loads(answer), {"summary": "Ready", "count": 2})
        self.assertEqual(mock_ollama.CALLS[-1]["format"], SCHEMA)
        self.assertIs(mock_ollama.CALLS[-1]["think"], False)

    def test_streamed_broken_reply_can_still_be_recovered(self):
        messages = [{"role": "user", "content": "Broken structured reply fixture"}]
        chunks = list(llm.chat_stream(self.base, "mock", messages, schema=SCHEMA))
        self.assertTrue(all(kind == "text" for kind, _ in chunks))
        self.assertEqual(llm.rescue_json("".join(value for _, value in chunks)), {"summary": "Ready", "count": 2})
        self.assertEqual(mock_ollama.CALLS[-1]["format"], SCHEMA)
        self.assertEqual(llm.rescue_json("unstructured reply"), {"input": "unstructured reply"})

    def test_legacy_server_retries_once_with_plain_text(self):
        start = len(mock_ollama.CALLS)
        answer = overnight_run.ollama_json(self.base, "mock", "Legacy structured reply fixture", SCHEMA)
        self.assertEqual(answer, {"summary": "Ready", "count": 2})
        calls = mock_ollama.CALLS[start:]
        self.assertEqual([c["format"] for c in calls], [SCHEMA, None])
        self.assertTrue(all(c["think"] is False for c in calls))

    def test_unstructured_request_keeps_its_thinking_setting(self):
        llm.ask(self.base, "mock", "Regular answer", think=True)
        self.assertIsNone(mock_ollama.CALLS[-1]["format"])
        self.assertIs(mock_ollama.CALLS[-1]["think"], True)
