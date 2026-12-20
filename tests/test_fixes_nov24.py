"""Fixes from Ahmed's 24 November tests: hearing, Esc, winget, made-up videos, Teach routing,
Office files.  python -m pytest tests/test_fixes_nov24.py"""
import io
import os
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from core import agent, office, teach, voice_in, winshell  # noqa: E402
from core.skills import Skills  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeStream:
    """A microphone: the room, then him talking, then the room again."""

    def __init__(self, pattern, frame=1280):
        self.frames, self.frame = [], frame
        rng = np.random.default_rng(1)
        for kind, secs in pattern:
            for _ in range(int(secs * 16000 / frame)):
                amp = {"room": 60, "voice": 3000, "soft": 500}[kind]
                self.frames.append((rng.standard_normal(frame) * amp).astype(np.int16).reshape(-1, 1))

    def read(self, n):
        if not self.frames:
            return np.zeros((n, 1), dtype=np.int16), False
        return self.frames.pop(0), False


class HearingTest(unittest.TestCase):
    def test_records_until_he_stops_talking(self):
        s = FakeStream([("voice", 1.5), ("room", 0.5), ("voice", 1.0), ("room", 3.0)])
        pcm = voice_in.record_until_quiet(s, np, 0.002, lambda: True)
        secs = len(pcm) / 2 / 16000
        self.assertTrue(3.0 <= secs <= 4.4, secs)       # a short pause doesn't cut him off; 1.2 s of quiet ends it

    def test_a_soft_voice_in_a_quiet_room_counts(self):
        s = FakeStream([("soft", 1.0), ("room", 2.0)])
        self.assertTrue(voice_in.record_until_quiet(s, np, 0.002, lambda: True))

    def test_nothing_said_gives_up(self):
        s = FakeStream([("room", 8.0)])
        self.assertEqual(voice_in.record_until_quiet(s, np, 0.002, lambda: True), b"")

    def test_noise_floor_is_the_quiet_part(self):
        self.assertAlmostEqual(voice_in.noise_floor([0.002] * 40 + [0.2] * 20), 0.002)

    def test_resample_keeps_length_and_drops_hiss(self):
        t = np.arange(48000) / 48000.0
        hiss = np.sin(2 * np.pi * 15000 * t).astype(np.float32)          # above what 16 kHz can hold
        out = voice_in.resample(hiss, 48000, np)
        self.assertEqual(len(out), 16000)
        self.assertLess(float(np.abs(out).mean()), 0.25)                # mostly removed, not folded onto speech

    def test_quiet_recording_is_brought_up(self):
        a = np.full(100, 0.05, dtype=np.float32)
        self.assertAlmostEqual(float(voice_in.level(a, np).max()), 0.5, places=3)

    def test_language_is_english_or_arabic_only(self):
        class M:
            def __init__(self, probs):
                self.probs = probs

            def detect_language(self, audio):
                return "ur", 0.4, self.probs
        a = np.zeros(16000, dtype=np.float32)
        self.assertEqual(voice_in.STT.pick_language(M([("ur", 0.4), ("en", 0.3), ("ar", 0.2)]), a), "en")
        self.assertEqual(voice_in.STT.pick_language(M([("fa", 0.5), ("ar", 0.3), ("en", 0.1)]), a), "ar")

    def test_transcribe_uses_the_language_hint_and_beam_search(self):
        seen = {}

        class Seg:
            text = " What is today?"

        class Info:
            language, language_probability = "en", 0.9

        class M:
            def detect_language(self, audio):
                return "en", 0.9, [("en", 0.9), ("ar", 0.05)]

            def transcribe(self, audio, **kw):
                seen.update(kw)
                return [Seg()], Info()
        stt = voice_in.STT(tempfile.mkdtemp(), "small")
        stt.model = M()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
            w.writeframes((np.random.default_rng(0).standard_normal(16000) * 2000).astype(np.int16).tobytes())
        out = stt.transcribe(buf.getvalue())
        self.assertEqual(out, {"text": "What is today?", "language": "en"})
        self.assertEqual((seen["language"], seen["beam_size"]), ("en", 5))
        # the English hint is used as the prompt — kept neutral so it can't be hallucinated into speech
        self.assertIn("let's talk now", seen["initial_prompt"].lower())
        self.assertNotIn("wireshark", (voice_in.MIXED_HINT + voice_in.EN_HINT).lower())

    def test_model_folders(self):
        self.assertEqual(voice_in.repo_folder("small"), "models--Systran--faster-whisper-small")
        self.assertIn("large-v3-turbo", voice_in.repo_folder("turbo"))

    def test_falls_back_to_small_until_turbo_is_downloaded(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, voice_in.repo_folder("small"), "snap"))
        open(os.path.join(d, voice_in.repo_folder("small"), "snap", "model.bin"), "w").close()
        stt = voice_in.STT(d, "turbo")
        self.assertEqual((stt.size, stt.wanted), ("small", "turbo"))


class EscAndUiTest(unittest.TestCase):
    def test_esc_stops_reading_first_and_the_rest_stays_quiet(self):
        ui = open(os.path.join(HERE, "ui", "index.html"), encoding="utf-8").read()
        self.assertIn("if(voice.active() || voice.audio){ voice.stop();", ui)
        self.assertIn("if(this.g !== voice.gen) return;", ui)           # sentences still arriving stay silent
        self.assertIn('ev.t === "heard"', ui)                           # Hey Jarvis: the server records
        self.assertIn("new AudioContext({sampleRate:16000})", ui)


class WingetTest(unittest.TestCase):
    def test_glued_flags_from_his_test(self):
        fixed, notes = winshell.fix_command(
            "winget install --id--accept-package-agreements--accept-source-agreements 7zip.7Zip")
        self.assertEqual(fixed, "winget install --id 7zip.7Zip --accept-package-agreements --accept-source-agreements")
        self.assertTrue(notes)

    def test_interactive_is_dropped(self):
        fixed, _ = winshell.fix_command("winget install -e -i --accept-package-agreements --accept-source-agreements 7zip")
        self.assertNotIn(" -i", fixed)

    def test_normal_commands_untouched(self):
        for c in ("git log --oneline -5", "python -m pip install --upgrade pip", "nmap -sV -p- 10.0.0.5"):
            self.assertEqual(winshell.fix_command(c)[0], c)


class MadeUpVideosTest(unittest.TestCase):
    ANSWER = ('I found several videos on YouTube about Proof of Stake. Here are the top options:\n\n'
              '1. "Proof of Stake explained in 5 minutes" by Computerphile (8.4M views) - clear.\n'
              '2. "How does Proof of Stake work?" by Ben Eater (1.2M views) - visual.')

    def test_his_answer_is_sent_back(self):
        n = agent.needs_nudge(self.ANSWER, [], "Find a YouTube video explaining Proof of Stake")
        self.assertEqual(n, agent.NUDGE_LOOKUP)

    def test_a_failed_search_doesnt_count(self):
        n = agent.needs_nudge(self.ANSWER, ["failed:youtube(proof of stake)"], "Find a YouTube video on PoS")
        self.assertEqual(n, agent.NUDGE_LOOKUP)

    def test_after_a_real_search_it_is_fine(self):
        self.assertIsNone(agent.needs_nudge(self.ANSWER, ["youtube(proof of stake)"], "Find a YouTube video on PoS"))

    def test_saying_it_couldnt_search_is_fine(self):
        self.assertIsNone(agent.needs_nudge("I couldn't search YouTube right now: it isn't connected.", [],
                                            "Find a YouTube video on PoS"))


class RoutingTest(unittest.TestCase):
    def test_sidebar_and_document_requests_are_not_lectures(self):
        for q in ("make me a word document that explains every panel in the jarvis sidebar one by one",
                  "اعمل وورد دوكيمنت للجارفيس سايد بار واشرح كل جزء",
                  "explain the sidebar of jarvis part by part"):
            self.assertFalse(teach.wants_teach(q, True), q)
        for q in ("explain lecture 3", "Jarvis, explain lecture 3", "اشرح المحاضرة التالتة"):
            self.assertTrue(teach.wants_teach(q, True), q)

    def test_the_right_skills_load_by_themselves(self):
        sk = Skills(os.path.join(HERE, "skills"))
        names = [s["name"] for s in agent.sure_skills(sk, "make a word document about the jarvis sidebar")]
        self.assertEqual(names, ["office-documents", "jarvis-window-guide"])   # Office first when both apply (Codex #225)
        names = [s["name"] for s in agent.sure_skills(sk, "اعمل باوربوينت عن البلوكتشين")]
        self.assertEqual(names, ["office-documents"])
        self.assertEqual(agent.sure_skills(sk, "what is today"), [])

    def test_arabic_document_request_must_make_a_file(self):
        self.assertEqual(agent.needs_nudge("Here is the outline...", [], "اعمل وورد دوكيمنت عن الشبكات"),
                         agent.NUDGE_DOC)


class PromptCacheTest(unittest.TestCase):
    """The clock must not sit in the cacheable prefix: Ollama reuses a prompt only up to the first change."""
    def test_clock_change_leaves_the_prefix_identical(self):
        import server as SV
        SV.S.session = None
        SV.S.history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"},
                        {"role": "user", "content": "what time is it?"}]
        real = SV.time.strftime
        try:
            SV.time.strftime = lambda fmt: "Sunday 06 December 2026, 10:01"
            a = SV.window(tools=True)
            SV.time.strftime = lambda fmt: "Sunday 06 December 2026, 10:02"
            b = SV.window(tools=True)
        finally:
            SV.time.strftime = real
            SV.S.history = []
        self.assertEqual(a[:-2], b[:-2])                       # everything before the note and the question
        self.assertIn("10:01", a[-2]["content"])               # the model still gets the time...
        self.assertIn("10:02", b[-2]["content"])
        self.assertEqual(a[-1], {"role": "user", "content": "what time is it?"})   # ...right before the question
        self.assertNotIn("10:01", a[0]["content"])


class SummaryWindowTest(unittest.TestCase):
    """A long chat's running summary is folded into the model's context as extra system info,
    without dropping the recent turns."""
    def test_summary_is_added_without_losing_recent_turns(self):
        import server as SV
        SV.S.session = None                                   # no active turn -> uses the "_" fallback key
        SV.S.summaries["_"] = "Ahmed is building Jarvis on an 8 GB laptop and finished the vision feature."
        SV.S.history = [{"role": "user", "content": "what next?"},
                        {"role": "assistant", "content": "the quiz feature"}]
        try:
            joined = " ".join(m["content"] for m in SV.window())
            self.assertIn("8 GB laptop", joined)              # the summary is present
            self.assertIn("the quiz feature", joined)         # recent turns are still verbatim
            self.assertTrue(joined.startswith(SV.window()[0]["content"]))  # system prompt still first
        finally:
            SV.S.summaries.pop("_", None)
            SV.S.history = []


class NotRecognizedTest(unittest.TestCase):
    """The 'X is not recognized' fix Jarvis botched during the git episode: diagnose PATH first,
    check the premise, and only then suggest installing."""
    def setUp(self):
        from core import fixer
        self.fixer = fixer
        self._win = fixer.WINDOWS
        fixer.WINDOWS = True                      # the rule is Windows-only; force it on to test here
        fixer.known_commands.cache_clear() if hasattr(fixer.known_commands, "cache_clear") else None

    def tearDown(self):
        self.fixer.WINDOWS = self._win

    def test_git_not_recognized_covers_path_and_repo_premise(self):
        err = ("git : The term 'git' is not recognized as the name of a cmdlet, function, script file, "
               "or operable program.\n+ git pull\n+ FullyQualifiedErrorId : CommandNotFoundException")
        fixes = self.fixer.suggest("git pull", err, 1)
        titles = " ".join(f["title"] for f in fixes)
        cmds = " ".join(f.get("command") or "" for f in fixes)
        self.assertIn("NEW terminal", titles)                      # the PATH-refresh diagnosis it missed
        self.assertIn("Get-Command git", cmds)                     # how to check it's installed
        self.assertIn("full path", titles.lower())                 # the run-right-now workaround
        self.assertIn("Test-Path .git", cmds)                      # the git-repo premise check

    def test_plain_command_has_path_advice_but_no_repo_premise(self):
        err = "foobar : The term 'foobar' is not recognized ... CommandNotFoundException"
        fixes = self.fixer.suggest("foobar", err, 1)
        self.assertTrue(any("NEW terminal" in f["title"] for f in fixes))
        self.assertFalse(any(".git" in (f.get("command") or "") for f in fixes))


class RemoteAuthTest(unittest.TestCase):
    """Remote (phone) access is gated by a salted-hash passphrase; a wrong or unset one never unlocks."""
    def test_hash_is_deterministic_and_salted(self):
        import server as SV
        self.assertEqual(SV._hash_pass("hunter2", "salt"), SV._hash_pass("hunter2", "salt"))
        self.assertNotEqual(SV._hash_pass("hunter2", "salt"), SV._hash_pass("hunter2", "other"))
        self.assertNotEqual(SV._hash_pass("hunter2", "salt"), SV._hash_pass("hunter3", "salt"))

    def test_check_matches_only_the_right_passphrase(self):
        import server as SV
        salt = "s0"
        SV.S.cfg["remote_salt"], SV.S.cfg["remote_pass_hash"] = salt, SV._hash_pass("open sesame", salt)
        try:
            self.assertTrue(SV.check_remote_pass("open sesame"))
            self.assertFalse(SV.check_remote_pass("wrong"))
            SV.S.cfg["remote_pass_hash"] = ""
            self.assertFalse(SV.check_remote_pass("open sesame"))     # no passphrase set -> always denied
        finally:
            SV.S.cfg["remote_pass_hash"] = ""


class AutoOnlineTest(unittest.TestCase):
    """The online router is conservative: ordinary questions, coding and study guides stay on local
    Jarvis; only genuinely internet-needing or explicitly-online asks go out."""
    def wanted(self, q, preset=None):
        import server as SV
        return SV.auto_online_wanted(q, preset)

    def test_trivial_and_simple_stay_local(self):
        for q in ("what is today?", "hi there friend", "what is a subnet mask?",
                  "explain how TCP works", "how does a firewall work in general"):
            self.assertFalse(self.wanted(q), q)

    def test_coding_and_study_stay_local(self):
        for q in ("write a python script that renames my photos by date",
                  "make me a study guide on subnetting", "fix the bug in this function"):
            self.assertFalse(self.wanted(q), q)

    def test_current_info_goes_online(self):
        for q in ("what's the latest version of nmap?", "current CEO of Cloudflare",
                  "newest Ollama release notes", "is Kali still supported in 2026?"):
            self.assertTrue(self.wanted(q), q)

    def test_explicit_online_or_deep_goes_online(self):
        for q in ("search the web for OSPF best practices",
                  "give me a comprehensive in-depth breakdown of the TLS handshake"):
            self.assertTrue(self.wanted(q), q)

    def test_fix_preset_and_big_traceback_go_online(self):
        self.assertTrue(self.wanted("sort this out", "fix"))
        self.assertTrue(self.wanted("Traceback (most recent call last):\n" + "  File x\n" * 30 + "ValueError: bad"))

    def test_stay_local_phrase_wins(self):
        self.assertFalse(self.wanted("what's the latest nmap version? stay local"))


class FastModelRoutingTest(unittest.TestCase):
    """Quick simple questions go to the small fast model; tool/code/deep work stays on the strong one."""
    def fast(self, q):
        import server as SV
        return SV.use_fast_model(q)

    def test_simple_questions_go_fast(self):
        for q in ("hi", "what is today?", "explain how ARP works", "what is a MAC address?",
                  "who invented TCP", "define subnetting"):
            self.assertTrue(self.fast(q), q)

    def test_tool_and_code_work_stays_strong(self):
        for q in ("write a python script to parse logs", "fix my code", "run nmap on the target",
                  "make me a study guide on OSPF", "research SSH hardening", "open my downloads folder"):
            self.assertFalse(self.fast(q), q)

    def test_current_info_and_deep_dives_stay_strong(self):
        self.assertFalse(self.fast("what is the latest version of nmap"))
        self.assertFalse(self.fast("explain in depth the full TLS handshake with every extension to learn it"))

    def test_manual_overrides(self):
        self.assertFalse(self.fast("use the big model: what is 2+2"))
        self.assertTrue(self.fast("quick: capital of France"))


class OfficeTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_word_cover_callouts_links_tables_footer(self):
        import docx
        md = ("# Guide\nWhat it is.\n\n## A\nText with [a link](https://example.com).\n\n"
              "> **Tip:** Press Esc.\n\n| Name | Size |\n|---|---|\n| a | 10 |\n| b | 2,000 |\n\n"
              "- [x] done\n- [ ] todo\n\n## B\n## C\n## D\n")
        p = os.path.join(self.d, "g.docx")
        office.make(p, md)
        doc = docx.Document(p)
        text = "\n".join(x.text for x in doc.paragraphs)
        self.assertIn("Guide", doc.paragraphs[0].text)
        self.assertIn("Contents", text)                                   # four sections: a contents list
        self.assertIn("Tip:", text)
        self.assertIn("☑", text)
        self.assertIn("example.com", doc.part.rels[[k for k, r in doc.part.rels.items() if r.is_external][0]].target_ref)
        self.assertEqual(doc.tables[0].rows[0].cells[0].text, "Name")
        footer = doc.sections[0].footer.paragraphs[0]._p.xml
        self.assertIn("NUMPAGES", footer)
        self.assertIn("Guide", office.read_docx(p))

    def test_deck_gets_an_agenda_and_skips_questions(self):
        from pptx import Presentation
        md = "# Deck\nSub\n" + "".join(f"## Slide {i}\n- point\n" for i in range(1, 6)) + "## Questions?\n"
        p = os.path.join(self.d, "d.pptx")
        self.assertTrue(office.make(p, md).startswith("8 slides"))
        texts = [" ".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame) for s in Presentation(p).slides]
        self.assertIn("Agenda", texts[1])
        self.assertNotIn("Questions", texts[1])

    def test_excel_totals_row_and_formats(self):
        import openpyxl
        md = "## Budget\n| Item | Qty | Price |\n|---|---|---|\n| RAM | 1 | 2,800 |\n| SSD | 2 | 3,500 |\nTotal: =SUM(C2:C3)\n"
        p = os.path.join(self.d, "b.xlsx")
        office.make(p, md)
        ws = openpyxl.load_workbook(p)["Budget"]
        self.assertEqual(ws["C4"].value, "=SUM(C2:C3)")
        self.assertEqual(ws["C4"].number_format, "#,##0")
        self.assertTrue(ws["A4"].font.bold)
        self.assertEqual(ws.freeze_panes, "A2")




class ContextSizingTest(unittest.TestCase):
    def test_small_chat_stays_small_big_prompt_grows(self):
        import jarvis as E
        self.assertEqual(E.fit_context([{"role": "user", "content": "what is today"}]), E.CONTEXT)
        big = E.fit_context([{"role": "system", "content": "x" * 48000}, {"role": "user", "content": "y" * 6000}])
        self.assertGreater(big, E.CONTEXT)
        self.assertLessEqual(big, E.CTX_CAP)
        self.assertEqual(big % 4096, 0)
        self.assertEqual(E.fit_context([{"role": "system", "content": "x" * 500000}]), E.CTX_CAP)


class ToolGatingTest(unittest.TestCase):
    """Speed: the prompt stays small by only shipping heavy tools when they're relevant."""
    class Ctx:
        def cwd(self):
            return "."
        lab = None
        mcp = None
        knowledge = None

        def online_ready(self):
            return True

        def plugin_list(self):
            return []

    def names(self, convo):
        from core import web
        web._ONLINE_CACHE[0] = 0                     # cold cache -> not known-offline
        return [s["function"]["name"] for s in agent.schemas(self.Ctx(), convo=convo)]

    def test_coding_turn_drops_heavy_tools(self):
        n = self.names("fix this python bug in app.py")
        for t in ("study_guide", "get_repo", "download_file"):
            self.assertNotIn(t, n)
        self.assertIn("test_code", n)               # core coding tools stay
        self.assertIn("write_file", n)

    def test_study_request_brings_the_study_tool(self):
        self.assertIn("study_guide", self.names("make me a study guide on subnetting"))

    def test_repo_request_brings_repo_and_download(self):
        n = self.names("clone the github repo")
        self.assertIn("get_repo", n)
        self.assertIn("download_file", n)

    def test_offline_drops_web_tools(self):
        import time
        from core import web
        web._ONLINE_CACHE[0] = time.time() + 30     # known offline
        web._ONLINE_CACHE[1] = False
        try:
            n = [s["function"]["name"] for s in agent.schemas(self.Ctx(), convo="fix this bug")]
            for t in ("web_search", "read_webpage", "research"):
                self.assertNotIn(t, n)
        finally:
            web._ONLINE_CACHE[0] = 0

    def test_online_cache_avoids_reprobing(self):
        from core import web
        calls = []
        real = web.online
        web.online = lambda **k: (calls.append(1), True)[1]
        try:
            web._ONLINE_CACHE[0] = 0
            self.assertTrue(web.online_cached())
            self.assertTrue(web.online_cached())    # second call served from cache
            self.assertEqual(len(calls), 1)
        finally:
            web.online = real
            web._ONLINE_CACHE[0] = 0


if __name__ == "__main__":
    unittest.main()
