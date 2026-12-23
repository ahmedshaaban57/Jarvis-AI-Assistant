"""Ahmed's 22 Dec list (NEXT_STEPS_NOTES.md)."""
import unittest

from core import voice_in


class TalkGoodbye(unittest.TestCase):
    def test_egyptian_thats_it_ends_the_talk(self):
        for said in ("خلاص", "خلاص كده", "خلاص بس", "Okay bye.", "bye bye"):
            self.assertTrue(voice_in.ends_conversation(said), said)

    def test_requests_that_start_with_those_words_do_not(self):
        for said in ("خلاص شغل الموسيقى", "stop the server", "بس عايز اعرف الجو"):
            self.assertFalse(voice_in.ends_conversation(said), said)


if __name__ == "__main__":
    unittest.main()


class MakeRoom(unittest.TestCase):
    def _opener(self, loaded, calls):
        import io, json as _json

        def opener(req, timeout=0):
            url = req if isinstance(req, str) else req.full_url
            if url.endswith("/api/ps"):
                return io.BytesIO(_json.dumps({"models": [{"name": n} for n in loaded]}).encode())
            body = _json.loads(req.data)
            calls.append(body)
            loaded.remove(body["model"])
            return io.BytesIO(b"{}")
        return opener

    def test_unloads_the_other_model_and_waits(self):
        from core import llm
        loaded, calls = ["qwen3.5:4b", "shosho:latest"], []
        gone = llm.make_room("http://x", "shosho", opener=self._opener(loaded, calls), sleep=lambda s: None,
                               alive=lambda: False)
        self.assertEqual(gone, ["qwen3.5:4b"])
        self.assertEqual(calls, [{"model": "qwen3.5:4b", "keep_alive": 0}])
        self.assertEqual(loaded, ["shosho:latest"])

    def test_nothing_to_do_and_ollama_down_are_quiet(self):
        from core import llm
        self.assertEqual(llm.make_room("http://x", "shosho", opener=self._opener(["shosho:latest"], []),
                                       sleep=lambda s: None), [])

        def down(req, timeout=0):
            raise OSError("refused")
        self.assertEqual(llm.make_room("http://x", "shosho", opener=down, sleep=lambda s: None), [])

class AllOnGpu(unittest.TestCase):
    def test_chat_sends_num_gpu_only_when_set(self):
        from core import llm
        sent = []
        real = llm._open_chat
        def fake_open(base, payload, timeout):
            sent.append(payload)
            return None, "stopped in test"
        llm._open_chat = fake_open
        try:
            old = dict(llm.GPU_OPTIONS)
            llm.GPU_OPTIONS.clear()
            list(llm.chat_stream("http://x", "shosho", [{"role": "user", "content": "hi"}]))
            llm.GPU_OPTIONS["num_gpu"] = 99
            list(llm.chat_stream("http://x", "shosho", [{"role": "user", "content": "hi"}]))
        finally:
            llm._open_chat = real
            llm.GPU_OPTIONS.clear()
            llm.GPU_OPTIONS.update(old)
        self.assertNotIn("num_gpu", sent[0]["options"])
        self.assertEqual(sent[1]["options"]["num_gpu"], 99)


if __name__ == "__main__":
    unittest.main()
