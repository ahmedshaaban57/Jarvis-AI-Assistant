from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, mock

from core import agent, arabic_skills, studio_options
from core.knowledge import Knowledge
import server


class StudioOptionsTest(TestCase):
    def test_optional_defaults_and_each_security_toggle(self):
        state = studio_options.snapshot({})
        self.assertTrue(all(state[k] is False for k in studio_options.FLAGS))
        self.assertEqual(state["wake_backend"], "openwakeword")
        self.assertEqual(state["speech_backend"], "faster-whisper")
        self.assertEqual(set(studio_options.SECURITY_FLAGS),
                         set(agent.SECURITY_TOOLS.values()) | set(agent.security_lookup.SOURCES))
        self.assertTrue(all(state["security_helpers"][k] is False for k in studio_options.SECURITY_FLAGS))
        cfg = {"security_helpers": {"otx": True}}
        merged = studio_options.changes({"security_helpers": {"virustotal": True}}, cfg)["security_helpers"]
        self.assertTrue(merged["otx"] and merged["virustotal"])

    def test_paths_and_unknown_fields_are_checked_before_save(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            stix = root / "enterprise.json"
            stix.write_text("{}", encoding="utf-8")
            got = studio_options.changes({"security_helpers": {"attack_stix": str(stix),
                                                               "rya_check_reports": str(root)}}, {})
            self.assertEqual(Path(got["security_helpers"]["attack_stix"]), stix)
            self.assertEqual(Path(got["security_helpers"]["rya_check_reports"]), root)
            for fields in ({"lecture_magika": 1}, {"wake_backend": "other"},
                           {"security_helpers": {"token": True}}, {"whisper_cpp_cli": str(stix)},
                           {"security_helpers": {"rya_check_reports": "relative-folder"}}):
                with self.subTest(fields=fields), self.assertRaises(ValueError):
                    studio_options.changes(fields, {})

    def test_local_api_applies_switches_and_reports_voice_restart(self):
        handler = SimpleNamespace(_is_local=lambda: True, _json=mock.Mock())
        cfg = {}
        knowledge = SimpleNamespace(lecture_magika=False, lecture_root="fixture", reindex=mock.Mock())
        with mock.patch.object(server.S, "cfg", cfg), mock.patch.object(server.S, "knowledge", knowledge), \
                mock.patch.object(server, "save_config", side_effect=lambda **updates: cfg.update(updates)), \
                mock.patch.object(arabic_skills, "configure_camel") as enable:
            server.Handler.api_optional_features(handler, {"speech_backend": "whisper.cpp", "zotero_search": True,
                                                            "lecture_magika": True, "camel_normalize": True})
        self.assertTrue(handler._json.call_args.args[0]["restart_voice"])
        self.assertTrue(handler._json.call_args.args[0]["settings"]["zotero_search"])
        knowledge.reindex.assert_called_once()
        enable.assert_called_once_with(True)
        handler._is_local = lambda: False
        server.Handler.api_optional_features(handler, {})
        self.assertEqual(handler._json.call_args.args[1], 403)

    def test_optional_arabic_normalization_reaches_skill_and_meaning_search(self):
        original = arabic_skills._CAMEL_ENABLED
        self.addCleanup(arabic_skills.configure_camel, original)
        with TemporaryDirectory() as folder, mock.patch.object(arabic_skills, "_camel") as tool, \
                mock.patch.object(arabic_skills, "_FAST", None), mock.patch.object(arabic_skills, "_FAST_CHECKED", True):
            tool.return_value = lambda text: "معايره"
            knowledge = Knowledge(str(Path(folder) / "index.db"), embed_model="")
            with mock.patch.object(knowledge, "_embed", return_value=[]) as embed:
                arabic_skills.configure_camel(False)
                knowledge.search("الـمُعايرة")
                embed.assert_called_with("الـمُعايرة")
                tool.assert_not_called()
                arabic_skills.configure_camel(True)
                self.assertEqual(arabic_skills.ar_hits("الـمُعايرة", ["معايره"]), (1, ["معايره"]))
                knowledge.search("الـمُعايرة")
                embed.assert_called_with("معايره")
                self.assertEqual(arabic_skills.normalize_query("English text"), "English text")
