import importlib.util
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless

from core import voice_in
from core.voice_backends import SherpaWake, WhisperCpp


class VoiceBackendTests(TestCase):
    def test_whisper_cli_reads_only_local_paths_and_its_text_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli, model = root / "whisper-cli.exe", root / "ggml-base.bin"
            cli.touch()
            model.touch()
            backend = WhisperCpp(cli, model)

            def run(argv, **opts):
                self.assertEqual(argv[:3], [str(cli), "-m", str(model)])
                self.assertIn("-ng", argv)
                self.assertEqual(Path(argv[argv.index("-f") + 1]).read_bytes(), b"fixture audio")
                Path(argv[-1]).with_suffix(".txt").write_text("fixture transcript\n", encoding="utf-8")
                self.assertTrue(opts["check"])

            self.assertEqual(backend.text(b"fixture audio", runner=run), "fixture transcript")

    def test_sherpa_loads_local_models_and_resets_online_stream(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp:
            for name in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt", "keywords.txt"):
                (Path(tmp) / name).touch()
            native = mock.Mock()
            native.is_ready.return_value = True
            native.get_result.return_value = "hey jarvis"
            factory = mock.Mock(return_value=native)
            with mock.patch.dict("sys.modules", {"sherpa_onnx": SimpleNamespace(KeywordSpotter=factory)}):
                detector = SherpaWake(tmp, .4)
            self.assertEqual(detector.predict(np.zeros(1280, dtype="int16")), {"keyword": 1.0})
            detector.reset()
            native.reset_stream.assert_called_once_with(detector.stream)
            self.assertEqual(factory.call_args.kwargs["keywords_threshold"], .4)

    def test_missing_sherpa_uses_existing_backend(self):
        events = []
        wake = voice_in.WakeWord(lambda: None, sherpa_folder="fixtures", log=events.append)
        old = mock.Mock()
        with mock.patch.object(voice_in, "SherpaWake", side_effect=ImportError), mock.patch.dict(
                "sys.modules", {"openwakeword.model": SimpleNamespace(Model=old)}):
            self.assertIs(wake._detector(), old.return_value)
        self.assertEqual(wake.active_backend, "openwakeword")
        self.assertIn("sherpa-onnx unavailable", events[0])

    @skipUnless(importlib.util.find_spec("faster_whisper"), "Faster-Whisper is absent")
    def test_installed_silero_asset_loads(self):
        from faster_whisper.vad import get_vad_model

        self.assertIsNotNone(get_vad_model())

    @skipUnless(importlib.util.find_spec("kokoro_onnx"), "Kokoro is absent")
    def test_installed_kokoro_imports(self):
        from kokoro_onnx import Kokoro

        self.assertTrue(callable(Kokoro))

    def test_optional_local_timing(self):
        cpp = WhisperCpp()
        if not cpp.ready() or not voice_in.STT.installed():
            self.skipTest("Both local speech engines and their models are needed")
        from jarvis import HERE
        faster = voice_in.STT(str(Path(HERE) / "models" / "whisper"), language="en")
        if not faster.downloaded():
            self.skipTest("No local Faster-Whisper model")
        fixture = voice_in.pcm_to_wav(b"\0\0" * (16000 * 5))
        faster.load()
        start = time.perf_counter()
        cpp.text(fixture, "en")
        cpp_seconds = time.perf_counter() - start
        start = time.perf_counter()
        faster.transcribe(fixture)
        print(f"Five-second synthetic WAV: whisper.cpp {cpp_seconds:.3f}s, Faster-Whisper "
              f"{time.perf_counter() - start:.3f}s")
