import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import diagnose  # noqa: E402

GIT_ERR = ("git : The term 'git' is not recognized as the name of a cmdlet, function, script file, or "
           "operable program.\n+ git pull\n+ FullyQualifiedErrorId : CommandNotFoundException")


class WhenToDiagnoseTest(unittest.TestCase):
    def test_pasted_not_recognized_error_triggers(self):
        self.assertEqual(diagnose.should_diagnose(GIT_ERR, "git"), "error")

    def test_unknown_command_with_a_flag_triggers_as_bare(self):
        self.assertEqual(diagnose.should_diagnose("ipcongih /all", "ipcongih", known=set()), "bare")
        self.assertEqual(diagnose.should_diagnose("gti -v", "gti", known={"git"}), "bare")

    def test_a_bare_word_is_left_alone(self):
        # a lone word with no flags could be a greeting, a name or a topic — never diagnose it as a command
        self.assertIsNone(diagnose.should_diagnose("hello", "hello", known=set()))
        self.assertIsNone(diagnose.should_diagnose("ipcongih", "ipcongih", known=set()))
        self.assertIsNone(diagnose.should_diagnose("thanks", "thanks", known=set()))

    def test_a_known_command_is_left_alone(self):
        self.assertIsNone(diagnose.should_diagnose("git -v", "git", known={"git"}))

    def test_a_real_sentence_is_not_a_command(self):
        self.assertIsNone(diagnose.should_diagnose("how do I use git on windows?", "how", known=set()))
        self.assertIsNone(diagnose.should_diagnose("what is the latest nmap version", "what", known=set()))

    def test_unsafe_names_rejected(self):
        self.assertIsNone(diagnose.should_diagnose("rm; evil", "rm;", known=set()))


class TypoTest(unittest.TestCase):
    def test_finds_the_intended_command(self):
        self.assertEqual(diagnose.closest("ipcongih"), "ipconfig")      # the headline case
        self.assertEqual(diagnose.closest("ipconfg"), "ipconfig")
        self.assertEqual(diagnose.closest("netsat"), "netstat")

    def test_gibberish_is_not_matched(self):
        self.assertIsNone(diagnose.closest("zzzzzzz"))          # nothing is close
        self.assertNotEqual(diagnose.closest("vdlsd"), "vds")   # a much-shorter real command isn't offered


class VerdictTest(unittest.TestCase):
    def test_installed_says_so(self):
        v = diagnose.verdict("git", "git pull", found=True, suggestion=None, is_repo=None)
        self.assertIn("installed and on your PATH", v)

    def test_typo_names_the_real_command_and_fixes_it(self):
        v = diagnose.verdict("ipcongih", "ipcongih /all", found=False, suggestion="ipconfig", is_repo=None)
        self.assertIn("you mean", v.lower())
        self.assertIn("ipconfig", v)
        self.assertIn("ipconfig /all", v)                              # the corrected command

    def test_missing_gives_path_then_install(self):
        v = diagnose.verdict("foobar", "foobar", found=False, suggestion=None, is_repo=None)
        self.assertIn("NEW terminal", v)

    def test_git_repo_premise_folded_in(self):
        v = diagnose.verdict("git", "git pull", found=True, suggestion=None, is_repo=False)
        self.assertIn("isn't a git repository", v)
        v2 = diagnose.verdict("git", "git pull", found=True, suggestion=None, is_repo=True)
        self.assertIn("is* a git repo", v2)

    def test_git_op_detection(self):
        self.assertTrue(diagnose.is_git_op("git pull origin main"))
        self.assertFalse(diagnose.is_git_op("git --version"))


if __name__ == "__main__":
    unittest.main()
