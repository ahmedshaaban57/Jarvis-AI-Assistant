"""
Reading answers aloud.

Two engines, both offline:
  piper   small and fast (the default). Voices like en_GB-alan-medium. A bit robotic.
  kokoro  much more natural (Kokoro-82M, Apache-2.0, through kokoro-onnx, MIT). British male
          voices bm_george, bm_fable, bm_lewis, bm_daniel. One-time download of about 130 MB.

Each engine is loaded once and kept in memory, so every sentence takes a fraction of a second
instead of starting a new program. If Kokoro fails for any reason, Piper takes over.
"""

import io
import os
import re
import subprocess
import sys
import threading
import urllib.request
import wave

KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.int8.onnx", "voices-v1.0.bin")     # 92 MB + 28 MB
KOKORO_VOICES = {
    "bm_george": "British male, deep and calm. Closest to Jarvis.",
    "bm_fable": "British male, lighter and friendly.",
    "bm_lewis": "British male, deeper and slower.",
    "bm_daniel": "British male, plain.",
    "bf_emma": "British female, warm.",
    "bf_isabella": "British female, bright.",
    "am_michael": "American male.",
    "af_heart": "American female, the most natural Kokoro voice.",
}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# A Kokoro voice, or a blend like "bm_george:60+bm_lewis:40" (weights in percent).
KOKORO_SPEC = re.compile(r"^[ab][fm]_[a-z]+(:\d{1,3})?(\+[ab][fm]_[a-z]+(:\d{1,3})?){0,3}$")


_RTL = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿֐-׿]+")
_RTL_CHAR = re.compile(r"[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿֐-׿]")
ARABIC_VOICE = "ar_JO-kareem-medium"     # old Piper Arabic voice (robotic Jordanian) — fallback only
ARABIC_EDGE_VOICE = "ar-EG-ShakirNeural"  # Microsoft Egyptian male voice (online, natural)


def _edge_mp3(text, voice, speed=1.0):
    """MP3 bytes from Microsoft's online neural voice via edge-tts (free, no key). Runs its own
    event loop, so it's safe to call from a normal thread."""
    import asyncio
    import edge_tts
    if speed > 1:
        rate = f"+{int(round((speed - 1) * 100))}%"
    elif speed < 1:
        rate = f"-{int(round((1 - speed) * 100))}%"
    else:
        rate = "+0%"

    async def go():
        buf = bytearray()
        async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                buf.extend(chunk["data"])
        return bytes(buf)

    return asyncio.run(go())


def _split_runs(text):
    """Break text into consecutive (is_arabic, run) pieces, so each can be spoken by its own voice."""
    runs, cur, buf = [], None, []
    for ch in text:
        ar = bool(_RTL_CHAR.match(ch))
        if cur is None:
            cur = ar
        if ar != cur:
            runs.append((cur, "".join(buf)))
            buf, cur = [], ar
        buf.append(ch)
    if buf:
        runs.append((cur, "".join(buf)))
    return runs


def _wav_samples(wav_bytes):
    import numpy as np
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        rate = w.getframerate()
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype=np.int16), rate


def _resample(s, src, dst):
    if src == dst or len(s) == 0:
        return s
    import numpy as np
    n = max(1, int(round(len(s) * dst / src)))
    x = np.linspace(0, len(s), num=n, endpoint=False)
    return np.interp(x, np.arange(len(s)), s).astype("int16")


def _wav_int16(samples, rate):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return buf.getvalue()


def english_only(text):
    """The Piper and Kokoro voices are English; handed Arabic they spell each letter by its Unicode
    name ('Arabic letter alef, Arabic letter seen...'). Drop Arabic/Hebrew runs so the voice reads
    the English and simply skips the rest, instead of that. Gaps left behind are tidied up."""
    text = _RTL.sub(" ", text or "")
    text = re.sub(r"[,;]\s*(?=[,;.!?])", "", text)       # a separator left hanging before another
    text = re.sub(r"([:(\[—–-])\s*,\s*", r"\1 ", text)   # a comma orphaned right after a colon/dash/bracket
    text = re.sub(r"\s+([,.;:!?)\]])", r"\1", text)      # space left before punctuation
    text = re.sub(r"([(\[])\s+", r"\1", text)            # ...and after an opening bracket
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip(" -—–·:,;")


def is_kokoro(spec):
    return bool(KOKORO_SPEC.match(spec or ""))


def _wav(samples, rate):
    import numpy as np
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


class TTS:
    def __init__(self, voices_dir, engine="piper", piper_voice="en_US-lessac-medium",
                 kokoro_voice="bm_george", speed=1.0, log=print):
        self.voices_dir = voices_dir
        self.engine, self.piper_voice, self.kokoro_voice = engine, piper_voice, kokoro_voice
        self.speed = float(speed or 1.0)
        self.log = log
        self.lock = threading.Lock()
        self._piper = self._kokoro = self._arabic = None
        self._piper_failed = self._kokoro_failed = self._arabic_failed = False
        self.arabic_edge_voice = ARABIC_EDGE_VOICE
        self._edge_off = False          # set once if edge-tts isn't installed, so we stop retrying
        self._win_ar_off = False        # set once if Windows has no Arabic voice

    # ---- what's available ----------------------------------------------------------------
    @property
    def kokoro_dir(self):
        return os.path.join(self.voices_dir, "kokoro")

    def kokoro_files_ok(self):
        return all(os.path.isfile(os.path.join(self.kokoro_dir, f)) for f in KOKORO_FILES)

    @staticmethod
    def kokoro_installed():
        try:
            import kokoro_onnx  # noqa: F401
            return True
        except ImportError:
            return False

    def piper_ok(self):
        return bool(self.piper_name())

    def piper_name(self):
        """The configured Piper voice, or another installed English Piper voice when that one is missing.
        Before this, a missing configured voice showed 'No voice installed' even with a voice on disk."""
        if os.path.isfile(os.path.join(self.voices_dir, self.piper_voice + ".onnx")):
            return self.piper_voice
        try:
            names = sorted(f[:-5] for f in os.listdir(self.voices_dir) if f.endswith(".onnx"))
        except OSError:
            return ""
        return next((n for n in names if n != ARABIC_VOICE and not n.startswith("ar_")), "")

    def arabic_ok(self):
        return os.path.isfile(os.path.join(self.voices_dir, ARABIC_VOICE + ".onnx"))

    def available(self):
        if self.engine == "kokoro" and self.kokoro_files_ok():
            return True
        return self.piper_ok()

    def describe(self):
        if self.engine == "kokoro" and self.kokoro_files_ok():
            return f"Kokoro {self.kokoro_voice}"
        return f"Piper {self.piper_name() or self.piper_voice}"

    def configure(self, engine=None, piper_voice=None, kokoro_voice=None, speed=None):
        with self.lock:
            if engine:
                self.engine = engine
            if piper_voice and piper_voice != self.piper_voice:
                self.piper_voice, self._piper, self._piper_failed = piper_voice, None, False
            if kokoro_voice:
                self.kokoro_voice = kokoro_voice
            if speed:
                self.speed = float(speed)
            if engine == "kokoro":
                self._kokoro_failed = False

    # ---- loading --------------------------------------------------------------------------
    def _load_piper(self):
        if self._piper is None and not self._piper_failed and self.piper_ok():
            try:
                from piper import PiperVoice
                self._piper = PiperVoice.load(os.path.join(self.voices_dir, self.piper_name() + ".onnx"))
            except Exception as exc:  # noqa: BLE001
                self._piper_failed = True
                self.log(f"VOICE  Piper couldn't stay loaded, using the slower way: {exc}")
        return self._piper

    def _load_arabic(self):
        if self._arabic is None and not self._arabic_failed and self.arabic_ok():
            try:
                from piper import PiperVoice
                self._arabic = PiperVoice.load(os.path.join(self.voices_dir, ARABIC_VOICE + ".onnx"))
            except Exception as exc:  # noqa: BLE001
                self._arabic_failed = True
                self.log(f"VOICE  Arabic voice couldn't load: {exc}")
        return self._arabic

    def _load_kokoro(self):
        if self._kokoro is None and not self._kokoro_failed and self.kokoro_files_ok():
            try:
                from kokoro_onnx import Kokoro
                self._kokoro = Kokoro(*[os.path.join(self.kokoro_dir, f) for f in KOKORO_FILES])
            except Exception as exc:  # noqa: BLE001
                self._kokoro_failed = True
                self.log(f"VOICE  Kokoro failed to load, using Piper: {exc}")
        return self._kokoro

    def warm(self):
        with self.lock:
            if self.engine == "kokoro":
                self._load_kokoro()
            else:
                self._load_piper()

    # ---- speaking -------------------------------------------------------------------------
    def _style(self, k, spec):
        """A voice name as-is, or a blend of several voices mixed by weight."""
        if "+" not in spec and ":" not in spec:
            return spec
        import numpy as np
        parts = [(p.split(":")[0], float(p.split(":")[1]) if ":" in p else 1.0) for p in spec.split("+")]
        total = sum(w for _, w in parts) or 1.0
        return np.sum([k.get_voice_style(n) * (w / total) for n, w in parts], axis=0).astype(np.float32)

    def _piper_wav(self, voice_obj, text):
        from piper import SynthesisConfig
        cfg = SynthesisConfig(length_scale=1.0 / self.speed) if abs(self.speed - 1.0) > 0.01 else None
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice_obj.synthesize_wav(text, w, syn_config=cfg)
        return buf.getvalue()

    def _speak_arabic(self, text):
        """A reply with Arabic in it: read the whole thing in an Egyptian voice — Microsoft's online
        voice first (natural), the offline Windows voice when there's no internet. None if neither is
        available, so the caller falls back to reading just the English part aloud."""
        out = self._edge_wav(text)
        if out is not None:
            return out
        # 30 Dec: the offline Piper Arabic voice was installed but never used, so with no internet (or when
        # the online voice returned no audio, as it did in a live check) an Arabic reply was read English-only.
        voice = self._load_arabic()
        if voice is not None:
            try:
                return self._piper_wav(voice, text)
            except Exception as exc:  # noqa: BLE001
                self.log(f"VOICE  offline Arabic voice failed: {exc}")
        return self._windows_arabic_wav(text)

    def _edge_wav(self, text):
        """Online Egyptian voice (edge-tts) decoded to WAV. None if offline or not installed."""
        if self._edge_off:
            return None
        try:
            import edge_tts  # noqa: F401
            import miniaudio
        except Exception:
            self._edge_off = True
            self.log("VOICE  online Arabic voice needs 'edge-tts' and 'miniaudio' (run setup-arabic-voice.bat)")
            return None
        try:
            import numpy as np
            mp3 = None
            for attempt in range(2):          # edge occasionally returns no audio on a cold token; retry once
                mp3 = _edge_mp3(text, self.arabic_edge_voice, self.speed)
                if mp3:
                    break
            if not mp3:
                return None
            dec = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16,
                                   nchannels=1, sample_rate=24000)
            samples = np.frombuffer(bytes(dec.samples), dtype=np.int16)
            return _wav_int16(samples, dec.sample_rate) if len(samples) else None
        except Exception as exc:  # noqa: BLE001
            self.log(f"VOICE  online Arabic voice failed ({exc}); trying the offline voices")
            return None

    def _windows_arabic_wav(self, text):
        """Offline fallback: a Windows-installed Arabic voice through System.Speech. None if there
        isn't one (then the user installs the Arabic speech pack in Windows Settings)."""
        if os.name != "nt" or self._win_ar_off:
            return None
        import tempfile
        import shutil
        d = tempfile.mkdtemp()
        inp, outp = os.path.join(d, "in.txt"), os.path.join(d, "out.wav")
        # Hand the Arabic over in a UTF-8 file, not through stdin (Windows' console encoding mangles it).
        with open(inp, "w", encoding="utf-8") as f:
            f.write(text)
        rate = max(-10, min(10, int(round((self.speed - 1) * 10))))
        ps = ("Add-Type -AssemblyName System.Speech; "
              f"$t=[IO.File]::ReadAllText('{inp}',[Text.Encoding]::UTF8); "
              "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$v=$s.GetInstalledVoices()|?{$_.Enabled -and $_.VoiceInfo.Culture.Name -like 'ar*'}|"
              "select -First 1; if(-not $v){exit 2}; $s.SelectVoice($v.VoiceInfo.Name); "
              f"$s.Rate={rate}; $s.SetOutputToWaveFile('{outp}'); $s.Speak($t); $s.Dispose();")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=45, creationflags=NO_WINDOW)
            if r.returncode == 2:
                self._win_ar_off = True
                self.log("VOICE  no Arabic voice in Windows — install the Arabic speech pack for offline")
                return None
            if r.returncode != 0 or not os.path.isfile(outp) or not os.path.getsize(outp):
                if r.stderr:
                    self.log(f"VOICE  Windows Arabic voice: {r.stderr.strip()[:160]}")
                return None
            with open(outp, "rb") as f:
                return f.read()
        except Exception as exc:  # noqa: BLE001
            self.log(f"VOICE  Windows Arabic voice failed: {exc}")
            return None
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def speak(self, text, voice=None):
        """WAV bytes for text, or None. voice overrides the chosen Kokoro voice for this sentence."""
        raw = " ".join((text or "").split())
        # A reply with Arabic in it: read it in a real Egyptian voice (online, else offline Windows).
        # If neither is available, strip the Arabic so the English voice never spells it out.
        if _RTL.search(raw):
            try:
                out = self._speak_arabic(raw)
            except Exception as exc:  # noqa: BLE001
                out = None
                self.log(f"VOICE  Arabic synth failed, English only: {exc}")
            if out is not None:
                return out
        text = english_only(raw)
        if not re.search(r"[A-Za-z0-9]", text):   # nothing the English voices can actually say
            return None
        if voice and not is_kokoro(voice):
            voice = None
        with self.lock:
            if (self.engine == "kokoro" or voice) and self.kokoro_files_ok():
                k = self._load_kokoro()
                if k is not None:
                    spec = voice or self.kokoro_voice
                    try:
                        lang = "en-gb" if spec[:1] == "b" else "en-us"
                        samples, rate = k.create(text, voice=self._style(k, spec), speed=self.speed, lang=lang)
                        return _wav(samples, rate)
                    except Exception as exc:  # noqa: BLE001
                        self.log(f"VOICE  Kokoro error, using Piper for this sentence: {exc}")
            p = self._load_piper()
            if p is not None:
                try:
                    from piper import SynthesisConfig
                    cfg = SynthesisConfig(length_scale=1.0 / self.speed) if abs(self.speed - 1.0) > 0.01 else None
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as w:
                        p.synthesize_wav(text, w, syn_config=cfg)
                    return buf.getvalue()
                except Exception as exc:  # noqa: BLE001
                    self.log(f"VOICE  Piper error, using the slower way: {exc}")
        return self._piper_subprocess(text)

    def _piper_subprocess(self, text):
        if not self.piper_ok():
            return None
        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        try:
            r = subprocess.run([sys.executable, "-m", "piper", "-m", self.piper_name() or self.piper_voice, "--data-dir",
                                self.voices_dir, "-f", tmp.name, "--", text], capture_output=True,
                               timeout=60, creationflags=NO_WINDOW)
            if r.returncode != 0:
                return None
            with open(tmp.name, "rb") as f:
                return f.read()
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass


def download_kokoro(dest_dir):
    """Downloads Kokoro's model and voices (about 120 MB) if they aren't there yet."""
    os.makedirs(dest_dir, exist_ok=True)
    for name in KOKORO_FILES:
        path = os.path.join(dest_dir, name)
        if os.path.isfile(path):
            continue
        part = path + ".part"
        req = urllib.request.Request(KOKORO_URL + name, headers={"User-Agent": "jarvis-studio"})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(part, path)
