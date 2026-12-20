"""Phase 32: "the command only" answers and the hidden-files fact for PowerShell 5.1."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import winshell  # noqa: E402
from core.turn_guidance import command_only, constrained_reply  # noqa: E402

DRAFT = ("To get the first three lines in PowerShell 5.1, use:\n\n```powershell\nGet-Content plan.txt -TotalCount 3\n```\n\n"
         "Or the alias:\n\n```powershell\ngc plan.txt -First 3\n```")


class CommandOnlyTest(unittest.TestCase):
    def test_keeps_only_the_first_command_when_asked(self):
        for question in ("Write only the command for head -n 3 plan.txt", "Give me the command only",
                         "اكتب السطر بس متشغلوش", "اكتب PS command بس يجيب hidden files"):
            self.assertEqual(constrained_reply(question, DRAFT),
                             "```powershell\nGet-Content plan.txt -TotalCount 3\n```", question)

    def test_leaves_normal_answers_alone(self):
        self.assertEqual(constrained_reply("How do I read the first 3 lines?", DRAFT), DRAFT)
        self.assertIsNone(command_only("Give me the command only", "No code here, sorry."))

    def test_leaves_multi_line_scripts_alone(self):
        script = "Here:\n```powershell\na.exe\nif ($LASTEXITCODE -eq 0) { b.exe }\n```"
        self.assertIsNone(command_only("command only please", script))

    def test_comment_lines_are_not_the_command(self):
        draft = "```powershell\n# first three lines\nGet-Content plan.txt -TotalCount 3\n```"
        self.assertEqual(command_only("just the command", draft),
                         "```powershell\nGet-Content plan.txt -TotalCount 3\n```")


class HiddenFilesFactTest(unittest.TestCase):
    def test_dot_files_are_not_hidden_files_on_windows(self):
        cmd = "Get-ChildItem -File | Where-Object { $_.Name -match '^\\.' }"
        found = winshell.problems(cmd, "list hidden files only")
        self.assertTrue(any("-Hidden" in p for p in found), found)

    def test_correct_command_passes(self):
        self.assertEqual(winshell.problems("Get-ChildItem -Hidden -File", "list hidden files only"), [])

    def test_dot_pattern_without_hidden_question_is_left_alone(self):
        self.assertEqual(winshell.problems("Get-ChildItem | Where-Object { $_.Name -like '.*' }", "list config files"), [])


class ReadTheNamedFileTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with open(os.path.join(self.tmp.name, "README.md"), "w", encoding="utf-8") as f:
            f.write("# PulseBox")

    def read(self, text):
        from core.agent import NAMED_FILE
        from core.turn_guidance import existing_file_read
        return existing_file_read(text, NAMED_FILE.findall(text), self.tmp.name)

    def test_a_question_about_an_existing_file_reads_it(self):
        self.assertEqual(self.read("بص README.md وقولي اسم المشروع"), ("read_file", "path", "README.md"))
        self.assertEqual(self.read("What is the project name in README.md?"), ("read_file", "path", "README.md"))

    def test_no_forced_read(self):
        for text in ("What is in missing.md?", "Don't open README.md, just tell me what a README is",
                     "Run README.md", "Scan README.md with Rya", "How do I write a README.md?",
                     "Compare README.md with notes.txt"):
            self.assertIsNone(self.read(text), text)


if __name__ == "__main__":
    unittest.main()
