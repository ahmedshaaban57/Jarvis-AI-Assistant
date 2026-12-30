import io
import json
import os
import tempfile
import unittest

from core import rya_check

STATUS = {"counts": {"ids": {"high": 2, "low": 5}, "guard": {"critical": 1}}, "quarantine": 3, "pending_apps": 1,
          "shields": {"antivirus": True, "firewall": True, "ids": False},
          "engines": {"clamav_running": False, "yaraforge": 1200, "suricata_rules": 40000}}


class FakeReply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class RyaStatusTest(unittest.TestCase):
    def home(self, url):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "dashboard_url.txt"), "w", encoding="utf-8") as f:
            f.write(url)
        return d

    def test_reads_status_with_the_token_header_only_from_localhost(self):
        seen = {}

        def opener(req, timeout):
            seen["url"], seen["token"], seen["method"] = req.full_url, req.get_header("X-dir3-token"), req.get_method()
            return FakeReply(json.dumps(STATUS).encode())

        got = rya_check.dashboard_status(self.home("http://127.0.0.1:8765/?t=abc123"), opener)
        self.assertEqual(got["quarantine"], 3)
        self.assertEqual(seen, {"url": "http://127.0.0.1:8765/api/status", "token": "abc123", "method": "GET"})
        self.assertIsNone(rya_check.dashboard_status(self.home("http://evil.example:8765/?t=abc"), opener))
        self.assertIsNone(rya_check.dashboard_status(tempfile.mkdtemp(), opener))

    def test_not_running_gives_none(self):
        def opener(req, timeout):
            raise OSError("refused")
        self.assertIsNone(rya_check.dashboard_status(self.home("http://127.0.0.1:8765/?t=x"), opener))

    def test_open_but_silent_dashboard_is_told_apart(self):
        import urllib.error

        def slow(req, timeout):
            raise TimeoutError("timed out")

        def slow_url(req, timeout):
            raise urllib.error.URLError(TimeoutError("timed out"))
        for opener in (slow, slow_url):
            self.assertEqual(rya_check.dashboard_status(self.home("http://127.0.0.1:8765/?t=x"), opener), "no reply")

    def test_plain_summary_never_calls_the_laptop_safe(self):
        text = rya_check.format_status(STATUS)
        self.assertIn("3 open important alerts", text)
        self.assertIn("Shields off: ids.", text)
        self.assertIn("Files in quarantine: 3", text)
        self.assertNotRegex(text, rya_check.BANNED)
        quiet = rya_check.format_status({"counts": {}, "shields": {"antivirus": True}})
        self.assertIn("no open critical or high alerts", quiet)
        self.assertNotRegex(quiet, rya_check.BANNED)
        self.assertIn("ريا شغالة", rya_check.format_status(STATUS, ar=True))

    def test_check_laptop_falls_back_to_status_then_to_the_old_message(self):
        class NoCheck:
            def __call__(self, cmd, **kw):
                class R:
                    returncode, stdout, stderr = 2, "", "invalid choice: 'check'"
                return R()
        folder = tempfile.mkdtemp()
        open(os.path.join(folder, "dir3.bat"), "w").close()
        orig = rya_check.rya.find
        rya_check.rya.find = lambda f: (["dir3.bat"], folder)
        try:
            got = rya_check.check_laptop("24h", folder, runner=NoCheck(), status=lambda: STATUS)
            self.assertEqual(got["preview"], "Rya status")
            got = rya_check.check_laptop("24h", folder, runner=NoCheck(), status=lambda: None)
            self.assertIn("isn't running", got["text"])
            got = rya_check.check_laptop("24h", folder, runner=NoCheck(), status=lambda: "no reply")
            self.assertIn("didn't answer within 5 seconds", got["text"])
            self.assertIn("مردتش", rya_check.check_laptop("24h", folder, runner=NoCheck(), ar=True,
                                                         status=lambda: "no reply")["text"])
        finally:
            rya_check.rya.find = orig


if __name__ == "__main__":
    unittest.main()
