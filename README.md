# Jarvis Studio

A private AI assistant that lives on your Windows laptop. It answers questions, fixes errors,
reads screenshots and documents, writes and edits code, runs commands after you approve them,
searches the web and your own course files, remembers you, and talks, mostly **offline**.

Built by Ahmed Shaaban ([@ahmedshaaban57](https://github.com/ahmedshaaban57)), a cybersecurity
student, by combining the best ideas of the leading open-source assistants into one small
Python codebase. See [CREDITS.md](CREDITS.md) for exactly what came from where.

## What it does

| | Feature | Works offline |
|---|---|---|
| 💬 | Chat with a local model through Ollama (default: a Qwen 3.5 9B model called `shosho`) | yes |
| 🛠️ | **Agent mode**: it runs commands, reads/writes/edits files, and searches, in a loop, until it can answer. Anything that changes your laptop waits for your approval | yes |
| 🩹 | **Offline error fixer**: 30+ rules turn a failed command into a ready fix instantly, no model needed (nmap, PowerShell, pip, git, winget, Ollama, WSL, ports...) | yes |
| ✏️ | **Code edits with a diff**: `/edit file.py what to change`; nothing changes until you press Apply, and a backup is kept | yes |
| 📚 | **Knowledge base**: add your course folders; it searches PDFs, Word files, notes and code and cites the file and page | yes |
| 🧠 | **Memory**: a short notebook about you and its own notes, in every conversation, editable in the window | yes |
| 📈 | **Learns from its mistakes**: when a command fails and a later one works, it saves a one-line lesson and follows it from then on | yes |
| 🛡️ | **Guard**: deleting Windows, programs, its own AI model or Jarvis needs you to type *yes*, with the reason shown | yes |
| 💽 | **Reliable built-in checks**: disk report and plugins as tools, so the model measures instead of guessing commands | yes |
| 🎓 | **Skills**: step-by-step procedures it loads when needed and writes itself as it learns (agentskills.io format) | yes |
| 🗂️ | **Chat history**: every chat saved; reopen old ones; it can search them ("what did we decide about...") | yes |
| 🔐 | **Lab notebook**: scope guard that warns before scanning anything outside your lab, nmap XML import, findings, report draft | yes |
| 🖼️ | Screenshots (Win+Shift+S, Ctrl+V) and drag-and-drop files; long documents are read in parts | yes |
| 🎙️ | Talk to it in Arabic, English or both (Whisper), or say **"Hey Jarvis"** | yes |
| 🔊 | Reads answers aloud: Piper (small) or Kokoro (natural, British voices: `/voice george`) | yes |
| 🌐 | Web search and page reading with sources | needs internet |
| ☁️ | Optional online model (Gemini or any OpenAI-compatible API) when you choose | needs internet |
| 🧩 | Plugins (one Python file each) and MCP servers (thousands of ready-made tool servers) | depends |
| 🧑‍🏫 | **Teacher Mode**: placement, a study plan, lessons, quizzes and `/cards` spaced review, from your own lecture files or without them; wrong answers go into the review deck | yes |
| 🙋 | **About you** (personal learning): preferences you confirm change how it answers; view, edit, forget or export them. Off by default | yes |
| 🐙 | **GitHub** through the official `gh` CLI: your repos, PRs, issues and unpushed work; drafts READMEs and PR text; each push, issue or PR waits for your Approve. Off by default | needs internet |
| 💼 | **LinkedIn help**: profile suggestions from your current profile, Add to profile links for certificates, post drafts. You paste and save; it never signs in for you. Off by default | yes (drafts) |
| 🛡️ | **Rya link**: explain a flagged file, check recent laptop logs, read a saved `.evtx` file. Off by default | yes |

## Screenshots

Real screenshots from 29 December 2026 (personal folder paths are blurred).

![The Jarvis window at the start of a new chat](how-to-use/images/01-welcome.jpg)

![Answers in English and Arabic, including an honest "I don't have that record"](how-to-use/images/02-answers.jpg)

![/sysinfo: the real readings and a verdict made by fixed rules](how-to-use/images/03-laptop-check.jpg)

![Every command waits for Run](how-to-use/images/04-approve-command.jpg)

## Guides

- [How to use Jarvis, from zero (English)](how-to-use/GUIDE-EN.md), also as [Word](how-to-use/GUIDE-EN.docx)
- [إزاي تستخدم جارفيس من الصفر (عربي مصري)](how-to-use/GUIDE-AR.md)، وكمان [Word](how-to-use/GUIDE-AR.docx)
- [جارفيس اتعمل إزاي: كتاب مذاكرة بـ 55 سؤال](how-we-make/STUDY-BOOK-AR.md)، وكمان [Word](how-we-make/STUDY-BOOK-AR.docx)
- [تبني جارفيس من الصفر خطوة بخطوة، مع شرح الكود](how-we-make/BUILD-FROM-ZERO-AR.md)، وكمان [Word](how-we-make/BUILD-FROM-ZERO-AR.docx)
- [تدريب الموديل على Kaggle: شغال إزاي وتستخدمه إزاي](how-we-make/TRAINING-AR.md)، وكمان [Word](how-we-make/TRAINING-AR.docx)
- [How Jarvis compares with other assistants](COMPETITORS.md)

## Models

`shosho` (built on qwen3.5:9b) for tools, coding and Arabic; `qwen3.5:4b` for quick answers and images.
Pick a different model per job in Settings > Models per job (for example `gemma4:e4b`). No model weights
are stored in this repository.

## Optional tools

See [SETUP_TOOLS.md](SETUP_TOOLS.md) for every optional tool, the command to install it and its size, and
[CREDITS.md](CREDITS.md) for licences.

## Install (Windows 11)

1. Install [Ollama](https://ollama.com) and a model (`ollama pull qwen3.5:9b`, or your own).
   If your model isn't called `shosho`, change `MODEL` at the top of `jarvis.py`.
2. Put this folder somewhere simple, like `C:\AI\jarvis`.
3. Double-click **setup.bat** (about 90 MB the first time). It installs Python too if it's
   missing, checks Ollama and your model, and saves a report in `setup-log.txt`.
4. Optional: **setup-voice.bat** to talk to it (about 630 MB, or 150 MB less without the
   wake word; asks before downloading).
5. Double-click **run.bat**. Leave the black window open; closing it closes Jarvis.
6. Optional online model: copy `cloud.example.json` to `cloud.json`, paste a free key from
   [aistudio.google.com](https://aistudio.google.com), set `"enabled": true`. Never send passwords,
   exam answers or work data to it; free tiers may use what you send.

Upgrading from Jarvis 2: copy everything over the old folder. Your `venv`, `voices`, `workspace`
and `cloud.json` stay as they are. The old `README.txt` and `gitignore.txt` can be deleted.

`run-terminal.bat` starts the older text-only version.

**Self-test:** `selftest.bat` runs about 20 real tests against your model (tools, memory, files,
edits, safety, voice in and out) and writes `selftest-report.md`. It uses throwaway copies of
your memory and chats and only approves read-only commands.

If anything goes wrong, the details are in `setup-log.txt` (setup) and `jarvis-log.txt`
(crashes, failed requests, and errors in the window).

## Using it

| Do this | How |
|---|---|
| Ask anything | Type, Enter. Shift+Enter for a new line |
| Fix an error | Paste it in, or `/fix`. After any failed command a **Quick fix** card appears instantly |
| Screenshot | Win+Shift+S, then Ctrl+V in the window |
| Read a file | Drag it anywhere onto the window |
| Run a command | Press **Run** on any command; you see it first |
| Change a code file | `/edit scan.py add a --verbose option` → review the diff → Apply |
| Search the web | `/search question`, or just ask; it searches when it needs to |
| Your course files | Sidebar → Knowledge → Add folder. Then ask about them |
| Teach it about you | `/remember I use Kali in VirtualBox`, or the Memory button |
| Talk | Mic button or Ctrl+Space. "Hands-free" sends when you stop talking |
| Lab / CTF | `/lab start box1 10.10.11.5`, drop an `nmap -oX` file, `/lab next`, `/lab report` |
| See everything | Type `/` for all commands, or `/help` |

## Safety design

- The server listens on `127.0.0.1` only (port 8780 by default), with a new secret key every launch, Host and
  Origin checks (blocks drive-by and DNS-rebinding attacks from websites). Phone access is off by default;
  when you turn it on it accepts Tailscale addresses only and asks for a passphrase.
- Every command, file write, file edit and MCP tool needs your approval in the window.
- Risky commands (deleting, system settings, disabling Defender, piping downloads into a shell)
  need you to type **yes**. Scans of public addresses outside your engagement scope need
  **authorized**. The server checks these words too, not only the window.
- It refuses to open secret files (SSH keys, browser data, `cloud.json`, `.env`) and memory
  refuses to store passwords or keys.
- Web pages can't reach your laptop or home network through the read-page tool.
- Plugins are trusted code: only add ones you've read.
- GitHub: hard blocks in code (no push to `main` or Rya's `cloud-dev`, no force-push, merge, delete or
  visibility change), a secret scan before every push, and one Approve per public action.
- See [SECURITY.md](SECURITY.md) to report a problem.

## Project layout

```
jarvis.py          engine + terminal version (model, files, screenshots, commands)
server.py          the window's backend: agent loop, approvals, all endpoints
ui/index.html      the window (no internet needed, no frameworks)
core/
  agent.py         tools and the tool-use loop
  llm.py           Ollama chat with tool calling, streamed
  fixer.py         offline error-to-fix rules
  coder.py         SEARCH/REPLACE edits, diffs, backups
  guard.py         protects Windows, programs, AI models and Jarvis from deletion
  sysreport.py     disk report measured in Python
  tts.py           reading aloud with Kokoro or Piper, kept loaded for speed
  knowledge.py     folder index and search (SQLite FTS5)
  history.py       saved chats and search
  memory.py        USER / NOTES memory
  skills.py        SKILL.md loader and writer
  web.py           search and page reading
  lab.py           scope guard, nmap parser, engagement notebook
  mcp.py           MCP client
  voice_in.py      Whisper speech-to-text and the Hey Jarvis wake word
plugins/           one file per extra /command
skills/            procedures in SKILL.md format
tests/             python -m unittest discover tests  (no model or internet needed)
config.json        settings;  mcp.json  MCP servers;  cloud.json  online model (keep private)
```

## Honest limits

- A 9B model on a laptop is not a frontier model. It is good at everyday fixes, explanations,
  single-file code and summaries, and weaker at long multi-step reasoning and big projects.
  Deep thinking and the optional online model help with hard ones.
- It only knows current events through web search.
- Wake-word and speech features were built for Windows and need setup-voice.bat.
- On an 8 GB graphics card the two default models don't fit together, so switching between them makes
  the next answer wait a few seconds.
- The overnight project builder is experimental. On 30 Dec it finished two small test projects end to end (3 of 3 and 4 of 4 parts, checked by the SPEC's own acceptance lines); bigger projects are untested.
- OneNote: `/onenote` reads your notebooks from the OneNote desktop app (read only), and export still works.
- Facts with one right answer (weekday sums, the laptop check, the port list) are worked out by code,
  not by the model, because the model got such numbers wrong in live tests.

## License

GPL-3.0, see [LICENSE](LICENSE). Jarvis uses Piper (GPL-3.0) in the same program, so the whole project uses the same licence. Third-party projects and their licences are listed in
[CREDITS.md](CREDITS.md).

## Code checks

Run every test with `python -m unittest discover tests` (no model or internet needed). It includes
random and hostile input (`tests/test_fuzz.py`). `python tools/mutation_check.py` plants small bugs in a
throw-away copy and reports how many the tests catch (45 of 54 on 29 December 2026).

With pre-commit available, run `.\venv\Scripts\python.exe -m pre_commit install` from the checkout to enable the Ruff, Bandit and Gitleaks hooks. See [CHECKS_REPORT.md](CHECKS_REPORT.md) for the audit scope and results.
