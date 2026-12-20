"""Secrets must never reach an online AI or the memory files (Dec 13 2026 review).

Before this, online.screen("my password is Hunter2024!") sent "my password [removed] Hunter2024!":
the word "is" was removed and the password went out. Card numbers with spaces, Groq keys, Wi-Fi keys,
PINs, private key blocks and Egyptian national ID numbers weren't recognised at all."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import memory, online, secretscan  # noqa: E402

SECRETS = {
    "my password is Hunter2024!": "Hunter2024!",
    "كلمة السر بتاعتي 556677": "556677",
    "wifi key: Zx9!pQ77": "Zx9!pQ77",
    "card 4111 1111 1111 1111": "4111 1111 1111 1111",
    "card 5500-0000-0000-0004": "5500-0000-0000-0004",
    "groq gsk_abcdefghijABCDEFGHIJ1234567890abcd": "gsk_abcdefghij",
    "my id 29901011234567": "29901011234567",
    "hf_abcdefghijABCDEFGHIJ12345": "hf_abcdefghij",
    "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaA\n-----END OPENSSH PRIVATE KEY-----": "b3BlbnNzaA",
    "My PIN is 4471": "4471",
    "AKIAABCDEFGHIJKLMNOP": "AKIAABCDEFGHIJKLMNOP",  # gitleaks:allow (fake test value)
    "the api key for groq is xyz123secret": "xyz123secret",
    "sk-or-v1-" + "a" * 64: "a" * 30,
}
HARMLESS = ["call me at 01012345678", "the meeting is at 3pm on 2026-12-13", "I passed the exam",
            "order 12345", "Ahmed likes tea", "pin the window on top", "pin it to the taskbar",
            "I use a password manager", "the token limit is 4096"]


class ScreenTest(unittest.TestCase):
    def test_secret_value_is_removed(self):
        for text, value in SECRETS.items():
            clean, warnings = online.screen(text)
            self.assertNotIn(value, clean, text)
            self.assertTrue(any("removed" in w for w in warnings), text)

    def test_harmless_text_is_left_alone(self):
        for text in HARMLESS:
            self.assertEqual(online.screen(text)[0], text)

    def test_luhn_keeps_phone_numbers(self):
        self.assertEqual(secretscan.redact("ring 0100 123 4567 8")[1], 0)


class MemoryTest(unittest.TestCase):
    def test_memory_refuses_every_secret(self):
        for text in SECRETS:
            self.assertTrue(memory.Memory.check(text), text)
            self.assertTrue(memory.Memory.check(text, strict=False), text)

    def test_memory_keeps_facts(self):
        for text in ["Ahmed likes tea", "pin the window on top", "call me at 01012345678"]:
            self.assertIsNone(memory.Memory.check(text))

    def test_lessons_can_quote_errors(self):
        for text in ["The token '&&' is not a valid statement separator in this version.",
                     "git said fatal: bad object 3f2a9c0e1b2d3f4a5b6c7d8e9f0a1b2c3d4e5f60"]:
            self.assertIsNone(memory.Memory.check(text, strict=False), text)


if __name__ == "__main__":
    unittest.main()
