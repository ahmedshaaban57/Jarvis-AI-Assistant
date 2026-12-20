"""Codex phase 18: fixer rules that fired on output from the wrong program."""
import unittest

from core import fixer


def rules(cmd, out, code=1):
    return {f["rule"] for f in fixer.suggest(cmd, out, code)}


class FalseMatchTest(unittest.TestCase):
    def test_generic_errors_from_other_programs_stay_quiet(self):
        self.assertNotIn("wsl_errors", rules("someapp.exe", "Catastrophic failure"))
        self.assertIn("wsl_errors", rules("wsl -d kali-linux", "Catastrophic failure"))
        self.assertNotIn("windows_shares", rules("printui.exe /s", "System error 5 has occurred."))
        self.assertIn("windows_shares", rules("net use Z: \\\\srv\\share", "System error 5 has occurred."))
        self.assertNotIn("dpkg_errors", rules("git checkout main", "Errors were encountered while processing"))
        self.assertIn("dpkg_errors", rules("sudo apt install x", "Errors were encountered while processing:\n foo\n"))
        self.assertNotIn("ssh_password", rules("dashboard login", "Permission denied, please try again"))
        self.assertIn("ssh_password", rules("ssh kali@10.0.0.5", "Permission denied, please try again"))
        self.assertNotIn("disk_full", rules("pytest tests/test_storage.py", "test_enospc_handled PASSED", 0))
        self.assertIn("disk_full", rules("cp big.iso /mnt", "cp: error writing: No space left on device", 1))


if __name__ == "__main__":
    unittest.main()


class CtfGateTest(unittest.TestCase):
    def test_definition_question_does_not_pick_the_workflow(self):
        import os
        from core import agent
        from core.skills import Skills
        lib = Skills(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills"))
        pick = agent.pick_skill(lib, "What is a CTF flag?")
        self.assertFalse(pick and pick["name"] == "ctf-lab-workflow")
        pick = agent.pick_skill(lib, "I'm stuck on the HTB box, how do I enumerate SMB to get the user flag?")
        self.assertTrue(pick and pick["name"] == "ctf-lab-workflow")
