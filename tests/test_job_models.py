"""Settings > Models per job: blank by default, only installed models, local window only."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402


class JobModelsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = os.path.join(self.tmp.name, "config.json")
        cfg = {key: value for key, value in server.S.cfg.items() if key not in server.JOB_MODELS.values()}
        cfg["vision_model"] = "qwen3.5:4b"
        patches = [mock.patch.object(server, "CONFIG_FILE", self.config),
                   mock.patch.object(server.S, "cfg", cfg),
                   mock.patch.object(server.S, "local_models", {"shosho:latest", "gemma4:e4b", "qwen3.5:4b"},
                                     create=True),
                   mock.patch.object(server.E, "MODEL", "shosho"),
                   mock.patch.object(server.E, "VISION_MODEL", "qwen3.5:4b")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.sent = []
        self.handler = SimpleNamespace(_is_local=lambda: True,
                                       _json=lambda data, code=200: self.sent.append((code, data)) or data)

    def call(self, body):
        server.Handler.api_job_models(self.handler, body)
        return self.sent[-1]

    def test_every_job_uses_the_main_model_by_default(self):
        for job in ("chat", "tools", "teacher", "languages"):
            self.assertEqual(server.job_model(job), "shosho")
        self.assertEqual(server.job_model("languages"), "shosho")
        code, state = self.call({})
        self.assertEqual(code, 200)
        self.assertEqual(state["jobs"]["chat"], "")
        self.assertEqual(state["jobs"]["vision"], "qwen3.5:4b")
        self.assertIn("gemma4:e4b", state["installed"])

    def test_picking_gemma_for_one_job_changes_only_that_job(self):
        code, state = self.call({"job": "languages", "model": "gemma4:e4b"})
        self.assertEqual(code, 200)
        self.assertEqual(server.job_model("languages"), "gemma4:e4b")
        self.assertEqual(server.job_model("teacher"), "shosho")
        self.assertEqual(server.job_model("chat"), "shosho")
        self.assertIn('"languages_model": "gemma4:e4b"', Path(self.config).read_text(encoding="utf-8"))
        self.call({"job": "languages", "model": ""})
        self.assertEqual(server.job_model("languages"), "shosho")

    def test_only_installed_models_and_real_jobs(self):
        code, state = self.call({"job": "chat", "model": "llama9:70b"})
        self.assertEqual(code, 400)
        self.assertIn("isn't installed", state["error"])
        self.assertEqual(self.call({"job": "everything", "model": "gemma4:e4b"})[0], 400)
        self.assertEqual(self.call({"job": "vision", "model": ""})[0], 400)
        self.assertFalse(os.path.exists(self.config))

    def test_a_removed_model_falls_back_to_the_main_one(self):
        server.S.cfg["chat_model"] = "gemma4:e4b"
        self.assertEqual(server.job_model("chat"), "gemma4:e4b")
        server.S.local_models = {"shosho:latest"}
        self.assertEqual(server.job_model("chat"), "shosho")

    def test_vision_pick_takes_effect_now(self):
        self.call({"job": "vision", "model": "gemma4:e4b"})
        self.assertEqual(server.E.VISION_MODEL, "gemma4:e4b")

    def test_phone_cannot_change_models(self):
        self.handler._is_local = lambda: False
        self.assertEqual(self.call({"job": "chat", "model": "gemma4:e4b"})[0], 403)
        self.assertFalse(os.path.exists(self.config))


if __name__ == "__main__":
    unittest.main()
