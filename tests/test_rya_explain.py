from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock
import subprocess
import tempfile

from core import agent, rya
import server

HELP = "usage: dir3 analyze [-h] [--rea] [--agent {claude,codex,gemini}] [--learn] [--ghidra] [--no-rea]"
REPORT = "تقرير الملف التجريبي"


class RyaExplanation(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample file.txt"
        self.path.write_text("demo")

    def exercise(self, help_text, flags, code=0):
        calls = []

        def recorded(argv, **opts):
            calls.append(argv)
            self.assertFalse({"claude", "gemini", "codex", "--ghidra"}.intersection(argv))
            if len(calls) == 1:
                self.assertEqual(argv, ["dir3", "analyze", "--help"])
                return subprocess.CompletedProcess(argv, code, help_text)
            self.assertEqual(opts["timeout"], 300)
            self.assertEqual(argv, ["dir3", "analyze", str(self.path)] + flags)
            return subprocess.CompletedProcess(argv, 0, REPORT)

        with mock.patch.object(rya, "find", return_value=(["dir3"], None)):
            result = rya.explain_with_rya(self.path, runner=recorded)
        self.assertEqual(len(calls), 2)
        self.assertIn(REPORT, result["text"])
        self.assertEqual("newer Rya" in result["text"], flags == ["--no-rea"])

    def test_discover_nested_desktop_installation(self):
        home = self.path.parent
        install = home / "Desktop" / "Dir3 Antivirus-Firewall" / "Dir3"
        (install / "dir3").mkdir(parents=True)
        launcher = install / "dir3.bat"
        launcher.touch()
        candidates = rya.candidates(home)
        with mock.patch.object(rya, "candidates", return_value=candidates), mock.patch.object(rya.shutil, "which", return_value=None):
            self.assertEqual(rya.find(), ([str(launcher)], str(install)))
            launcher.unlink()
            self.assertEqual(rya.find(), (None, None))

    def test_deployed_help(self):
        self.exercise(HELP, ["--no-rea"])
        self.exercise("local report --agent {locality,claude}", ["--no-rea"])
        self.exercise("--agent {local}", ["--no-rea"], 1)

    def test_explicit_local_choice(self):
        self.exercise(HELP.replace("{claude", "{local,claude"), ["--rea", "--agent", "local"])

    def test_failure_stops(self):
        runner = mock.Mock(side_effect=subprocess.TimeoutExpired("dir3", 15))
        with mock.patch.object(rya, "find", return_value=(["dir3"], None)):
            self.assertEqual(rya.explain_with_rya(self.path, runner=runner)["preview"], "failed")
            self.assertEqual(runner.call_count, 1)

    def test_warning_and_button_scope(self):
        ctx = SimpleNamespace(emit=mock.Mock(), notice=mock.Mock(), rya_scan=True)
        item = {"path": str(self.path), "verdict": "suspicious"}
        with mock.patch.object(rya, "scan", return_value={"status": "suspicious", "flagged": [item], "note": "Demo"}):
            agent.rya_check(ctx, str(self.path))
        ctx.emit.assert_any_call({"t": "rya_warning", "v": item})
        handler = SimpleNamespace(_json=mock.Mock())
        with mock.patch.object(rya, "explain_with_rya") as explain, mock.patch.dict(rya.FLAGGED, {}, clear=True):
            server.Handler.api_rya_explain(handler, item)
            explain.assert_not_called()
            rya.FLAGGED[rya._norm(str(self.path))] = item
            server.Handler.api_rya_explain(handler, item)
            explain.assert_called_once()

    def test_chat_and_explain_share_remote_post_checks(self):
        for path, endpoint in (("/api/chat", "api_chat"), ("/api/rya/explain", "api_rya_explain")):
            for failed_check in ("_peer_ok", "_host_ok", "_origin_ok", "_token_ok", None):
                with self.subTest(path=path, failed_check=failed_check):
                    handler = mock.Mock()
                    handler.path = path
                    handler._body.return_value = {}
                    for check in ("_peer_ok", "_host_ok", "_origin_ok", "_token_ok"):
                        getattr(handler, check).return_value = check != failed_check
                    server.Handler.do_POST(handler)
                    if failed_check:
                        handler._deny.assert_called_once()
                        getattr(handler, endpoint).assert_not_called()
                    else:
                        getattr(handler, endpoint).assert_called_once_with({})
