"""Task 27 reasoning changes rebuilt in the cloud (12 Dec): how-only turns, the narrowed mentor rule,
finish_gap, and the Linux-target check. Runs with a scripted stand-in model, no Ollama."""
import unittest
from unittest import mock

from core import agent, winshell
from core.answercheck import ToolUse


def T(name, preview="ok", **args):
    return ToolUse(name, name, args, {"preview": preview})


class HowOnlyTest(unittest.TestCase):
    def test_how_questions(self):
        for q in ["How do I make a venv in Python?", "how can I check which process uses port 8080?",
                  "Can you show me how to reset the Windows network stack?", "ازاي اعمل venv؟",
                  "What's the easiest way to free disk space on C:?"]:
            self.assertTrue(agent.how_only(q), q)

    def test_requests_to_do_it_are_not_how_only(self):
        for q in ["Can you make a venv for me?", "Set up my project", "make a folder called lab",
                  "How do I fix pip not recognized? please fix it", "How do I install git? then install it",
                  "Explain how to make a venv, then please create it here", "fix it for me", ""]:
            self.assertFalse(agent.how_only(q), q)


class MentorTest(unittest.TestCase):
    def test_build_with_me_is_a_mentor_request(self):
        for q in ["Be my mentor and guide me step by step to build a port scanner",
                  "help me build a flask app", "let's build a todo app with me step by step"]:
            self.assertTrue(agent.MENTOR.search(q), q)

    def test_explanations_are_not(self):
        for q in ["explain step by step how a TCP handshake works",
                  "walk me through how test-first works, step by step",
                  "How does DNS work? step by step please", "اشرح خطوة بخطوة ازاي الـ DNS بيشتغل"]:
            self.assertFalse(agent.MENTOR.search(q), q)


class FinishGapTest(unittest.TestCase):
    def test_claims_need_a_successful_matching_tool(self):
        self.assertIs(agent.finish_gap("I saved notes.txt.", [T("write_file", "declined", path="notes.txt")], "q"),
                      agent.NUDGE_FINISH_CLAIM)
        self.assertIsNone(agent.finish_gap("I saved notes.txt.", [T("write_file", path="C:/x/notes.txt")], "q"))
        self.assertIs(agent.finish_gap("I have installed the package.", [T("run_command", "declined")], "q"),
                      agent.NUDGE_FINISH_CLAIM)

    def test_honest_answers_pass(self):
        self.assertIsNone(agent.finish_gap("You can save it as notes.txt.", [], "q"))
        self.assertIsNone(agent.finish_gap("I saved it yesterday in another chat.", [], "q"))
        long_steps = "Run this yourself:\n```powershell\nipconfig /flushdns\n```\nThen try again."
        self.assertIsNone(agent.finish_gap(long_steps, [T("run_command", "declined", command="ipconfig /flushdns")], "q"))


class LinuxTargetTest(unittest.TestCase):
    def test_targets(self):
        self.assertTrue(winshell.linux_target("my Kali VM can't find burpsuite"))
        self.assertTrue(winshell.linux_target("copy a file from Windows to my Kali VM"))
        self.assertFalse(winshell.linux_target("I don't use WSL, how do I install git?"))
        self.assertFalse(winshell.linux_target("how do I turn on WSL from PowerShell on Windows"))
        self.assertFalse(winshell.linux_target("my laptop wifi keeps dropping"))

    def test_bash_block_for_kali_gets_no_windows_note(self):
        ans = "```bash\nsudo apt update && sudo apt install burpsuite\n```"
        self.assertEqual(winshell.check_answer(ans, "my Kali VM can't find burpsuite")[1:], ([], []))


class RunWiringTest(unittest.TestCase):
    """agent.run end to end with a stand-in model: what the model is offered and told."""

    def run_turn(self, question, replies):
        seen = []
        replies = iter(replies)

        class Skills:
            def all(self):
                return []

            def view(self, name):
                return ""

            def library_count(self):
                return 0

        class Ctx:
            base, model, ctx_tokens, skills, mcp, lab = "", "m", 16384, Skills(), None, None
            events = []

            def emit(self, e):
                self.events.append(e)

            def cancelled(self):
                return False

            def cwd(self):
                return "."

        def fake_stream(base, model, messages, tools=None, **k):
            seen.append({"tools": [t["function"]["name"] for t in tools or []],
                         "system": [m["content"] for m in messages if m["role"] == "system"],
                         "last": messages[-1]["content"]})
            yield ("text", next(replies))

        all_tools = [{"function": {"name": n}} for n in ("run_command", "write_file", "read_file", "web_search",
                                                          "use_skill", "update_plan", "project")]
        with mock.patch.object(agent.llm, "chat_stream", side_effect=fake_stream), \
                mock.patch.object(agent, "schemas", lambda ctx, convo="": list(all_tools)), \
                mock.patch.object(agent.fixer, "suggest", return_value=[]):
            answer, _ = agent.run(Ctx(), [{"role": "system", "content": "s"},
                                          {"role": "user", "content": question}])
        return answer, seen

    def test_missing_claim_requires_actual_read(self):
        with mock.patch.object(agent, "run_tool", return_value={"text": "No such file", "preview": "not found"}) as read:
            answer, seen = self.run_turn("Does lesson.md exist?", ["Yes", "It was not found."])
        self.assertEqual(read.call_args.args[1:3], ("read_file", {"path": "lesson.md"}))
        self.assertNotIn("Yes", answer)
        self.assertEqual(len(seen), 2)

    def test_how_only_turn_cannot_run_commands(self):
        answer, seen = self.run_turn("How do I make a venv in Python?",
                                     ["Run `python -m venv .venv`, then `.\\.venv\\Scripts\\activate`."])
        self.assertNotIn("run_command", seen[0]["tools"])
        self.assertNotIn("write_file", seen[0]["tools"])
        self.assertIn("read_file", seen[0]["tools"])
        self.assertIn(agent.HOWTO_NOTE, seen[0]["system"])
        self.assertIn("venv", answer)

    def test_do_it_turn_keeps_every_tool(self):
        _, seen = self.run_turn("Make a venv in C:\\work\\app for me", ["Done planning."])
        self.assertIn("run_command", seen[0]["tools"])
        self.assertNotIn(agent.HOWTO_NOTE, seen[0]["system"])

    def test_false_save_claim_is_sent_back(self):
        answer, seen = self.run_turn("Summarise what we said about the router",
                                     ["I have created the file summary.md.", "Here is the summary: Groq first."])
        self.assertEqual(len(seen), 2)
        self.assertIn("Automatic check", seen[1]["last"])
        self.assertEqual(answer.strip(), "Here is the summary: Groq first.")

    def test_kali_question_gets_the_linux_note(self):
        _, seen = self.run_turn("my Kali VM says E: Unable to locate package burpsuite",
                                ["Run `sudo apt update` first."])
        self.assertIn(agent.LINUX_NOTE, seen[0]["system"])



class RealModelPromiseTest(unittest.TestCase):
    def test_steps_i_am_taking_without_a_tool_is_a_promise(self):
        from core import agent as A
        # qwen 9B's real reply on 13 Dec to "Make a folder called pwcheck and start a password checker project"
        reply = ("Understood, Ahmed. I will create a new directory named `pwcheck` and initialize a Python "
                 "project within it using `pipenv`, which is ideal for managing dependencies offline.\n\nHere are "
                 "the steps I am taking:\n1.  Creating the folder `pwcheck`.\n2.  Initializing a virtual "
                 "environment inside that folder.\n3.  Generating a basic project structure with a `main.py` and "
                 "a `README.md`.\n\nPlease allow me a moment to execute these commands.")
        q = "Make a folder called pwcheck and start a password checker project in it."
        self.assertEqual(A.needs_nudge(reply, [], q), A.NUDGE_PROMISE)
        self.assertIsNone(A.needs_nudge("Done: the folder exists and main.py runs.", ["run_command(mkdir)"], q))


if __name__ == "__main__":
    unittest.main()


class NamedFilesTest(unittest.TestCase):
    def test_existing_files_are_named(self):
        import os
        import shutil
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        open(os.path.join(d, "pinger.py"), "w").close()
        ctx = type("C", (), {"cwd": lambda self: d})()
        self.assertEqual(agent.named_files(ctx, "why does pinger.py hang? also check missing.py"), ["pinger.py"])
        self.assertEqual(agent.named_files(ctx, "what is python?"), [])


class SkillGapTest(unittest.TestCase):
    SKILL = ("---\nname: x\n---\n## Quick answer\n"
             "- **Merge conflict:** run `git status` to see the files, fix the markers, `git add FILE`, then "
             "`git commit`. Give up with `git merge --abort`.\n"
             "- **Push rejected (behind):** `git pull --rebase` then `git push`.\n## More\n")

    def test_missing_skill_commands_get_one_nudge(self):
        q = "how do I fix a merge conflict and give up if needed?"
        nudge = agent.skill_gap("Open the files and pick the right lines.", self.SKILL, q)
        self.assertIn("git merge --abort", nudge)
        self.assertIsNone(agent.skill_gap("Run `git status`, fix, `git add`, `git commit`; or `git merge --abort`.",
                                          self.SKILL, q))

    def test_unclear_or_unrelated_questions_are_left_alone(self):
        self.assertIsNone(agent.skill_gap("Anything.", self.SKILL, "what is git?"))
        self.assertIsNone(agent.skill_gap("Anything.", "no quick answer here", "how do I fix a merge conflict"))


class Codex264AfterMergeTest(unittest.TestCase):
    """Phase 18: these #264 behaviours were lost in the cloud merge."""
    def test_explain_what_is_how_only(self):
        from core import agent as A
        self.assertTrue(A.how_only("Explain what a Python virtual environment is"))

    def test_step_by_step_alone_is_not_mentoring(self):
        from core import agent as A
        self.assertFalse(A.MENTOR.search("Please list the steps, step by step"))
        self.assertTrue(A.MENTOR.search("Guide me step by step to build a port scanner project"))

    def test_unbacked_commit_and_push_claims(self):
        from core import agent as A, answercheck
        for claim in ["I committed and pushed your changes to GitHub.", "Done, pushed to origin main.",
                      "All changes are committed."]:
            self.assertEqual(A.finish_gap(claim, [], "commit and push"), A.NUDGE_FINISH_CLAIM, claim)
        ran = [answercheck.ToolUse("run_command", "git push", {"command": "git push"}, {"preview": "ok", "text": "pushed"})]
        self.assertIsNone(A.finish_gap("I pushed your changes.", ran, "push"))

    def test_powershell_into_wsl_is_linux(self):
        from core import winshell
        self.assertTrue(winshell.linux_target("copy a file from PowerShell into WSL"))
        self.assertFalse(winshell.linux_target("I don't use WSL, how do I list files in PowerShell?"))
