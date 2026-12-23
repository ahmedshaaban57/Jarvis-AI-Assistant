"""Talk to Jarvis (20 Dec): a separate back-and-forth voice view. "Hey Jarvis" stays one request at a time;
the Talk view listens again by itself after each spoken answer, ignores the microphone while Jarvis thinks
or speaks, and closes on "bye", Esc, End or a long quiet."""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import voice_in  # noqa: E402

HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")


def talk_block():
    start = HTML.index("// ---------------------------------------------------------------- Talk to Jarvis (20 Dec)")
    end = HTML.index("function showHelp(){", start)
    return HTML[start:end]


class GoodbyeTest(unittest.TestCase):
    def test_goodbyes_end_the_conversation(self):
        for text in ["Stop.", "Bye!", "Goodbye, Jarvis", "OK, that's all, thanks", "That’s it", "never mind",
                     "Thank you", "okay thanks bye", "خلاص", "خلاص شكرا", "مع السلامة", "باي يا جارفيس", "كفاية"]:
            self.assertTrue(voice_in.ends_conversation(text), text)

    def test_requests_keep_the_conversation_going(self):
        for text in ["stop the server", "what time is it", "thanks, can you open my notes", "ok",
                     "bye bye birdie is a musical, tell me about it", "", None, "اقفل الملف ده", "شغل الموسيقى"]:
            self.assertFalse(voice_in.ends_conversation(text), text)

    def test_idle_time_is_kept_in_a_safe_range(self):
        self.assertEqual(voice_in.talk_idle_seconds(120), 120)
        self.assertEqual(voice_in.talk_idle_seconds(1), 15)
        self.assertEqual(voice_in.talk_idle_seconds(99999), 1800)
        self.assertEqual(voice_in.talk_idle_seconds("bad"), 120)
        self.assertEqual(voice_in.talk_idle_seconds(None), 120)


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server as SV
        cls.SV = SV

    def test_setting_has_a_default(self):
        self.assertEqual(self.SV.DEFAULTS["talk_idle_seconds"], 120)

    def test_spoken_turns_ask_for_short_answers(self):
        SV = self.SV
        t = SV.Turn("c", None, [])
        old = getattr(SV._TL, "turn", None)
        try:
            SV._TL.turn = t
            self.assertNotIn(SV.SPOKEN_NOTE, SV.volatile_note())
            t.spoken = True
            self.assertIn(SV.SPOKEN_NOTE, SV.volatile_note())
        finally:
            SV._TL.turn = old
        self.assertNotIn(SV.SPOKEN_NOTE, SV.system_prompt(tools=True, volatile=False))   # cached prefix unchanged

    def transcribe(self, body, text):
        SV, sent = self.SV, {}

        class FakeSTT:
            def available(self):
                return True

            def transcribe(self, audio, **kw):
                return {"text": text, "language": "en"}

        fake = type("H", (), {"_json": lambda self, d: sent.update(d)})()
        with mock.patch.object(SV.S, "stt", FakeSTT()):
            SV.Handler.api_transcribe(fake, body)
        return sent

    def test_transcribe_marks_a_goodbye_only_for_the_talk_view(self):
        audio = base64.b64encode(b"\0" * 400).decode()
        self.assertTrue(self.transcribe({"audio": audio, "talk": True}, "bye")["ends"])
        self.assertFalse(self.transcribe({"audio": audio, "talk": True}, "what's the weather")["ends"])
        self.assertNotIn("ends", self.transcribe({"audio": audio}, "bye"))    # dictation and Hey Jarvis unchanged


class WindowTest(unittest.TestCase):
    def test_talk_is_its_own_button_beside_the_microphone(self):
        self.assertIn('id="btnTalk"', HTML)
        self.assertIn('id="talkView" hidden', HTML)
        self.assertLess(HTML.index('id="btnMic"'), HTML.index('id="btnTalk"'))
        self.assertIn('$("btnTalk").onclick', HTML)

    def test_hey_jarvis_stays_one_request(self):
        # the wake word's events are ignored only while the Talk view is open
        self.assertIn('if(talk.on && (ev.t === "listening" || ev.t === "heard" || ev.t === "wake")) return;', HTML)
        self.assertIn('else if(ev.t === "heard" && st.wake) wakeHeard(ev);', HTML)

    def test_answers_are_spoken_in_talk_mode_and_listening_resumes(self):
        self.assertIn("if(!label && (!(st.voice || talk.on) || !st.status.voice)) return;", HTML)
        self.assertIn("if(talk.on) req.spoken = true;", HTML)
        self.assertIn("if(talk.on && req.spoken) talkReplyDone(stopped || errored);", HTML)

    def test_rings_follow_the_theme_colour(self):
        block = talk_block()
        self.assertIn('getPropertyValue("--accent")', block)
        self.assertIn("talkDraw", block)

    def test_shortcuts_do_not_clash(self):
        self.assertIn("if(e.ctrlKey && !e.shiftKey && e.code === \"Space\")", HTML)
        self.assertIn("e.ctrlKey && e.shiftKey && e.code === \"Space\"", talk_block())

    @unittest.skipIf(not shutil.which("node"), "node not installed")
    def test_listening_loop_in_node(self):
        """Run the view's code with a fake page: speech while Jarvis speaks is dropped (no self-hearing),
        speech while listening is sent once he pauses, and a spoken answer's end starts listening again."""
        harness = r"""
const sent = [], toasts = [], els = {};
const $ = id => els[id] || (els[id] = {textContent:"", hidden:true, onclick:null});
const st = {busy:false, voice:true, status:{voice:true, voice_end_silence:0.5, talk_end_silence:0.5, talk_idle_seconds:120}};
const voice = {gen:0, q:[], playing:false, active(){ return this.playing; }, stop(){ this.gen++; this.playing = false; }};
const mic = {on:false};
const input = {value:""};
function grow(){}
function toast(t){ toasts.push(t); }
function submit(){ sent.push(input.value); st.busy = true; }
function wavB64(chunks){ return "x".repeat(chunks.length); }
let reply = {text:"what time is it"};
async function apiJSON(url, body){ sent.push(url + (body.talk ? ":talk" : "")); return reply; }
const document = {documentElement:{dataset:{}}, addEventListener(){}};
function cancelAnimationFrame(){}
""" + talk_block() + r"""
(async () => {
  talk.on = true; talk.ctx = {sampleRate:16000}; talkListen();
  const frame = v => ({inputBuffer:{getChannelData:() => new Float32Array(2048).fill(v)}});
  for(let i = 0; i < 20; i++) talkFrame(frame(0.001));        // a quiet room
  talkSet("speaking");
  const before = talk.chunks.length;
  for(let i = 0; i < 20; i++) talkFrame(frame(0.3));          // Jarvis's own voice in the room
  const heardWhileSpeaking = talk.chunks.length - before + (talk.heard ? 1 : 0);
  talkListen();
  for(let i = 0; i < 20; i++) talkFrame(frame(0.001));
  for(let i = 0; i < 6; i++) talkFrame(frame(0.3));           // he talks
  for(let i = 0; i < 6; i++) talkFrame(frame(0.001));         // and pauses
  await new Promise(r => setTimeout(r, 20));
  const stateAfterSend = talk.state;
  st.busy = false; talkSaid("It's ten past three."); voice.playing = true;
  talkReplyDone(false);
  await new Promise(r => setTimeout(r, 200));
  const stillSpeaking = talk.state;
  voice.playing = false;
  await new Promise(r => setTimeout(r, 500));
  reply = {text:"bye", ends:true};
  talk.ctx = {sampleRate:16000, close(){}}; talk.node = {disconnect(){}}; talk.stream = {getTracks:() => []};
  for(let i = 0; i < 6; i++) talkFrame(frame(0.3));
  for(let i = 0; i < 6; i++) talkFrame(frame(0.001));
  await new Promise(r => setTimeout(r, 20));
  console.log(JSON.stringify({heardWhileSpeaking, stateAfterSend, stillSpeaking, sent, on:talk.on,
                              said:$("talkSay").textContent, toasts}));
  clearInterval(talk.wait);
})();
"""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "talk_test.js"
            f.write_text(harness, encoding="utf-8")
            r = subprocess.run([shutil.which("node"), str(f)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["heardWhileSpeaking"], 0)                 # never hears himself
        self.assertEqual(out["stateAfterSend"], "thinking")
        self.assertEqual(out["stillSpeaking"], "speaking")             # waits for the voice to finish
        self.assertEqual(out["sent"][:2], ["/api/transcribe:talk", "what time is it"])
        self.assertEqual(out["sent"].count("/api/transcribe:talk"), 2)   # listened again by itself
        self.assertFalse(out["on"])                                    # "bye" closed the view
        self.assertIn("Conversation ended.", out["toasts"])


if __name__ == "__main__":
    unittest.main()
