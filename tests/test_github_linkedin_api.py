"""The GitHub and LinkedIn screens: off by default, local window only, approvals through the server.
A FAKE gh runner only: no test reaches GitHub or LinkedIn."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
from core import github_tools, studio_options  # noqa: E402


class Fake:
    def __init__(self):
        self.calls = []

    def __call__(self, args, cwd=None):
        github_tools.check(args)
        self.calls.append(list(args))
        if "ls-remote" in args:
            return 0, ""
        return 0, "ok"


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = {}
        self.fake = Fake()
        for patch in (mock.patch.object(server.S, "cfg", self.cfg),
                      mock.patch.object(server, "GITHUB", github_tools.GitHub(self.fake)),
                      mock.patch.object(server, "LINKEDIN_PROFILE", os.path.join(self.tmp.name, "li", "profile.txt"))):
            patch.start()
            self.addCleanup(patch.stop)
        self.sent = []
        self.local = True
        self.handler = SimpleNamespace(_is_local=lambda: self.local,
                                       _json=lambda data, code=200: self.sent.append((code, data)) or data)

    def gh(self, body):
        server.Handler.api_github(self.handler, body)
        return self.sent[-1]

    def li(self, body):
        server.Handler.api_linkedin(self.handler, body)
        return self.sent[-1]

    def test_off_by_default_and_local_only(self):
        state = studio_options.snapshot({})
        for key in ("github_tool", "linkedin_tool", "linkedin_posting"):
            self.assertIs(state[key], False)
        self.assertEqual(self.gh({"action": "status"})[0], 403)
        self.assertEqual(self.li({"action": "status"})[0], 403)
        self.cfg.update(github_tool=True, linkedin_tool=True)
        self.local = False
        self.assertEqual(self.gh({"action": "status"})[0], 403)
        self.assertEqual(self.li({"action": "status"})[0], 403)
        self.assertEqual(self.fake.calls, [])

    def test_issue_runs_only_after_approve(self):
        self.cfg["github_tool"] = True
        code, plan = self.gh({"action": "plan_issue", "repo": "Jarvis", "title": "Voice stops", "body": "After one reply."})
        self.assertEqual(code, 200)
        self.assertFalse(any("issue" in c for c in self.fake.calls))
        self.assertTrue(self.gh({"action": "approve", "approval": plan["approval"]})[1]["ok"])
        self.assertEqual(sum(c[:3] == ["gh", "issue", "create"] for c in self.fake.calls), 1)
        self.assertFalse(self.gh({"action": "approve", "approval": plan["approval"]})[1]["ok"])

    def test_blocked_steps_come_back_as_errors(self):
        self.cfg["github_tool"] = True
        code, out = self.gh({"action": "plan_repo", "name": "../x"})
        self.assertEqual(code, 400)
        with mock.patch.object(server, "_folder", lambda f: f), \
                mock.patch.object(server, "push_scan_files", lambda f: []), \
                mock.patch.object(server, "gitleaks_scan", lambda f: (lambda: [])):
            server.GITHUB.run = lambda args, cwd=None: (0, "main") if "view" in args else self.fake(args)
            code, out = self.gh({"action": "plan_push", "folder": "C:/w", "repo": "dir3", "branch": "cloud-dev"})
        self.assertEqual(code, 400)
        self.assertTrue(out["blocked"])
        self.assertFalse(any("push" in c for c in self.fake.calls))

    def test_linkedin_profile_and_posting_off(self):
        self.cfg["linkedin_tool"] = True
        self.assertEqual(self.li({"action": "save_profile", "profile": "Headline: Student"})[0], 200)
        self.assertEqual(self.li({"action": "status"})[1]["profile"], "Headline: Student")
        self.assertEqual(self.li({"action": "save_profile", "profile": "my password is hunter22x"})[0], 400)
        out = self.li({"action": "plan_post", "text": "Hello"})[1]
        self.assertNotIn("approval", out)
        self.assertIn("off", out["text"])


class PluginTest(unittest.TestCase):
    def setUp(self):
        for key in ("plugins", "plugin_errors"):
            p = mock.patch.object(server.S, key, {})
            p.start()
            self.addCleanup(p.stop)
        server.load_plugins()
        self.fake = Fake()
        self.ctx = SimpleNamespace(cfg={}, github=github_tools.GitHub(self.fake))

    def run_plugin(self, name, arg):
        return server.S.plugins[name]["mod"].run(arg, self.ctx)

    def test_github_command_is_off_then_read_only(self):
        self.assertIn("off", self.run_plugin("github", "repos"))
        self.ctx.cfg["github_tool"] = True
        self.assertEqual(self.run_plugin("github", "repos"), "ok")
        self.assertIn("Approve", self.run_plugin("github", "push Jarvis main"))
        self.assertFalse(any("push" in c or "create" in c for c in self.fake.calls))

    def test_linkedin_command_links_and_refuses_automation(self):
        self.assertIn("off", self.run_plugin("linkedin", "certificates"))
        self.ctx.cfg["linkedin_tool"] = True
        self.assertIn("section 8.2", self.run_plugin("linkedin", "auto-fill my profile"))
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "certificates.json"), "w", encoding="utf-8") as f:
                f.write('[{"name": "Network Security", "issuer": "ISC2", "kind": "course"},'
                        ' {"name": "Security+", "issuer": "CompTIA", "issued": "2026-05"}]')
            self.ctx.cfg["linkedin_certificates"] = tmp
            out = self.run_plugin("linkedin", "certificates")
        self.assertIn("Network Security (ISC2) (course", out)
        self.assertIn("https://www.linkedin.com/profile/add?startTask=CERTIFICATION_NAME&name=Security%2B", out)


if __name__ == "__main__":
    unittest.main()
