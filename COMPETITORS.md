# Jarvis compared with other assistants (28 Dec 2026)

Jarvis is a private assistant for one Windows laptop: a local model through Ollama, an agent that runs
commands only after approval, offline fixes for common errors, study tools (Teacher Mode, lecture search),
voice in Arabic and English, and lab-only cybersecurity help.

**What was really run, and what was only read about**

- **Run on this laptop:**
  - Hermes Agent 0.19.0 and OpenClaw 2026.12.9: their skill-matching and skill-safety code, pinned and run
    against the same fixtures as Jarvis (12 Dec, `rea_work\compare`, results in `RESEARCH.md`).
  - Ollama, which Jarvis itself uses.
- **Only read about (sources below):** Microsoft Copilot on Windows, ChatGPT desktop, Claude desktop, Jan, LM Studio,
  Open WebUI, AnythingLLM, Cline, Continue.

## Where Jarvis stands

| Area | Jarvis | Compared with | Verdict |
|---|---|---|---|
| Works with no internet | Chat, agent, error fixer, lecture search, Teacher Mode and voice all run offline | Copilot, ChatGPT and Claude need the cloud. Jan and LM Studio are offline but are chat apps, not agents | **Better** for this laptop |
| Price | Free; optional online AIs use free keys only | ChatGPT Work and Claude computer use need paid plans for the full agent | **Better** |
| Model quality | A 9B local model (shosho). It scored 61 to 66 of 91 on our own benchmark (22 Dec) | GPT-5.6 and Claude are far stronger | **Behind** (hardware limit, 8 GB graphics card) |
| Acting on the PC | Runs commands, edits files with a diff and backup; anything that changes the laptop waits for Approve | Copilot Actions, ChatGPT Work and Claude computer use can also click through apps | **Equal** for commands and files, **behind** for clicking through other apps (not built on purpose: risky with a small model) |
| Skill safety | Our skill check offered 0 wrong skills; OpenClaw offered 1 and Hermes 2 on the same 5 fixtures | Hermes, OpenClaw (run) | **Better** on that test |
| Messaging apps (WhatsApp, Telegram) | Not built | OpenClaw's main feature | **Not competing on purpose**: Jarvis stays on the laptop, with no outside entry point |
| Arabic voice and Egyptian Arabic | Whisper speech-to-text in Arabic, English or both; Arabic answers | Commercial apps support Arabic; local apps rarely do voice at all | **Equal** to commercial, **better** than local apps |
| Study help | Teacher Mode, quizzes, spaced review from his own lecture files with page citations | AnythingLLM does document search; none has a teacher mode | **Better** for his use |
| Cybersecurity | Lab-only scope guard, nmap import, report drafts, lab safety switch | Not a focus of the others | **Better** for his use |
| Coding | Agent edits, tests, git; editor link for VS Code and PyCharm | Cline, Continue, Codex and Claude Code are much stronger coders | **Behind** (small model) |
| Team or many users | One user | Open WebUI is built for teams | **Not competing on purpose** |
| Long unattended jobs | The overnight agent built 3 of 4 parts at best; it has never finished a whole project | ChatGPT Work and Claude finish long jobs | **Behind** |

## What this means

- **Keep:** offline-first design, Approve before changes, the study and lab features. Nothing else covers these
  together on one laptop for free.
- **Accept:** the gap in model quality and long jobs comes from the 8 GB graphics card. More RAM or a stronger
  card helps more than new code. See the "Choose Jarvis models for each RAM upgrade" thread.
- **Leave out:** messaging-app access and multi-user accounts belong to a different product.

## Sources

- Local tools: [storagereview local LLM tools](https://storagereview.com/best/local-llm-tools),
  [Ollama vs LM Studio vs Jan (dev.to)](https://dev.to/pavelespitia/ollama-vs-lm-studio-vs-jan-which-local-ai-runner-wins-in-2026-1gep),
  [best open-source agent harnesses for local LLMs (MarkTechPost)](https://www.marktechpost.com/2026/09/18/best-open-source-agent-harnesses-for-local-llms-in-2026/?amp=1)
- Copilot on Windows: [Copilot Actions for Windows Insiders](https://blogs.windows.com/windows-insider/2025/11/17/copilot-on-windows-copilot-actions-begins-rolling-out-to-windows-insiders/),
  [Securing AI agents on Windows (Microsoft Learn)](https://learn.microsoft.com/en-us/windows/security/book/operating-system-agentic-security)
- ChatGPT: [ChatGPT for your most ambitious work (OpenAI)](https://openai.com/index/chatgpt-for-your-most-ambitious-work/),
  [ChatGPT Work and GPT-5.6 (MacRumors)](https://www.macrumors.com/2026/07/09/openai-chatgpt-work/)
- Claude: [Let Claude use your computer in Cowork](https://support.claude.com/en/articles/14128542),
  [Claude computer use on Windows (Thurrott)](https://www.thurrott.com/a-i/anthropic/334498/anthropic-brings-claude-computer-use-to-windows)
- OpenClaw: [What is OpenClaw (Built In)](https://builtin.com/articles/what-is-openclaw),
  [TechRadar](https://techradar.com/pro/what-is-openclaw)
- Hermes Agent: [hermes-agent.nousresearch.com](https://hermes-agent.nousresearch.com/)
- Head-to-head runs: `RESEARCH.md` (12 Dec) and the private `rea-work-backup` repo.
