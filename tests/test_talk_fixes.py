"""Talk to Jarvis fixes after Ahmed's first try (20 Dec): quicker listening, waiting for the rest of a
half sentence, a tolerant "bye", the weather, what he asked last, repeated facts answered at once, fresh
wording and no study push, and a spoken lead-in while a tool runs."""
import datetime
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import jarvis as E  # noqa: E402
from core import quickfacts, voice_in, weather  # noqa: E402

HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


class UnfinishedAndGoodbyeTest(unittest.TestCase):
    def test_half_sentences_wait_for_the_rest(self):
        for text in ["I want to know if...", "I want to know if", "what about the", "tell me…", "عاوز اعرف لو"]:
            self.assertTrue(voice_in.sounds_unfinished(text), text)
        for text in ["What is the capital of France?", "tell me about cats", "", "open my notes"]:
            self.assertFalse(voice_in.sounds_unfinished(text), text)

    def test_a_quick_bye_misheard_still_ends(self):
        for text in ["Okay boy", "okay bye", "bye bye", "OK, by."]:
            self.assertTrue(voice_in.ends_conversation(text), text)
        self.assertFalse(voice_in.ends_conversation("buy me a new laptop"))

    def test_talk_pause_is_longer_than_dictation_and_kept_safe(self):
        self.assertEqual(voice_in.talk_end_seconds(None), 1.3)
        self.assertEqual(voice_in.talk_end_seconds(0.2), 0.6)
        self.assertEqual(voice_in.talk_end_seconds(9), 3.0)
        self.assertEqual(voice_in.talk_end_seconds(1.5), 1.5)


def wav_of(seconds=1.0):
    pcm = (np.sin(np.arange(int(16000 * seconds)) / 8) * 8000).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    return buf.getvalue()


class FakeWhisper:
    def __init__(self, doubt=-0.2, text="what is the capital of Spain"):
        self.detected, self.calls, self.doubt, self.text = 0, [], doubt, text

    def detect_language(self, audio=None):
        self.detected += 1
        return "ar", 0.9, [("ar", 0.9), ("en", 0.1)]

    def transcribe(self, audio, language=None, beam_size=5, **kw):
        self.calls.append((language, beam_size))
        seg = type("S", (), {"text": self.text, "no_speech_prob": 0.0, "avg_logprob": self.doubt})()
        return [seg], type("I", (), {"language": language})()


@unittest.skipIf(np is None, "numpy not installed")
class QuickerListeningTest(unittest.TestCase):
    def stt(self, model):
        s = voice_in.STT(tempfile.mkdtemp(), "small", beam=3)
        s.model = model
        return s

    def test_talk_uses_beam_one_and_skips_the_language_check(self):
        model = FakeWhisper()
        out = self.stt(model).transcribe(wav_of(), beam=1, language_hint="en")
        self.assertEqual(model.detected, 0)                 # one pass of the model, not two
        self.assertEqual(model.calls, [("en", 1)])
        self.assertEqual(out["language"], "en")

    def test_a_doubtful_result_checks_the_language_after_all(self):
        model = FakeWhisper(doubt=-2.0)                      # he switched to Arabic
        self.stt(model).transcribe(wav_of(), beam=1, language_hint="en")
        self.assertEqual(model.detected, 1)
        self.assertEqual(model.calls, [("en", 1), ("ar", 1)])

    def test_dictation_is_unchanged(self):
        model = FakeWhisper()
        self.stt(model).transcribe(wav_of())
        self.assertEqual(model.detected, 1)
        self.assertEqual(model.calls, [("ar", 3)])


class WeatherTest(unittest.TestCase):
    TODAY = datetime.date(2026, 12, 21)        # a Monday

    def test_what_counts_as_a_weather_question(self):
        for text in ["what's the weather tomorrow", "Why you can't tell me the weather tomorrow?",
                     "will it rain on Friday in London?", "الجو عامل ايه بكره", "gaw bokra eh"]:
            self.assertTrue(weather.requested(text), text)
        for text in ["whether I should go", "write a weather app in python", "open the weather.json file"]:
            self.assertFalse(weather.requested(text), text)

    def test_place_and_day(self):
        self.assertEqual(weather.place_in("weather tomorrow", "Cairo"), "Cairo")
        self.assertEqual(weather.place_in("weather in Alexandria today", "Cairo"), "Alexandria")
        self.assertEqual(weather.place_in("will it rain on Friday in London?", "Cairo"), "London")
        self.assertEqual(weather.day_in("weather tomorrow", self.TODAY), 1)
        self.assertEqual(weather.day_in("the day after tomorrow", self.TODAY), 2)
        self.assertEqual(weather.day_in("rain on Friday?", self.TODAY), 4)
        self.assertEqual(weather.day_in("الجو بكره", self.TODAY), 1)
        self.assertEqual(weather.day_in("weather now", self.TODAY), 0)

    def fake(self, url, timeout):
        self.urls.append(url)
        if "geocoding" in url:
            return {"results": [{"latitude": 30.06, "longitude": 31.25, "name": "Cairo"}]}
        return {"current": {"temperature_2m": 18.4, "weather_code": 1, "wind_speed_10m": 9},
                "daily": {"time": ["d0", "d1"], "weather_code": [1, 61], "temperature_2m_max": [22.2, 20.6],
                          "temperature_2m_min": [12.1, 13.5], "precipitation_probability_max": [0, 70]}}

    def test_answers_from_open_meteo(self):
        self.urls = []
        weather._cache.clear()
        with mock.patch.object(weather, "_get", self.fake):
            now = weather.answer("what's the weather", "Cairo", now=self.TODAY)
            tomorrow = weather.answer("will it rain tomorrow?", "Cairo", now=self.TODAY)
        self.assertEqual(now, "Right now in Cairo it's 18°C with mostly clear. Today goes from 12 to 22°C.")
        self.assertEqual(tomorrow, "Tomorrow in Cairo: light rain, 14 to 21°C, 70% chance of rain.")
        self.assertTrue(all(u.startswith("https://") and "open-meteo.com" in u for u in self.urls))
        self.assertEqual(sum("geocoding" in u for u in self.urls), 1)      # the place is looked up once

    def test_not_a_weather_question_is_left_to_the_model(self):
        self.assertEqual(weather.answer("what is the capital of Spain"), "")


class QuickFactsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = str(Path(self.dir) / "quick_facts.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_only_short_general_facts(self):
        for q in ["Hey Jarvis, what is the capital of Spain?", "who wrote Hamlet?", "how many legs does a spider have"]:
            self.assertTrue(quickfacts.cacheable(q), q)
        for q in ["what is my name", "what's the weather tomorrow", "how are you", "what time is it",
                  "explain TCP", "what is the latest Python version", "who is my next exam with"]:
            self.assertFalse(quickfacts.cacheable(q), q)
        self.assertTrue(quickfacts.usable("Madrid is the capital of Spain."))
        for a in ["Paris. Since your blockchain exam is on December 15, shall we study?", "I think it's Madrid",
                  "```code```", "x" * 300]:
            self.assertFalse(quickfacts.usable(a), a)

    def test_a_repeat_is_answered_from_the_store(self):
        qf = quickfacts.QuickFacts(self.path)
        self.assertIsNone(qf.get("what's the capital of Spain"))
        self.assertTrue(qf.put("What is the capital of Spain?", "Madrid is the capital of Spain."))
        self.assertTrue(qf.put("hey jarvis what's the capital of spain", "It's Madrid."))
        again = quickfacts.QuickFacts(self.path)               # kept on disk
        self.assertIn(again.get("what is the capital of Spain"), {"Madrid is the capital of Spain.", "It's Madrid."})
        self.assertIsNone(again.get("what is the capital of Zambia"))
        self.assertIsNone(again.get("what is the capital of Spain", now=again.items["what is capital of spain"]["at"]
                                    + quickfacts.TTL + 1))
        self.assertTrue(again.forget("capital of spain?") is False)
        self.assertTrue(again.forget("what's the capital of Spain"))

    def test_never_keeps_a_personal_or_study_answer(self):
        qf = quickfacts.QuickFacts(self.path)
        self.assertFalse(qf.put("what is my name", "Ahmed."))
        self.assertFalse(qf.put("what is the capital of France", "Paris. Shall we start on your CTI review?"))


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import server as SV
        cls.SV = SV

    def test_new_settings_have_defaults(self):
        d = self.SV.DEFAULTS
        self.assertEqual((d["talk_end_silence"], d["talk_whisper_beam"], d["home_city"]), (1.3, 1, "Cairo"))

    def test_last_question_comes_from_this_chat(self):
        SV = self.SV
        hist = [{"role": "user", "content": "what is the capital of Zambia?"},
                {"role": "assistant", "content": "Lusaka."}]
        with mock.patch.object(SV.Session, "history", hist, create=True) if hasattr(SV, "Session") else \
                mock.patch.dict(SV.S.__dict__, {"_history": hist}):
            self.assertEqual(SV.quick_answer("what was my last question?"),
                             "You asked: \u201cwhat is the capital of Zambia?\u201d")

    def test_weather_failure_is_said_plainly(self):
        with mock.patch.object(self.SV.weather, "answer", side_effect=OSError("offline")):
            self.assertIn("couldn't reach the weather service", self.SV.quick_answer("weather tomorrow"))

    def test_transcribe_in_talk_mode(self):
        SV, sent, seen = self.SV, {}, {}

        class FakeSTT:
            def available(self):
                return True

            def transcribe(self, audio, **kw):
                seen.update(kw)
                return {"text": "I want to know if...", "language": "en"}

        fake = type("H", (), {"_json": lambda self, d: sent.update(d)})()
        import base64
        with mock.patch.object(SV.S, "stt", FakeSTT()):
            SV.Handler.api_transcribe(fake, {"audio": base64.b64encode(b"\0" * 400).decode(), "talk": True,
                                             "lang": "en"})
        self.assertEqual(seen, {"beam": 1, "language_hint": "en"})
        self.assertTrue(sent["unfinished"])
        self.assertFalse(sent["ends"])

    def test_prompt_asks_for_fresh_words_and_no_study_push(self):
        self.assertNotIn("Running smoothly", E.SYSTEM_PROMPT)
        self.assertIn("never treat a date that has already passed as coming up", E.SYSTEM_PROMPT)
        self.assertIn("don't add study plans, exams or reminders", self.SV.SPOKEN_NOTE)


class WindowTest(unittest.TestCase):
    def test_wiring(self):
        self.assertIn("if(talk.on && req.spoken) talkToolLead(ev.v.name);", HTML)
        self.assertIn("st.status.talk_end_silence || 1.3", HTML)
        self.assertIn("talk:true, lang:talk.lang", HTML)
        self.assertIn('id="talkTime"', HTML)

    @unittest.skipIf(not shutil.which("node"), "node not installed")
    def test_half_sentence_and_lead_in_in_node(self):
        start = HTML.index("// ---------------------------------------------------------------- Talk to Jarvis (20 Dec)")
        block = HTML[start:HTML.index("function showHelp(){", start)]
        harness = r"""
const sent = [], logs = [], els = {};
const $ = id => els[id] || (els[id] = {textContent:"", hidden:true});
const st = {busy:false, voice:true, status:{voice:true, talk_end_silence:0.5, talk_idle_seconds:120}};
const spoken = [];
const voice = {gen:0, playing:false, active(){ return this.playing; }, stop(){}, enqueue(t){ talkSaid(t); spoken.push(t); }};
const mic = {on:false}, input = {value:""};
function grow(){} function toast(){}
function submit(){ sent.push(input.value); }
function wavB64(c){ return "x"; }
const replies = [{text:"I want to know if...", unfinished:true, language:"en"}, {text:"the shop is open", language:"en"}];
const asked = [];
async function apiJSON(url, body){ if(url === "/api/log"){ logs.push(body.text); return {}; } asked.push(body.lang); return replies.shift(); }
const document = {documentElement:{dataset:{}}, addEventListener(){}};
function cancelAnimationFrame(){}
""" + block + r"""
(async () => {
  talk.on = true; talk.ctx = {sampleRate:16000}; talkListen();
  const frame = v => ({inputBuffer:{getChannelData:() => new Float32Array(2048).fill(v)}});
  const say = async () => { for(let i = 0; i < 12; i++) talkFrame(frame(0.001)); for(let i = 0; i < 6; i++) talkFrame(frame(0.3));
                            for(let i = 0; i < 6; i++) talkFrame(frame(0.001)); await new Promise(r => setTimeout(r, 20)); };
  await say();
  const afterFirst = {sent:sent.length, pending:talk.pending, state:talk.state};
  await say();
  talkToolLead("mcp__google_calendar__list_events"); talkToolLead("web_search");
  talkReplyDone(false);
  console.log(JSON.stringify({afterFirst, sent, asked, spoken, time:$("talkTime").textContent, logs}));
  clearInterval(talk.wait);
})();
"""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.js"
            f.write_text(harness, encoding="utf-8")
            r = subprocess.run([shutil.which("node"), str(f)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["afterFirst"], {"sent": 0, "pending": "I want to know if", "state": "listening"})
        self.assertEqual(out["sent"], ["I want to know if the shop is open"])
        self.assertEqual(out["asked"], [None, "en"])                  # the second turn reuses the language
        self.assertEqual(out["spoken"], ["Let me check your calendar."])  # one lead-in, said while the tool runs
        self.assertTrue(out["time"].startswith("Understood "))
        self.assertTrue(out["logs"])


if __name__ == "__main__":
    unittest.main()
