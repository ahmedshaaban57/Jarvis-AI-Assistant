"""Jarvis asks Rya (Dir3) to scan downloads (Dec 13 2026).

When the Dir3 code is next to Jarvis (DIR3_SRC, default ../dir3) the scans run the real Dir3;
otherwise they use a recorded Dir3 answer. Either way: a flagged file needs Ahmed's yes before a
command runs it, and a file Rya couldn't scan is never called clean."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import agent, rya  # noqa: E402

DIR3 = os.environ.get("DIR3_SRC") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                   "..", "dir3")
DIR3_PY = os.environ.get("DIR3_PY", sys.executable)
EICAR = r"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


def real_dir3():
    if not os.path.isdir(os.path.join(DIR3, "dir3")):
        return None

    def runner(cmd, **kw):
        kw.pop("creationflags", None)
        kw.pop("cwd", None)
        env = dict(os.environ, DIR3_HOME=tempfile.mkdtemp())
        return subprocess.run([DIR3_PY, "-m", "dir3"] + cmd[1:], cwd=DIR3, env=env, **kw)
    probe = runner(["x", "scan", "--json", __file__], capture_output=True, text=True, timeout=120)
    return runner if probe.stdout.strip().startswith("[") else None


def recorded(cmd, **kw):
    path = cmd[-1]
    bad = os.path.isfile(path) and "EICAR" in open(path, encoding="latin-1").read()
    item = {"path": path, "score": 100 if bad else 0, "verdict": "malicious" if bad else "clean",
            "findings": ([{"source": "hash", "en": "Known malicious file: EICAR-Test-File (not a virus)"}]
                         if bad else []) + [{"source": "coverage", "en": "ClamAV is not running"}],
            "error": "", "coverage": {"hash": "full", "yara": "full", "clamav": "off - not running"},
            "complete": False}
    return subprocess.CompletedProcess(cmd, 2 if bad else 0, json.dumps([item]), "")


REAL_RUNNER = real_dir3()
RUNNER = REAL_RUNNER or recorded
# The recorded scanner only needs its marker. Keep the standard antivirus test
# file for a real scan, where Defender may intercept it before Rya reads it.
FLAGGED_FIXTURE = EICAR if REAL_RUNNER else "Recorded EICAR verdict fixture"


class ScanTest(unittest.TestCase):
    def setUp(self):
        rya.FLAGGED.clear()
        self.d = tempfile.mkdtemp()
        self.find = mock.patch.object(rya, "find", lambda folder="": (["dir3"], None))
        self.find.start()
        self.addCleanup(self.find.stop)

    def file(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="latin-1") as f:
            f.write(text)
        return p

    def test_malicious_file_is_flagged_and_remembered(self):
        p = self.file("eicar.com", FLAGGED_FIXTURE)
        res = rya.scan(p, runner=RUNNER)
        self.assertEqual(res["status"], "malicious")
        self.assertIn("MALICIOUS", res["note"])
        self.assertTrue(rya.flagged_in(f"Start-Process {p}"))
        self.assertTrue(rya.flagged_in(".\\eicar.com"))

    def test_clean_but_engine_off_is_not_called_safe(self):
        res = rya.scan(self.file("notes.txt", "hello"), runner=RUNNER)
        self.assertEqual(res["status"], "partial")
        self.assertIn("wasn't fully scanned", res["note"])
        self.assertIn("clamav", res["note"])

    def test_rya_missing_or_broken_is_said_plainly(self):
        self.find.stop()
        with mock.patch.object(rya, "find", lambda folder="": (None, None)):
            self.assertEqual(rya.scan(self.d)["status"], "not_scanned")
        self.find.start()
        boom = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "Traceback: oops", "")  # noqa: E731
        self.assertEqual(rya.scan(self.d, runner=boom)["status"], "not_scanned")

        def slow(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 1)
        self.assertIn("didn't finish", rya.scan(self.d, runner=slow)["note"])

    def test_find_uses_the_folder_he_set(self):
        self.find.stop()
        try:
            os.makedirs(os.path.join(self.d, "dir3"))
            open(os.path.join(self.d, "dir3.bat"), "w").close()
            cmd, cwd = rya.find(self.d)
            self.assertEqual(cmd, [os.path.join(self.d, "dir3.bat")])
            self.assertEqual(cwd, self.d)
        finally:
            self.find.start()


class Ctx:
    rya_scan, rya_folder = True, ""

    def __init__(self, cwd):
        self._cwd, self.cards, self.notices = cwd, [], []

    def cwd(self):
        return self._cwd

    def emit(self, ev):
        pass

    def notice(self, t):
        self.notices.append(t)

    def approve(self, card):
        self.cards.append(card)
        return False

    def scope_check(self, cmd):
        return {"outside": []}

    danger = agent.re.compile(r"$^")


class AgentTest(ScanTest):
    def test_download_is_scanned_and_running_it_needs_a_yes(self):
        p = self.file("setup.exe", FLAGGED_FIXTURE)
        ctx = Ctx(self.d)
        real_scan = rya.scan
        with mock.patch.object(rya, "scan", lambda path, folder="": real_scan(path, folder, runner=RUNNER)):
            note, short = agent.rya_check(ctx, p)
            self.assertEqual(short, "Rya: MALICIOUS")
            self.assertTrue(ctx.notices)
            res = agent._run_tool(ctx, "run_command", {"command": f"& '{p}' /S"}, "c1")
        card = ctx.cards[-1]
        self.assertEqual(card["need"], "yes")
        self.assertIn("Rya flagged setup.exe", card["warning"])
        self.assertTrue(res["text"].startswith("Not run"))

    def test_scan_language(self):
        p = self.file("lecture.txt", FLAGGED_FIXTURE)
        for status, phrase in (("clean", "Rya found no threats"), ("partial", "not fully scanned")):
            ctx = Ctx(self.d)
            with mock.patch.object(rya, "scan", return_value=dict(status=status, note="One file.")):
                note, preview = agent.rya_check(ctx, p)
                manual = agent.run_tool(ctx, "scan_with_rya", {"path": p}, "check")
                for text in (note, manual["text"]):
                    self.assertIn(phrase, text)
                    self.assertIn("Never describe the file as safe", text)
                self.assertIn(phrase, preview)

    def test_scan_tool(self):
        p = self.file("eicar.txt", FLAGGED_FIXTURE)
        real_scan = rya.scan
        with mock.patch.object(rya, "scan", lambda path, folder="": real_scan(path, folder, runner=RUNNER)):
            res = agent._run_tool(Ctx(self.d), "scan_with_rya", {"path": p}, "c2")
        self.assertEqual(res["preview"], "MALICIOUS")


if __name__ == "__main__":
    unittest.main()
