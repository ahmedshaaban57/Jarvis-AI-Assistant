"""Fixes for what Ahmed's own final test found on 18 Dec: Word length, /cards, Forget, voices, lecture picks."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402
from core import file_tools, lectures, memory  # noqa: E402
from plugins import cards  # noqa: E402


class WordLength(unittest.TestCase):
    def test_reads_the_length_he_asked_for(self):
        self.assertEqual(file_tools.asked_length("make a Word file with 3 lines about TCP"), (3, "lines"))
        self.assertEqual(file_tools.asked_length("write five short bullet points on DNS"), (5, "bullet points"))
        self.assertIsNone(file_tools.asked_length("make a Word file about TCP"))
        self.assertIsNone(file_tools.asked_length("explain RFC 793 in a document"))

    def run_create(self, question, content):
        folder = tempfile.mkdtemp()
        approved = []
        ctx = SimpleNamespace(last_question=question, cwd=lambda: folder, approve=lambda a: approved.append(a) or True)
        with mock.patch.object(file_tools, "_path", lambda c, p: os.path.join(folder, p)):
            try:
                result = file_tools.create_document(ctx, {"path": "tcp.docx", "content": content}, "c1", None)
            except Exception as exc:  # noqa: BLE001 - python-docx may be missing in a test venv
                result = {"text": f"write step: {exc}"}
        return result, approved

    def test_too_many_lines_are_sent_back_before_anything_is_written(self):
        result, approved = self.run_create("Create a Word file with 3 lines about TCP",
                                           "# TCP\n" + "\n".join(f"Paragraph {i}." for i in range(12)))
        self.assertIn("Not made yet", result["text"])
        self.assertIn("3 lines", result["text"])
        self.assertEqual(approved, [])

    def test_the_right_length_goes_on_to_approval(self):
        result, approved = self.run_create("Create a Word file with 3 lines about TCP",
                                           "# TCP\nTCP is reliable.\nIt uses a handshake.\nIt orders bytes.")
        self.assertNotIn("Not made yet", result["text"])
        self.assertEqual(len(approved), 1)


class Cards(unittest.TestCase):
    def test_one_card_per_line_semicolons_and_the_typed_arrow(self):
        for typed in ("ذاكرة: memory\nCPU: processor", "ذاكرة: memory; CPU: processor", "ذاكرة: memory ↵ CPU: processor"):
            shown = cards.run(typed, None)["show"]
            self.assertIn("Q2. CPU", shown, typed)
            self.assertIn("A1. memory", shown, typed)

    def test_a_piece_without_a_definition_is_named_not_fatal(self):
        shown = cards.run("memory / cpu: processor", None)["show"]
        self.assertIn("Q1. cpu", shown)
        self.assertIn("Skipped (no definition after ':'): memory", shown)

    def test_slash_inside_a_term_is_kept(self):
        self.assertIn("Q1. TCP/IP", cards.run("TCP/IP: the internet's protocol suite", None)["show"])

    def test_hint_no_longer_shows_the_arrow(self):
        self.assertNotIn("↵", cards.USAGE)


class Forget(unittest.TestCase):
    def setUp(self):
        self.mem = memory.Memory(tempfile.mkdtemp())
        self.mem.apply("add", "user", "My blockchain exam is on 15 December")
        self.mem.apply("add", "user", "I like short answers")
        self.patch = mock.patch.object(server.S, "memory", self.mem, create=True)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_patterns(self):
        for said in ("Forget", "forget that", "forget the last thing", "Jarvis, forget what I just said"):
            self.assertTrue(server.FORGET_LAST.fullmatch(said), said)
        self.assertFalse(server.FORGET_LAST.fullmatch("forget my exam date and remind me"))

    def test_a_bare_forget_only_says_what_would_go(self):
        reply = server.forget_last_memory(bare=True)
        self.assertIn("I like short answers", reply)
        self.assertEqual(len(self.mem.entries("user")), 2)

    def test_forget_that_removes_only_the_newest_note(self):
        reply = server.forget_last_memory()
        self.assertIn("I like short answers", reply)
        self.assertEqual(self.mem.entries("user"), ["My blockchain exam is on 15 December"])


class Voices(unittest.TestCase):
    def test_voice_questions_are_answered_from_disk(self):
        for said in ("show me all british coice optioons", "what voices do you have",
                     "See what voices are currently available on this laptop? yes", "الاصوات اللي عندك"):
            self.assertTrue(server.asks_for_voices(said), said)

    def test_other_questions_are_not(self):
        for said in ("what is dns", "write a python voice assistant script with options",
                     "my microphone voice is quiet", "what is a voice over IP"):
            self.assertFalse(server.asks_for_voices(said), said)

    def test_the_list_names_the_installed_voices(self):
        folder = tempfile.mkdtemp()
        for name in ("en_GB-alan-medium.onnx", "ar_JO-kareem-medium.onnx"):
            open(os.path.join(folder, name), "wb").close()
        fake_tts = SimpleNamespace(kokoro_files_ok=lambda: True)
        with mock.patch.object(server.E, "VOICE_DIR", folder), mock.patch.object(server.S, "tts", fake_tts, create=True), \
                mock.patch.object(server.S, "cfg", {"tts_engine": "kokoro", "kokoro_voice": "bm_george"}, create=True):
            text = server.voice_list()
        self.assertIn("**bm_george** (Kokoro): British male", text)
        self.assertIn("(in use now)", text)
        self.assertIn("**en_GB-alan-medium** (Piper, plainer): British", text)
        self.assertIn("ar_JO-kareem-medium", text)
        with mock.patch.object(server.E, "VOICE_DIR", folder), mock.patch.object(server.S, "tts", fake_tts, create=True), \
                mock.patch.object(server.S, "cfg", {"tts_engine": "kokoro", "kokoro_voice": "bm_george"}, create=True):
            british = server.voice_list("show me all british voice options")
        self.assertIn("British voices", british)
        self.assertIn("bm_lewis", british)
        self.assertNotIn("am_michael", british)
        self.assertNotIn("ar_JO", british)

    def test_use_voice(self):
        self.assertEqual(server.USE_VOICE.match("use bm_lewis")[1], "bm_lewis")
        self.assertEqual(server.USE_VOICE.match("switch to en_GB-alan-medium")[1], "en_GB-alan-medium")


class WordLines(unittest.TestCase):
    def test_three_lines_must_be_short(self):
        folder = tempfile.mkdtemp()
        ctx = SimpleNamespace(last_question="Create a Word file with 3 lines about TCP", cwd=lambda: folder,
                              approve=lambda a: False)
        long = "# TCP\n" + "\n".join("TCP is reliable. It uses acknowledgments and retransmissions." for _ in range(3))
        with mock.patch.object(file_tools, "_path", lambda c, p: os.path.join(folder, p)):
            result = file_tools.create_document(ctx, {"path": "t.docx", "content": long}, "c", None)
        self.assertIn("single short sentence", result["text"])


class CommandText(unittest.TestCase):
    def test_asks_for_a_command_to_run_himself(self):
        from core import turn_guidance
        for said in ("Command only: find all .log files under /var/log bigger than 10 MB.",
                     "PowerShell only: list the 10 largest files under C:\\Users\\Public",
                     "Which program is listening on port 8765? Give me the PowerShell command."):
            self.assertTrue(turn_guidance.wants_command_text(said), said)
        for said in ("run ipconfig for me", "what is my ip", "Give me the command to clean temp files and run it"):
            self.assertFalse(turn_guidance.wants_command_text(said), said)


class Cvss(unittest.TestCase):
    def test_known_scores(self):
        from core import cvss
        for vector, score in (("AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", 9.8), ("AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H", 8.8),
                              ("AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N", 6.1), ("AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H", 10.0)):
            self.assertEqual(cvss.base_score(vector), score, vector)

    def test_a_wrong_score_is_corrected_from_its_vector(self):
        from core import turn_guidance
        out = turn_guidance.constrained_reply("Score this with CVSS 3.1",
                                              "It gets **8.8** (High).\n`AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`")
        self.assertIn("**9.8** (Critical)", out)
        self.assertNotIn("8.8", out)

    def test_the_version_number_is_not_a_score(self):
        from core import cvss
        out = cvss.correct("Score this with CVSS 3.1", "The CVSS 3.1 base score is **7.5**, vector "
                                                        "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H (High).")
        self.assertIn("CVSS 3.1 base score is **9.8**", out)
        self.assertIn("CVSS:3.1/AV:N", out)
        self.assertIn("Critical", out)

    def test_untouched_without_cvss_or_when_right(self):
        from core import cvss
        self.assertEqual(cvss.correct("what is 8.8 + 1", "9.8"), "9.8")
        right = "9.8 Critical `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`"
        self.assertEqual(cvss.correct("cvss please", right), right)


class TeacherRetry(unittest.TestCase):
    def test_an_incomplete_lesson_is_asked_for_once_more(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest import mock
        from core import teacher
        good = {"plan": ["Units", "Practice"], "lesson": "A hash is one-way.", "exercise": "Can MD5 be decrypted?",
                "key": "No, only guessed.", "citations": []}
        with tempfile.TemporaryDirectory() as tmp:
            def start(tutor, ask):
                setup = tutor.answer(teacher.wanted("Teach me hashing", []), mock.Mock())
                history = [{"role": "assistant", "content": setup}]
                return tutor.answer(teacher.wanted("Know hashing | beginner | 10 minutes", history), ask)

            ask = mock.Mock(side_effect=[json.dumps({"plan": ["Units"]}), json.dumps(good)])
            answer = start(teacher.Tutor(Path(tmp) / "progress.json"), ask)
            self.assertEqual(ask.call_count, 2)
            self.assertIn("Can MD5 be decrypted?", answer)
            ask = mock.Mock(return_value="not json at all")
            self.assertIn(teacher.RETRY[0], start(teacher.Tutor(Path(tmp) / "p2.json"), ask))
            self.assertEqual(ask.call_count, 2)


class Lectures(unittest.TestCase):
    def test_course_and_lecture_words_do_not_block_a_match(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "lect"))
        paths = {os.path.join(root, "lect", f"Lec {n}_CCY4103  Blockchain and Applications.pdf"): None for n in (1, 2, 3)}
        path, nearby = lectures.choose(root, paths, "blockchain course", 1)
        self.assertTrue(path and path.endswith("Lec 1_CCY4103  Blockchain and Applications.pdf"), nearby)

    def test_picking_from_the_list_explains_the_first_request(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "lect"))
        for n in (1, 2):
            with open(os.path.join(root, "lect", f"Lec {n}_CCY4103  Blockchain and Applications.txt"), "w",
                      encoding="utf-8") as f:
                f.write(f"Lecture {n} text")
        history = [{"role": "user", "content": "Explain lecture 1 of blockchain course"},
                   {"role": "assistant", "content": "I couldn’t identify a single matching lecture.\nClosest matches:\n"
                    "- Lec 1_CCY4103  Blockchain and Applications.txt (lect)\n"
                    "- Lec 2_CCY4103  Blockchain and Applications.txt (lect)"}]
        knowledge = SimpleNamespace(lecture_root=root, is_lecture=lambda p: True)
        def read(path):
            with open(path, encoding="utf-8") as f:
                return f.read()
        old = server.S.history
        server.S.history = history          # a per-turn property: set and put back by hand
        self.addCleanup(setattr, server.S, "history", old)
        with mock.patch.object(server.S, "knowledge", knowledge, create=True), \
                mock.patch.object(server.E, "read_document", read):
            doc, first = server.picked_lecture("Lec 1_CCY4103 Blockchain and Applications.txt (lect) this one")
            self.assertEqual(first, "Explain lecture 1 of blockchain course")
            self.assertEqual(doc["text"], "Lecture 1 text")
            doc, _ = server.picked_lecture("2")
            self.assertEqual(doc["text"], "Lecture 2 text")
            self.assertIsNone(server.picked_lecture("what is dns"))


if __name__ == "__main__":
    unittest.main()
