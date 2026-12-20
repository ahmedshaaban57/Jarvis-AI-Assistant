"""Optional local speech backends. The existing engines remain the defaults."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


DEFAULT_CLI = r"C:\Tools\whisper.cpp\whisper-cli.exe"
DEFAULT_MODEL = r"C:\Tools\whisper.cpp\models\ggml-base.bin"


class WhisperCpp:
    def __init__(self, executable=DEFAULT_CLI, model=DEFAULT_MODEL):
        self.executable = Path(executable).expanduser().absolute()
        self.model = Path(model).expanduser().absolute()

    def ready(self):
        return self.executable.suffix.lower() == ".exe" and self.executable.is_file() and self.model.is_file()

    def text(self, wav, language=None, runner=subprocess.run):
        if not self.ready():
            raise FileNotFoundError("whisper.cpp needs a local executable and model")
        with TemporaryDirectory(prefix="jarvis-stt-") as tmp:
            source = Path(tmp) / "input.wav"
            output = Path(tmp) / "text"
            source.write_bytes(wav)
            cmd = [str(self.executable), "-m", str(self.model), "-f", str(source), "-l", language or "auto",
                   "-ng", "-nt", "-otxt", "-of", str(output)]
            runner(cmd, capture_output=True, check=True, timeout=120,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return output.with_suffix(".txt").read_text(encoding="utf-8-sig").strip()


class SherpaWake:
    def __init__(self, folder, threshold):
        from sherpa_onnx import KeywordSpotter

        root = Path(folder)
        parts = {}
        for name in ("encoder", "decoder", "joiner"):
            choices = sorted(p for p in root.glob(f"{name}*.onnx") if p.is_file())
            if len(choices) != 1:
                raise FileNotFoundError(f"Expected one {name} model in models/sherpa-kws")
            parts[name] = os.fspath(choices[0])
        tokens, keywords = root / "tokens.txt", root / "keywords.txt"
        if not tokens.is_file() or not keywords.is_file():
            raise FileNotFoundError("sherpa-onnx needs tokens.txt and keywords.txt")
        self.spotter = KeywordSpotter(tokens=str(tokens), keywords_file=str(keywords),
                                      keywords_threshold=threshold, **parts)
        self.stream = self.spotter.create_stream()

    def predict(self, frame):
        self.stream.accept_waveform(16000, frame.astype("float32") / 32768)
        detected = False
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            if self.spotter.get_result(self.stream):
                detected = True
                break
        return {"keyword": float(detected)}

    def reset(self):
        self.spotter.reset_stream(self.stream)
