"""
Talking to Jarvis.

Speech to text: faster-whisper (SYSTRAN, MIT), running on the processor so the graphics card
stays free for the AI model. Whisper understands Arabic, English and a mix of both. A short
mixed example is given as a hint, which helps it keep English tech words in English when you
switch languages mid-sentence.

Wake word "Hey Jarvis": openWakeWord (dscripka, Apache-2.0), which ships a pretrained
hey_jarvis model. It listens on the microphone all the time but only looks for that phrase,
on this laptop, and sends nothing anywhere.

Neither is installed by the normal setup. Run setup-voice.bat once (downloads listed there).
"""

import io
import os
import re
import subprocess

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")   # harmless Windows warning
import threading
import time
import wave

from .voice_backends import SherpaWake

HOTWORDS = "Jarvis جارفيس shosho"   # only the name Whisper mishears; tech words biased casual speech
# Whisper often hears the name as George, Jervis or Travis. Fix it after a greeting, or at the
# start when he's clearly talking to Jarvis ("George, open nmap"), not "George Orwell wrote...".
_NAMES = r"(george|jervis|jarvice|jarves|jarvas|javis|travis|charvis|jervais|garvis|harvis|jarvis's)"
AFTER_GREETING = re.compile(r"\b((?:hey|hi|hello|ok|okay|yo|thanks|thank you)[,!]?\s+)" + _NAMES + r"\b", re.I)
ADDRESSED = re.compile(r"^" + _NAMES + r"(?=\s*[,!?]|\s+(?:what|how|can|could|would|open|please|turn|tell|"
                       r"show|run|check|are|is|do|did|start|stop|search|find|give|play|read)\b)", re.I)


def fix_name(text):
    text = AFTER_GREETING.sub(lambda m: m.group(1) + "Jarvis", text or "")
    return ADDRESSED.sub("Jarvis", text)


# The prompt is the words Whisper "heard just before": it nudges spelling and the English+Arabic
# code-switching style, nothing more. It must stay NEUTRAL and everyday — any specific vocabulary
# here (a command, an app, a tool name) gets hallucinated into short or unclear speech, which is how
# a plain "انا تمام" once came back as "نزّل Wireshark". So: just the name and casual talk.
MIXED_HINT = "أهلاً يا جارفيس، أنا تمام الحمد لله. إزيك؟ Okay, let's talk now."
EN_HINT = "Hey Jarvis, how are you? I'm okay thanks. Let's talk now."
PROMPTS = {"en": EN_HINT, "ar": MIXED_HINT}
ECHOES = ("Hey Jarvis.", "Hey Jarvis", "Hey Jarvis,")
# What Whisper writes when it gets noise or a muffled sound instead of words (Ahmed's final test, 18 Dec:
# "What?" every time). Dropped only when Whisper itself was unsure, so a real short "What?" still works.
FILLERS = {"what", "what?", "you", "thank you", "thank you.", "thanks for watching", "thanks for watching!",
           "bye", "bye.", "okay", "okay.", "uh", "um", "hmm", "huh?", "so", ".", "..."}
SIZES = {"small": 480, "base": 145, "medium": 1500, "turbo": 1600, "large-v3-turbo": 1600}


PLAIN_SIZES = {"tiny", "tiny.en", "base", "base.en", "small", "small.en", "medium", "medium.en",
               "large-v1", "large-v2", "large-v3"}


def repo_folder(size):
    """Where huggingface keeps a model: models--<owner>--<name>."""
    known = {"turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
             "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "large": "Systran/faster-whisper-large-v3"}
    if size in known or size in PLAIN_SIZES:     # no need to load faster-whisper (about 1 s) just for a name
        return "models--" + known.get(size, f"Systran/faster-whisper-{size}").replace("/", "--")
    try:
        from faster_whisper.utils import _MODELS
        repo = _MODELS.get(size) or known.get(size, size)
    except Exception:  # noqa: BLE001 - older faster-whisper, or not installed yet
        repo = known.get(size, f"Systran/faster-whisper-{size}")
    if "/" not in repo:
        repo = f"Systran/faster-whisper-{size}"
    return "models--" + repo.replace("/", "--")


def resample(audio, rate, np):
    """To 16 kHz. Averaging over each step first keeps the high hiss of the microphone from
    folding down onto the voice (plain picking of samples does that and blurs the words)."""
    if rate == 16000:
        return audio
    ratio = rate / 16000.0
    if ratio > 1:
        k = int(round(ratio))
        if k > 1:
            kernel = np.ones(k, dtype=np.float32) / k
            audio = np.convolve(audio, kernel, mode="same").astype(np.float32)
    n = int(len(audio) / ratio)
    return np.interp(np.linspace(0, len(audio), n, endpoint=False), np.arange(len(audio)), audio).astype(np.float32)


def level(audio, np):
    """Very quiet recordings are brought up to a normal level (Whisper hears them better)."""
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if 0.003 < peak < 0.25:
        audio = audio * (0.5 / peak)
    return audio


def pcm_to_wav(pcm_int16_bytes, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm_int16_bytes)
    return buf.getvalue()


class STT:
    def __init__(self, model_dir, size="small", language=None, *, alternative=None, log=None, beam=5):
        self.model_dir, self.size, self.language = model_dir, size or "small", language or None
        # How many guesses Whisper weighs per word: 5 is the most careful, 1-2 answer sooner on the processor.
        self.beam = max(1, min(5, int(beam or 5)))
        self.alternative = alternative
        self.log = log or (lambda message: None)
        self.fallback_reason = ""
        self.wanted = self.size
        if not self.downloaded() and self.size != "small" and self.downloaded("small"):
            self.size = "small"              # the better model isn't downloaded yet: keep hearing with small
        self.model, self.state, self.error = None, "idle", None
        self.lock = threading.Lock()
        self.run_lock = threading.Lock()        # one transcription at a time (the mic and the wake word)

    @staticmethod
    def installed():
        # Checked without importing them: loading faster-whisper takes about a second, and the status page
        # asks this often. It is imported for real when the model loads.
        from importlib.util import find_spec
        try:
            return all(find_spec(name) is not None for name in ("faster_whisper", "numpy"))
        except (ImportError, ValueError):      # ValueError: a module blocked as None in sys.modules
            return False

    def downloaded(self, size=None):
        folder = os.path.join(self.model_dir, repo_folder(size or self.size))
        for root, _, files in os.walk(folder):
            if "model.bin" in files:
                return True
        return False

    def available(self):
        return bool(self.alternative and self.alternative.ready()) or self.installed()

    def status(self):
        alt_ready = bool(self.alternative and self.alternative.ready())
        return {"installed": self.available(), "downloaded": alt_ready or self.downloaded(),
                "state": "ready" if alt_ready else self.state,
                "backend": "whisper.cpp" if alt_ready and not self.fallback_reason else "faster-whisper",
                "fallback": self.fallback_reason, "error": self.error, "size": self.size,
                "wanted": self.wanted, "mb": SIZES.get(self.size)}

    def load(self):
        with self.lock:
            if self.model is not None:
                return self.model
            self.state, self.error = "loading", None
            try:
                from faster_whisper import WhisperModel
                os.makedirs(self.model_dir, exist_ok=True)
                # The graphics card stays free for the AI model; the processor has cores to spare.
                threads = max(4, min(12, (os.cpu_count() or 8) // 2))
                self.model = WhisperModel(self.size, device="cpu", compute_type="int8",
                                          cpu_threads=threads, download_root=self.model_dir,
                                          local_files_only=self.alternative is not None or self.downloaded())   # no internet once downloaded
                self._warm_up()
                self.state = "ready"
            except Exception as exc:  # noqa: BLE001
                self.state, self.error = "error", f"{type(exc).__name__}: {exc}"
                raise
            return self.model

    def _warm_up(self):
        """The first transcription after loading is slow (the processor code gets set up then). Do it
        now, on a second of silence, so the first real "Hey Jarvis" is as fast as the rest."""
        try:
            import numpy as np
            segments, _ = self.model.transcribe(np.zeros(16000, dtype=np.float32), language="en", beam_size=1,
                                                vad_filter=False, without_timestamps=True,
                                                condition_on_previous_text=False)
            list(segments)
        except Exception:  # noqa: BLE001 - warming up is only a speed-up
            pass

    def load_in_background(self):
        if self.alternative and self.alternative.ready():
            return
        threading.Thread(target=lambda: self._safe_load(), daemon=True).start()

    def _safe_load(self):
        try:
            self.load()
        except Exception:  # noqa: BLE001 - state already holds the error
            pass

    def _pass(self, model, audio, language, prompt, beam=None):
        beam = max(1, min(5, int(beam or self.beam)))
        segments, info = model.transcribe(
            audio, language=language, beam_size=beam, best_of=beam, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 600, "speech_pad_ms": 300},
            initial_prompt=prompt, hotwords=HOTWORDS, without_timestamps=True,
            condition_on_previous_text=False, no_speech_threshold=0.6)
        segments = list(segments)
        self.last_doubt = max((max(getattr(s, "no_speech_prob", 0.0) or 0.0,
                                   -(getattr(s, "avg_logprob", 0.0) or 0.0) / 2) for s in segments), default=1.0)
        return " ".join(s.text.strip() for s in segments).strip(), info

    @staticmethod
    def pick_language(model, audio):
        """He talks to Jarvis in English, Arabic, or both. On a short accented sentence Whisper can
        guess Urdu, Persian or Dutch and then writes nonsense, so it chooses between English and
        Arabic only. Then the hint that fits that language is used for the real listening."""
        try:
            _, _, probs = model.detect_language(audio=audio)
        except Exception:  # noqa: BLE001 - older faster-whisper: let transcribe() guess on its own
            return None
        p = dict(probs or [])
        return "ar" if p.get("ar", 0) > p.get("en", 0) else "en"

    def transcribe(self, wav_bytes, *, beam=None, language_hint=None):
        """beam: overrides Whisper's care for this one recording (the Talk view uses 1, the quickest).
        language_hint: the language of the last turn in a conversation. Using it skips the separate
        language check, which costs a second full pass of the model on the processor; if the result
        sounds doubtful the language is checked properly after all (he switched language)."""
        import numpy as np
        started = time.time()
        with wave.open(io.BytesIO(wav_bytes)) as w:
            if w.getsampwidth() != 2:
                raise ValueError("Expected 16-bit audio.")
            rate, channels = w.getframerate(), w.getnchannels()
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        if channels > 1:
            pcm = pcm.reshape(-1, channels).mean(axis=1)
        raw = resample(pcm.astype(np.float32) / 32768.0, rate, np)
        peak = float(np.max(np.abs(raw))) if len(raw) else 0.0
        rms = float(np.sqrt(np.mean(raw ** 2))) if len(raw) else 0.0
        audio = level(raw, np)
        self.last_doubt = 0.0
        if len(audio) < 16000 * 0.3:
            return {"text": "", "language": None}
        lang = self.language
        text = None
        if self.alternative:
            with self.run_lock:
                try:
                    normalized = (np.clip(audio, -1, 0.999969) * 32768).astype("<i2").tobytes()
                    text = self.alternative.text(pcm_to_wav(normalized), lang)
                    self.fallback_reason = ""
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    reason = f"whisper.cpp unavailable ({type(exc).__name__}), using Faster-Whisper"
                    if self.fallback_reason != reason:
                        self.log(reason)
                    self.fallback_reason = reason
        if text is None:
            model = self.load()
            with self.run_lock:
                hinted = not lang and language_hint in ("en", "ar")
                lang = lang or (language_hint if hinted else self.pick_language(model, audio))
                more = {"beam": beam} if beam else {}           # dictation keeps the call it always made
                text, info = self._pass(model, audio, lang, PROMPTS.get(lang, EN_HINT) if lang else "Hey Jarvis. " + EN_HINT,
                                        **more)
                if hinted and (self.last_doubt > 0.45 or not text):
                    checked = self.pick_language(model, audio)
                    if checked and checked != lang:          # he switched language: listen again in the right one
                        lang = checked
                        text, info = self._pass(model, audio, lang, PROMPTS.get(lang, EN_HINT), **more)
                lang = lang or info.language
        text = fix_name(text)
        for hint in (MIXED_HINT, EN_HINT):
            if hint.strip() in text:          # an echo of the hint, not what he said
                text = ""
        if text.strip() in ECHOES:
            text = ""
        dropped = text.strip().casefold() in FILLERS and (self.last_doubt > 0.4 or peak < 0.05)
        # No words are logged: only how loud the recording was, so a wrong or muted microphone shows up.
        self.log(f"MIC    {len(raw) / 16000:.1f} s, peak {peak:.3f}, rms {rms:.4f}, {len(text.split())} words, "
                 f"understood in {time.time() - started:.1f} s"
                 + (f", dropped a likely mishearing (doubt {self.last_doubt:.2f})" if dropped else ""))
        if dropped:
            return {"text": "", "language": lang, "quiet": peak < 0.05}
        return {"text": text, "language": lang}


class WakeWord:
    """Listens for "Hey Jarvis" and calls on_wake(). Runs in its own thread."""

    def __init__(self, on_wake, threshold=0.5, on_heard=None, *, sherpa_folder=None, log=None, end_quiet=1.2):
        """on_wake() when the phrase is heard; on_heard(pcm16k) with what he said right after it."""
        self.on_wake, self.threshold, self.on_heard = on_wake, threshold, on_heard
        self.end_quiet = end_quiet_seconds(end_quiet)   # seconds of quiet that mean he has finished
        self.thread, self.running, self.error = None, False, None
        self.sherpa_folder = sherpa_folder
        self.log = log or (lambda message: None)
        self.active_backend = "openwakeword"
        self.fallback_reason = ""

    @staticmethod
    def installed():
        try:
            import openwakeword  # noqa: F401
            import sounddevice  # noqa: F401
            return True
        except ImportError:
            return False

    def start(self):
        if self.running:
            return
        self.running, self.error = True, None
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def available(self):
        if self.sherpa_folder:
            from importlib.util import find_spec
            if find_spec("sherpa_onnx") is not None and find_spec("sounddevice") is not None:
                return True
        return self.installed()

    def _detector(self):
        self.fallback_reason = ""
        if self.sherpa_folder:
            try:
                model = SherpaWake(self.sherpa_folder, self.threshold)
                self.active_backend = "sherpa-onnx"
                return model
            except (ImportError, OSError, ValueError, RuntimeError, AssertionError) as exc:
                self.fallback_reason = f"sherpa-onnx unavailable ({type(exc).__name__}), using openWakeWord"
                self.log(self.fallback_reason)
        self.active_backend = "openwakeword"
        from openwakeword.model import Model
        try:
            return Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        except Exception:
            if self.sherpa_folder:
                raise  # the optional local backend must not trigger a model download
            import openwakeword.utils
            openwakeword.utils.download_models(["hey_jarvis_v0.1"])
            return Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")

    def _loop(self):
        try:
            import numpy as np
            import sounddevice as sd
            model = self._detector()
            last, recent = 0.0, []
            with sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1280) as stream:
                while self.running:
                    frame, _ = stream.read(1280)
                    frame = np.squeeze(frame)
                    recent = (recent + [rms(frame, np)])[-60:]          # about 5 seconds of room noise
                    scores = model.predict(frame)
                    if max(scores.values() or [0]) >= self.threshold and time.time() - last > 2.5:
                        model.reset()
                        if self.on_heard is None:
                            last = time.time()
                            self.on_wake()
                            continue
                        self.on_wake()
                        # Keep listening on the SAME stream: nothing he says right after "Hey Jarvis"
                        # is lost while a window opens a microphone of its own.
                        pcm = record_until_quiet(stream, np, noise_floor(recent), lambda: self.running,
                                                 end_quiet=self.end_quiet)
                        last = time.time()
                        self.on_heard(pcm)
                        for _ in range(3):                              # forget the tail of his sentence
                            model.predict(np.zeros(1280, dtype=np.int16))
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
        finally:
            self.running = False


def rms(frame, np):
    x = frame.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(x * x)) + 1e-9)


def end_quiet_seconds(value, default=1.2):
    """The pause that ends a spoken request, kept between 0.5 s (cuts him off mid-thought) and 3 s."""
    try:
        return max(0.5, min(3.0, float(value)))
    except (TypeError, ValueError):
        return default


def talk_idle_seconds(value, default=120):
    """How long the Talk to Jarvis view keeps listening with nobody talking before it closes
    itself, kept between 15 s and 30 minutes so the microphone is never left open for good."""
    try:
        return max(15, min(1800, int(float(value))))
    except (TypeError, ValueError):
        return default


_TALK_FILLER = {"jarvis", "hey", "ok", "okay", "please", "now", "thanks", "thank", "you", "so",
                "جارفيس", "يا", "شكرا", "خلاص"}
_TALK_END = {
    "stop", "stop listening", "bye", "goodbye", "good bye", "bye bye", "bye for now", "thats all",
    "thats it", "that is all", "that will be all", "thatll be all", "never mind", "nevermind",
    "end conversation", "end the conversation", "were done", "im done", "we are done", "i am done",
    "close", "see you", "see you later", "talk later", "talk to you later",
    "boy", "by", "buy", "bai", "bye boy", "by by", "buy buy",          # how Whisper often writes a quick "bye"
    "باي", "مع السلامه",
    "كفايه", "بس كده", "توقف",
    "اقفل", "سلام",
    "كده", "بس",                      # "خلاص كده" / "خلاص بس" (خلاص itself is a filler word)
}


def talk_end_seconds(value, default=1.3):
    """The pause that ends what he says in the Talk to Jarvis view. Longer than dictation's, because in a
    conversation people stop to think mid-sentence (0.8 s cut him off at "I want to know if...")."""
    try:
        return max(0.6, min(3.0, float(value)))
    except (TypeError, ValueError):
        return default


_TRAILING = re.compile(r"(?i)(?:\.\.\.|…|\b(?:if|and|or|but|so|because|the|a|an|to|of|for|with|about|that|"
                       r"which|when|whether|is|are|my|your|than|like|in|on|at|from|then)|\s(?:و|لو|عشان|ان|إن|"
                       r"بس|يعني|اللي|في|على|من))\s*[,-]?\s*$")


def sounds_unfinished(text):
    """True when a spoken turn stops mid-sentence ("I want to know if...", "what about the"), so the
    Talk view waits for the rest instead of answering half a question."""
    t = (text or "").strip()
    return bool(t) and bool(_TRAILING.search(t))


def ends_conversation(text):
    """True when a spoken turn only says goodbye ("stop", "bye", "that's all", "خلاص",
    "مع السلامة"), so the Talk to Jarvis view closes. A longer request that starts with
    one of these words ("stop the server") is a request, not a goodbye."""
    t = (text or "").lower().replace("\u2019", "'").replace("'", "")
    t = t.replace("\u0629", "\u0647").replace("\u0623", "\u0627").replace("\u0625", "\u0627")
    words = re.findall(r"[a-z]+|[\u0600-\u06ff]+", t)
    if not words:
        return False
    if words and words[0] in ("\u0648", "and"):
        words = words[1:]
    rest = [w for w in words if w not in _TALK_FILLER]
    if not rest:                                  # only "okay thanks" / "خلاص شكرا": a goodbye
        return any(w in ("thanks", "thank", "\u0634\u0643\u0631\u0627", "\u062e\u0644\u0627\u0635") for w in words) and len(words) <= 4
    return " ".join(rest) in _TALK_END


def noise_floor(levels):
    if not levels:
        return 0.004
    s = sorted(levels)
    return s[len(s) // 5]                       # the quiet 20 %: the room, not his voice


def record_until_quiet(stream, np, floor, keep_going, frame=1280, rate=16000,
                       end_quiet=1.2, no_speech=5.0, longest=30.0):
    """Reads the microphone until he stops talking. Speech is anything clearly above the room's
    own noise, so a quiet voice in a quiet room still counts and a fan doesn't keep it open."""
    loud_at = max(0.008, floor * 3.0)
    parts, heard, quiet, t = [], False, 0.0, 0.0
    step = frame / rate
    while keep_going() and t < longest:
        data, _ = stream.read(frame)
        data = np.squeeze(data)
        parts.append(data.astype(np.int16).tobytes())
        t += step
        if rms(data, np) > loud_at:
            heard, quiet = True, 0.0
        else:
            quiet += step
        if (heard and quiet >= end_quiet) or (not heard and t >= no_speech):
            break
    return b"".join(parts) if heard else b""
