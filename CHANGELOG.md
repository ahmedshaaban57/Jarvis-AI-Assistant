# Jarvis Studio changes

## 3.6.0
- Teacher Mode: say "Teach me …" for a lesson plan, worked examples, one practice question at a time and graded answers, from your Lectures folder or pasted notes when you give them. Wrong answers go into your review cards. Cybersecurity lessons stay on concepts, defence and your own lab.
- Personal learning starts off. When it is on, Jarvis keeps short notes you confirm, says when it used them ("Using N things about you") and can export them as a file.
- Settings > Models per job lets you pick an installed model for chat, tools, teacher lessons, language lessons and pictures. Every job uses the main model until you choose.
- Optional features (Settings) collects the voice backends, paper search, Zotero, Magika file types, Arabic normalising and each local security helper. All start off.
- Optional local voice backends: whisper.cpp for speech and sherpa-onnx for the wake word. Faster-Whisper and openWakeWord stay the defaults.
- Optional reputation lookups for a hash, link, domain or IP you type (ThreatFox, URLhaus, MalwareBazaar, AlienVault OTX, VirusTotal, Shodan InternetDB) and MITRE ATT&CK answers from a local file.
- Optional paper search in OpenAlex and Semantic Scholar, and read-only search of your local Zotero library.
- "Check my laptop" asks Rya for a log check (dry run first) when Rya has that command, and Jarvis can explain a saved .evtx file. Live Windows logs are never read. Both start off.
- The sidebar shows whether keyword scoring runs on the Rust library or the Python fallback.
- Fixed: Jarvis said "No voice installed" when the configured Piper voice was missing but another English voice was there.
- Fixed: only the first Arabic flashcard was saved, because Arabic questions all looked identical to the duplicate check.
- Code checks (Ruff, Bandit, Pyright, pip-audit, OSV-Scanner, Gitleaks) are configured, and CREDITS.md lists the tools and their licences.

## 3.5.0
- Choose a Lectures folder to explain local Word, PowerPoint, Excel and PDF files with source citations in English or Arabic.
- Docling has an optional setup and PDF smoke check. A separate guide covers installing garak in its own environment.
- Jarvis labels outside tool text and shows a notice when it detects an instruction in that text.
- Jarvis remembers the hashes of files written after reading outside text and labels those files when it reads them again. This starts on.
- The offline benchmark checks fact retrieval and notices on 30 English and Arabic fixtures.
- The overnight planner can request structured JSON from Ollama, including support for older Ollama replies.
- Link reputation checks through Rya start off and require a Rya version with the link command.
- Research paper search from OpenAlex and arXiv starts off. The optional Context7 and OpenAlex MCP entries also start disabled.
- Studio now recognizes named Office documents and PDFs when planning a file read.
- Requests for quick study questions stay in chat by default.
- Code explanations can use a dry run with command and test tools hidden.
- Webpage text includes ordinary link destinations without opening them.
- Short-answer requests give the model a reminder to skip extra commentary.

## 3.4.0
- Count log levels, Windows event IDs, Rya flags and Wireshark protocols offline with /loglevels, /eventids, /ryacount and /protocols.
- Compare file digests with /checksum and check spreadsheet exports with /csvcheck.
- Turn pasted lecture terms into /cards and collect project tasks with /todos.

## 3.3.0
- The sidebar has five groups and a question mark beside controls for help.
- Connections, plugins, editors and safety are together under Settings.
- Startup messages explain local models, skills, connected services and searchable folders.

## 3.2.0
- Ask what changed and I can show documented updates since your last version.
- Ask about my setup to see the configured models, local tools and latest test score.
- Both themes now have terminal-black navigation and six separate motion switches.
- You can turn the original red beam back on under Motion settings.
- The red welcome screen groups shortcuts in a numbered grid.

## 3.1.0
- Switch between the red and blue designs on desktop or phone.
- I can recognize more Arabic requests and find relevant local reference skills.
- Saving a reusable skill now shows its instructions for approval.
- The online picker lets you choose one provider, all providers or automatic selection.
- Editor tasks, presentation notes and offline troubleshooting have additional checks.
- Rya can scan downloaded files and warns before a flagged file runs.
- You can set the Rya folder and turn download scanning on or off in the local window.
- Long chats keep a short summary of older turns and prioritize recent tool results.
- I check saved files and flag claims about actions that failed or were declined.
- Stop no longer cancels an idle chat when a request arrives late.
- New projects avoid repeating their folder name.
- Scheduled jobs retry failures and preserve changes made during a run.
- File edits keep backups, encoding and line endings.
- Web redirects to private addresses are blocked and sensitive text is screened before sending.
- Remote access checks the host and proxy headers and slows repeated passphrase guesses.
- Web pages and mail cannot silently authorize new writes or external requests.

## 3.0.0
- Arabic dictation and bilingual voice replies are supported.
- Screenshot fixes, phone notifications and command explanations are available.
