"""Random and hostile input for the parts that read what Ahmed types, pastes or downloads (28 Dec).

Standard library only, with a fixed seed, so every run is the same and nothing extra needs installing.
Each function must return without crashing, give the right type back, and stay fast on huge input.
"""
import os
import random
import string
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import datecalc, guard, request_routing, secretscan, turn_guidance, winshell  # noqa: E402

SEED = 20261228
ROUNDS = 400

# Pieces that real messages are made of, so random mixes reach the interesting branches.
PIECES = ["if today is", "Monday", "Friday", "what day", "in", "days", "weeks", "3", "two", "ago", "more",
          "لو النهارده", "الاتنين", "بعد", "يومين", "أيام", "كمان", "يبقى ايه", "امبارح", "بكرة",
          "password", "is", "=", ":", "hunter2", "كلمة السر", "AKIA", "sk-", "ghp_",
          "Remove-Item", "-Recurse", "-Force", "C:\\Windows", "rm -rf /", "format c:", "del /s /q", "&&", "|", ";",
          "`", "$(", "'", '"', "\n", "\t", "\u202e", "\u200f", "\x00", "🙂", "%", "{", "}", "\\", "..", "/",
          "yes or no only", "say unknown if you don't know", "Get-ChildItem", "Hidden"]


def message(rng):
    parts = [rng.choice(PIECES) if rng.random() < 0.7 else
             "".join(rng.choice(string.printable) for _ in range(rng.randint(1, 12))) for _ in range(rng.randint(0, 25))]
    return " ".join(parts)


class FuzzTests(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(SEED)

    def each(self, fn, check):
        for _ in range(ROUNDS):
            text = message(self.rng)
            try:
                out = fn(text)
            except Exception as exc:  # noqa: BLE001 - the point is to catch any crash
                self.fail(f"{fn.__module__}.{fn.__name__} crashed on {text!r}: {exc!r}")
            check(text, out)

    def test_weekday_calculator(self):
        def check(text, out):
            if out is not None:
                start, off, end = out
                self.assertEqual(datecalc.DAYS[(datecalc.DAYS.index(start) + off) % 7], end)
        self.each(datecalc.solve, check)
        self.each(datecalc.answer, lambda t, o: self.assertTrue(o is None or isinstance(o, str)))

    def test_secret_scanner(self):
        self.each(secretscan.find, lambda t, o: self.assertIsInstance(o, list))
        self.each(lambda t: secretscan.find(t, lessons=True), lambda t, o: self.assertIsInstance(o, list))
        # When the scanner finds a secret, redacting must change the text and count what it removed.
        def redacted(t, o):
            found, (clean, n) = o
            self.assertIsInstance(clean, str)
            if found:
                self.assertTrue(n >= 1 and clean != t, t)
        self.each(lambda t: (secretscan.find(t), secretscan.redact(t)), redacted)

    def test_command_guard(self):
        self.each(guard.check, lambda t, o: None)
        self.each(guard.normalise, lambda t, o: self.assertIsInstance(o, str))

    def test_powershell_checks(self):
        self.each(winshell.problems, lambda t, o: self.assertIsInstance(o, (list, tuple)))
        self.each(winshell.fix_command, lambda t, o: self.assertTrue(isinstance(o[0], str) and isinstance(o[1], list)))

    def test_turn_guidance(self):
        self.each(turn_guidance.guidance, lambda t, o: self.assertIsInstance(o, list))
        self.each(lambda t: turn_guidance.constrained_reply(t, message(self.rng)),
                  lambda t, o: self.assertIsInstance(o, str))

    def test_routing(self):
        self.each(request_routing.classify_online, lambda t, o: None)
        self.each(request_routing.use_fast_model, lambda t, o: self.assertIsInstance(o, bool))


class HostileInput(unittest.TestCase):
    """Empty, huge and strange input: no crash, and no slow regular expressions (each call under 2 s)."""

    CASES = ["", " ", "\x00" * 50, "\u202e" * 1000, "a" * 200_000, "password " * 20_000, "لو " * 30_000,
             "(" * 50_000, "if today is Monday " * 5_000, "🙂" * 20_000, "-" * 100_000 + "x"]

    def test_no_crash_and_fast(self):
        for fn in (datecalc.answer, secretscan.find, secretscan.redact, guard.check, winshell.problems,
                   turn_guidance.guidance, request_routing.classify_online):
            for text in self.CASES:
                started = time.perf_counter()
                fn(text)
                took = time.perf_counter() - started
                self.assertLess(took, 2.0, f"{fn.__module__}.{fn.__name__} took {took:.1f} s on {text[:20]!r}...")

    def test_dangerous_commands_stay_blocked_when_disguised(self):
        # The same deletes with extra spaces, quotes or case changes must still need his "yes".
        for cmd in ["Remove-Item -Recurse -Force C:\\Windows", "remove-item  -recurse -force  'C:\\Windows'",
                    "REMOVE-ITEM -Force -Recurse \"C:\\Windows\\\""]:
            self.assertTrue(guard.check(cmd), cmd)


if __name__ == "__main__":
    unittest.main()
