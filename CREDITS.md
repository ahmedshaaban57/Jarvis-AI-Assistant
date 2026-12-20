# Credits

Jarvis Studio is its own code. It was built by studying the strongest open-source assistants
and rebuilding their best ideas, in one Python codebase that runs offline on a laptop.
This file lists every project it learned from, its licence, and exactly what was taken.

**No source code was copied from any project below.** Where a *format* or *design* was
adopted, the Jarvis code that implements it was written new.

## Projects that shaped the features

| Project | Language | Licence | What Jarvis took | How |
|---|---|---|---|---|
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research) | Python | MIT | Small bounded memory files that go into every prompt (USER / NOTES); the learning loop where the agent saves procedures as skills; full-text search of past sessions | Design, new code (`core/memory.py`, `core/skills.py`, `core/history.py`) |
| [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) (Stanford) | Python | Apache-2.0 | Local-first, cloud only when needed; skills in the open [agentskills.io](https://agentskills.io) format | Format compatibility (`skills/`) |
| [aider](https://github.com/Aider-AI/aider) | Python | Apache-2.0 | The SEARCH/REPLACE edit format, which small models follow far more reliably than whole-file rewrites | Format adopted; matching and applying code is new (`core/coder.py`) |
| [thefuck](https://github.com/nvbn/thefuck) | Python | MIT | Rule-based correction of failed commands | Design; every rule written new for PowerShell, nmap, pip, git, winget, Ollama (`core/fixer.py`) |
| [PentestGPT](https://github.com/GreyDGL/PentestGPT) (USENIX Security 2024) | Python | MIT | Tracking an engagement's state and planning the next steps from it | Design (`core/lab.py`, `/lab next`) |
| [Open Interpreter](https://github.com/openinterpreter/open-interpreter), [OpenHands](https://github.com/All-Hands-AI/OpenHands), [Goose](https://github.com/block/goose) | Rust / TS / Python | Apache-2.0 / MIT / Apache-2.0 | The tool-use loop: the model runs commands, reads and edits files, then answers | Design; approvals and scope guard are Jarvis's own (`core/agent.py`) |
| [GLaDOS](https://github.com/dnhkng/GLaDOS) | Python | MIT | A fully local voice loop; speaking stops when you start talking | Design (mic in `ui/index.html`) |
| [isair/jarvis](https://github.com/isair/jarvis) | Python | Non-commercial, share-alike (custom) | The idea of a private local voice assistant with memory and MCP tools | Ideas only. No code used: its licence would force this project to be non-commercial too |
| [Khoj](https://github.com/khoj-ai/khoj), [AnythingLLM](https://github.com/Mintplex-Labs/anything-llm) | Python / JS | AGPL-3.0 / MIT | Chat with your own documents, with citations | Ideas only; Jarvis uses SQLite full-text search (`core/knowledge.py`) |
| [Perplexica](https://github.com/ItzCrazyKns/Perplexica), [Open WebUI](https://github.com/open-webui/open-webui) | TS / Svelte+Python | MIT / Open WebUI License | Search, read pages, answer with sources; chat history sidebar | Ideas only (`core/web.py`, history in the window) |
| [Leon](https://github.com/leon-ai/leon) | TS / Python | MIT | One file per skill/command | The `plugins/` folder |
| [Model Context Protocol](https://modelcontextprotocol.io) | spec | open standard | Plugging in external tool servers | New client (`core/mcp.py`) |

Looked at and deliberately not used: [vierisid/jarvis](https://github.com/vierisid/jarvis)
(source-available licence) and [Priler/jarvis](https://github.com/Priler/jarvis) (CC BY-NC-SA).

## Software Jarvis runs on (installed separately, not included in this repository)

| Dependency | Licence | Note |
|---|---|---|
| [Ollama](https://github.com/ollama/ollama) | MIT | Runs the AI model. Check your model's own licence on its Ollama page. |
| [piper-tts](https://github.com/OHF-Voice/piper1-gpl) | GPL-3.0 | Reads answers aloud. Jarvis imports it in the same Python process (`core/tts.py`) when it is installed; its code isn't included in this repository. See the licence note in FINAL_REVIEW.md before publishing. |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | MIT | Speech to text. Whisper models are MIT. |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) via [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Apache-2.0 / MIT | The natural-sounding voices (`/voice george`). Downloaded on your laptop when chosen; it uses espeak-ng (GPL-3.0) for pronunciation, installed as a separate library. |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Apache-2.0 | "Hey Jarvis". Its **pretrained models are CC BY-NC-SA 4.0**: fine for personal use, not for selling. They are downloaded on your own laptop, not stored in this repository. |
| pypdf, python-docx, Pillow, numpy, sounddevice | BSD-3 / MIT / MIT-CMU / BSD-3 / MIT | File reading, images, audio |
| [PyO3](https://github.com/PyO3/pyo3) | MIT / Apache-2.0 | Optional stable-ABI binding for the pure Arabic keyword scorer. |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/blob/master/LICENSE) | Apache-2.0 | Optional local keyword spotting. Check the terms of the specific model you select. |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp/blob/master/README.md) | MIT | Optional Windows speech-to-text executable. |
| [CAMeL Tools](https://github.com/CAMeL-Lab/camel_tools/blob/master/LICENSE) | MIT | Optional Arabic text normalization. Jarvis uses the normalization and diacritic utilities. |
| [Pyzotero](https://github.com/urschrei/pyzotero/blob/main/LICENSE.md) | BlueOak-1.0.0 | Read-only queries to the Zotero app on this computer. |
| [Magika](https://github.com/google/magika/blob/main/LICENSE) | Apache-2.0 | Local file type checks for lectures and the optional Rya fallback. |
| [Pipecat](https://github.com/pipecat-ai/pipecat) | BSD-2-Clause | Standalone synthetic voice pipeline study. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai/blob/main/LICENSE) | MIT | Standalone typed lecture tool study. |
| [Hypothesis](https://github.com/HypothesisWorks/hypothesis/blob/master/LICENSE.txt) | MPL-2.0 | Optional property-based tests. |
| [Docling](https://github.com/docling-project/docling) | MIT | Optional lecture reader for PDFs and slides (`core/lecture_docling.py`). Its models are downloaded separately (see SETUP_DOCLING.md). |
| [garak](https://github.com/NVIDIA/garak) | Apache-2.0 | Optional model safety scan, in its own venv (GARAK_SETUP.md). Not imported by Jarvis. |
| [osquery](https://github.com/osquery/osquery) | Apache-2.0 / GPL-2.0 | Optional fixed read-only system questions (`core/security_local.py`). |
| [Gemma 4](https://ollama.com/library/gemma4) | Apache-2.0 | Optional model, selectable per job in Settings > Models per job. Not stored in this repository. |
| [GitHub CLI (gh)](https://github.com/cli/cli) | MIT | Optional GitHub screen (`core/github_tools.py`). Jarvis never stores the login; gh keeps it in Windows Credential Manager. |
| [ruff](https://github.com/astral-sh/ruff), [bandit](https://github.com/PyCQA/bandit), [pyright](https://github.com/microsoft/pyright), [pip-audit](https://github.com/pypa/pip-audit) | MIT / Apache-2.0 / MIT / Apache-2.0 | Code checks run by the developer. Not used at runtime. |
| [OSV-Scanner](https://github.com/google/osv-scanner), [gitleaks](https://github.com/gitleaks/gitleaks), [Semgrep CE](https://github.com/semgrep/semgrep) | Apache-2.0 / MIT / LGPL-2.1 | Dependency and secret checks. Jarvis runs gitleaks before a GitHub push when it is installed. |

## Optional account helpers

| Service | Use and terms |
|---|---|
| GitHub (through gh) | Off by default. Lists your repos and plans pushes, issues, PRs, comments and draft releases; each runs only after your Approve. Never merges, force-pushes, deletes or changes visibility. [GitHub terms](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service) |
| LinkedIn | Off by default. Drafts text and builds Add to profile links; you paste and save. No sign-in or auto-fill: the [User Agreement](https://www.linkedin.com/legal/user-agreement) section 8.2 bans bots and automated access. Optional posting uses the self-serve Share on LinkedIn permission (w_member_social) with one Approve per post. |

## Optional data services

| Service | Use and terms |
|---|---|
| abuse.ch ThreatFox, URLhaus and MalwareBazaar | Community access is subject to fair use. Commercial usage may require a subscription. Jarvis looks up typed indicators or hashes using the user's account key. [abuse.ch terms](https://abuse.ch/terms-of-use/) |
| AlienVault OTX | The end-user agreement offers free non-commercial access. Jarvis reads indicator reports. [LevelBlue OTX agreement](https://www.levelblue.com/legal/otx-eula-terms) |
| VirusTotal | The public API has quota and commercial and business-workflow restrictions. Jarvis reads existing reports. [Public and Premium API terms](https://docs.virustotal.com/reference/public-vs-premium-api) |
| Shodan InternetDB | Free for non-commercial use. Commercial use requires an enterprise license. Jarvis checks whether the service has observed the public IP. [InternetDB terms and FAQ](https://internetdb.shodan.io/) |
| OpenAlex | OpenAlex data is CC0. The API has usage budgets and separate service terms. Open-access PDF links are supplied by the catalog and the PDFs have their own terms. [OpenAlex data and API terms](https://help.openalex.org/access/pricing/) |
| Semantic Scholar | AI2's API agreement limits ordinary use to specified non-commercial purposes. It sets attribution requirements for public displays and directs other users to request expanded permission. Jarvis reads bibliographic metadata and provider-supplied PDF links. [Semantic Scholar API license](https://api.semanticscholar.org/license/) |
