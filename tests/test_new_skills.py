"""Phase 13 skills added in the cloud (12 Dec): docker-desktop, python-testing, ctf-lab-workflow. They must load,
stay within the size rules, pass the import threat scan, get picked for their own questions (English and
Egyptian Arabic) and not steal questions that belong to older skills."""
import os
import unittest

from core import agent, skillcheck
from core.skills import Skills

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEW = ("docker-desktop", "python-testing", "ctf-lab-workflow")


class NewSkillsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = Skills(os.path.join(HERE, "skills"))
        cls.skills.library_count = lambda: 0

    def pick(self, q):
        s = agent.pick_skill(self.skills, q)
        return s and s["name"]

    def test_files_follow_the_rules(self):
        for name in NEW:
            s = self.skills.find(name)
            self.assertIsNotNone(s, name)
            self.assertLessEqual(len(s["description"]), 120, name)
            with open(os.path.join(HERE, "skills", name, "SKILL.md"), encoding="utf-8") as f:
                text = f.read()
            self.assertLess(len(text), 4000, name)
            self.assertNotEqual(skillcheck.verdict(skillcheck.scan(text)), "dangerous", name)

    def test_picked_for_their_questions(self):
        cases = {"docker says error during connect, is the daemon running?": "docker-desktop",
                 "الدوكر مش شغال": "docker-desktop",
                 "how do I write a pytest fixture": "python-testing",
                 "my unittest says Ran 0 tests": "python-testing",
                 "عايز اكتب تيستات للكود بتاعي": "python-testing",
                 "I'm doing a TryHackMe box, how should I start recon?": "ctf-lab-workflow",
                 "picoCTF base64 challenge": "ctf-lab-workflow"}
        for q, want in cases.items():
            self.assertEqual(self.pick(q), want, q)

    def test_older_skills_keep_their_questions(self):
        cases = {"kali apt can't find burpsuite": "kali-linux",
                 "my python script crashes with KeyError": "python-debugging",
                 "git push rejected": "github-repo-work",
                 "how do I scan my lab with nmap": "nmap-lab-recon"}
        for q, want in cases.items():
            self.assertEqual(self.pick(q), want, q)


if __name__ == "__main__":
    unittest.main()
