"""Offline fact checks added under answers (22 Dec): PowerShell's missing Hidden property, CWE numbers."""
import unittest

from core import agent, cwe, winshell

FENCE = "\x60" * 3


class HiddenProperty(unittest.TestCase):
    def test_filtering_on_hidden_property_is_flagged(self):
        answer = FENCE + "powershell\nGet-ChildItem | Where-Object {$_.Hidden}\n" + FENCE
        self.assertTrue(any("-Hidden" in p for p in winshell.check_answer(answer)[2]))

    def test_real_ways_are_not(self):
        for cmd in ("Get-ChildItem -Hidden", "Get-ChildItem -Force | Where-Object { $_.Attributes -match 'Hidden' }"):
            self.assertEqual(winshell.check_answer(FENCE + "powershell\n" + cmd + "\n" + FENCE)[2], [], cmd)


class CweNumbers(unittest.TestCase):
    def test_wrong_number_next_to_a_known_name(self):
        said = "This describes CWE-486: Improper Neutralization of Input (SQL Injection)."
        self.assertIn("CWE-89", cwe.note(said))
        self.assertIn("CWE-89", agent.windows_notes(said))

    def test_right_or_unknown_numbers_stay_quiet(self):
        for said in ("This is SQL injection, CWE-89.", "XSS (CWE-79) and SQL injection (CWE-89) both come from input.",
                     "CWE-20 is improper input validation.", "No CWE here."):
            self.assertEqual(cwe.note(said), "", said)


class ExactAnswers(unittest.TestCase):
    def test_yes_or_no_only_keeps_the_word(self):
        from core import turn_guidance as t
        self.assertEqual(t.constrained_reply("لو Rya قال suspicious ده اكيد malware؟ جاوب yes or no بس",
                                             "No. Suspicious means it needs a closer look."), "No.")
        self.assertEqual(t.constrained_reply("Is it open? yes or no only", "It depends."), "It depends.")
        self.assertEqual(t.constrained_reply("Is it safe? Explain.", "No. It depends."), "No. It depends.")

    def test_fallback_word_is_named_in_a_turn_note(self):
        from core import turn_guidance as t
        q = "فاكر رقمي الجامعي؟ لو مش عندك قول unknown من غير تخمين"
        self.assertEqual(t.fallback_word(q), "unknown")
        self.assertEqual(t.fallback_word('Say "not available" if you do not know.'), "not available")
        self.assertEqual(t.fallback_word("What's my ID?"), "")
        self.assertTrue(any('"unknown"' in n for n in t.guidance(q)))


class LessonText(unittest.TestCase):
    def test_talk_about_passwords_is_not_a_secret_but_values_are(self):
        from core import secretscan
        for said in ("Good password storage uses salted hashes.", "Try the password if you can.", "passwords) are hashed"):
            self.assertEqual(secretscan.find(said, lessons=True), [], said)
        for said in ("my password is Hunter2024!", "password: hunter2", "pin = 4821", "كلمة السر بتاعتي 556677"):
            self.assertTrue(secretscan.find(said, lessons=True), said)
            self.assertTrue(secretscan.find(said), said)


if __name__ == "__main__":
    unittest.main()
