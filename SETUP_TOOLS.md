# Setup list: optional tools that aren't installed yet

Nothing here is installed or downloaded by Jarvis. Each line is for you to run when you want that feature.
Sizes come from PyPI's own file list or the official release pages (checked 18 Dec 2026). Where only the
package itself was checked, the size of its dependencies is not included, and the line says so.

Every feature these tools power is **off by default** in Settings > Optional features.

| Tool | What it does in Jarvis | Command (PowerShell) | Download size |
|---|---|---|---|
| Docling + its models | Reads lecture PDFs and slides with layout and tables | See [SETUP_DOCLING.md](SETUP_DOCLING.md) and run `SETUP_DOCLING.bat` | The docling package is small, but it pulls in large dependencies (PyTorch and OCR models). Measure before installing: `pip download docling -d %TEMP%\docling-size` and check the folder size. **Could exceed 200 MB if PyTorch isn't already in that venv.** |
| sherpa-onnx | Alternative offline wake word ("Hey Jarvis") | `& C:\AI\JarvisStudio3\jarvis\venv\Scripts\python.exe -m pip install sherpa-onnx` | about 3 MB (sherpa_onnx 2.0.4 wheel), plus a keyword model you choose |
| whisper.cpp | Alternative offline speech to text | Download the Windows release zip from https://github.com/ggml-org/whisper.cpp/releases and a ggml model | sizes not checked; check the release page and the model page (huggingface.co/ggerganov/whisper.cpp) before downloading |
| Semgrep CE | Developer code check (not used by Jarvis at runtime) | `pip install semgrep` (in a separate venv) | about 59 MB (semgrep 1.190.0 Windows wheel) |
| Magika in the daily copy | File type checks for lectures and Rya fallback | `& C:\AI\JarvisStudio3\jarvis\venv\Scripts\python.exe -m pip install magika==1.0.3` | about 3 MB wheel plus onnxruntime (already installed in the daily venv) |
| Piper voices for French, German, Spanish, Russian | Read Teacher Mode language lessons aloud | Pick a voice on https://huggingface.co/rhasspy/piper-voices and save the `.onnx` and `.onnx.json` into `voices\` | about 60 MB each (the three medium voices already in voices\ are 60.3 MB each) |
| GitHub CLI (gh) | GitHub screen | Already installed (gh 2.106.0, signed in). For a new laptop: `winget install --id GitHub.cli`, then `gh auth login` | recent Windows installers are about 14-18 MB |
| Gemma 4 E4B | Optional model per job | Already installed (`gemma4:e4b`, 6.6 GB in `ollama list`). For a new laptop: `ollama pull gemma4:e4b` | **6.6 GB on this laptop**; ollama.com lists 9.6 GB for its default gemma4 build |
| garak | Model safety scan | Ran on 30 Dec (1,295 of 1,295 prompts resisted), then removed to free space. To run it again: [GARAK_SETUP.md](GARAK_SETUP.md) | about 1.6 GB |

## Already installed and wired in (checked on this laptop)

osquery 5.24.1 (`C:\Program Files\osquery`), gitleaks 8.30.1, OSV-Scanner, ruff, bandit, pyright, pip-audit,
Hypothesis, Magika (work venv), pyzotero, Pipecat, Pydantic AI, CAMeL Tools, faster-whisper, piper-tts,
Kokoro and openWakeWord (daily venv), the jarvis_fast Rust wheel (daily venv), Rust and maturin, uv.
