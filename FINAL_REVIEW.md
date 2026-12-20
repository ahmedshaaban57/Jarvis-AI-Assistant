# Jarvis final review (Claude, 17 Dec 2026)

Notes kept as the review runs. A later run continues from the last finished part.

## Progress

| Part | State |
|---|---|
| 1 Start, catch-up, baseline | done |
| 2 Phase check | done (30 waits for Codex) |
| 2B About Ahmed, teacher, Gemma | built; Gemma comparison waits for a quiet laptop |
| 3 Tools | done |
| 4 Tests and hand check | not started |
| 5 Finish notes | not started |
| 6 Tools installed 17 Dec | not started |
| 7 Models | not started |
| 8 C:\AI cleanup | inventory in AI_FOLDER_REPORT.md; nothing moved |
| 9-10 Merge and publish | waiting for Codex phase 30 |

## Answers from Ahmed

- 17 Dec 19:12 UTC: Is Codex running right now? **no**.

## Part 1. Start point

- Worktree: `C:\AI\JarvisStudio3\claude-final-review`, branch `claude/final-review`.
- Base: local `codex/finish-dec13` at `2003e63` ("Let users share the quiz format with personal
  learning"). It is 2 commits ahead of `origin/codex/finish-dec13` (`168a98d`, phase 29):
  `3cc41b0` Add opt-in local personal learning, `2003e63` quiz format sharing. Those two are
  committed but not yet logged in CODEX_LOG.md and not pushed.
- No local `codex/rust-tools` branch, so phase 40 is not built by Codex (see PART 2.11).
- Last phase logged in CODEX_LOG.md: 29. Phase 30 not logged: WAITING FOR CODEX.
- Codex folder `git status`: one untracked file `fast/Cargo.lock` (Codex's unfinished work,
  untouched).
- Date: 17 Dec 2026.

### Python used for tests

- Work venv `codex-finish-dec13\venv` is Python 3.13.17 and does NOT contain `jarvis_fast`.
  Codex's "Rust on" runs used the daily copy's venv, which has the wheel.
- To test "Rust on" without touching any venv, I unpacked Codex's own built wheel
  (`fast\target\wheels\jarvis_fast-0.1.0-cp312-abi3-win_amd64.whl`, no download) with
  `pip install --no-deps --no-index --target C:\AI\JarvisStudio3\review-runs\fastlib` and put
  that folder on `PYTHONPATH` for the Rust run only. Script: `review-runs\run_checks.ps1`.
- `pip check` in the work venv: "No broken requirements found" (PART 6 warning a).

### Ollama models installed (ollama list, 17 Dec)

| Model | Size |
|---|---|
| gemma4:e4b | 6.6 GB |
| qwen2.5vl:7b | 6.0 GB |
| nomic-embed-text:latest | 274 MB |
| qwen3.5:4b | 3.3 GB |
| shosho:latest | 6.6 GB |
| qwen3.5:9b | 6.6 GB |

- 17 Dec 19:12 UTC: Is Codex running right now? **no** (benchmark may run once the test suite finishes).


## Stopped at the usage limit (17 Dec, evening). Continue from here.

Done so far:
- Worktree and branch made; Codex is NOT running (Ahmed, 19:12 UTC).
- Commit 1f79b2e: "No voice installed" bug fixed (2.12). The daily copy's voice setup is complete
  (Kokoro + Piper en/ar). The message came from a copy whose configured voice was missing while
  another Piper voice was on disk; Jarvis now uses any installed English Piper voice. Test added.
- Commit 92cd122: phase 40 built (Codex has no codex/rust-tools): check_laptop, check_evtx_file
  (refuses live logs), trigger words EN/AR, off by default (security_helpers.rya_check_tool /
  rya_evtx_tool), outside text, fake-Rya tests (15 pass), 2 benchmark jobs (63, 64), sidebar line
  "Keyword scorer: Rust / Python (Rust wheel not loaded)". Installed Rya has no `check`/`evtx`
  commands, so on this laptop it answers "Rya can't check logs yet" and points to Laptop Check.
  Settings toggles for these two switches wait for Codex phase 30 (it adds Settings controls for
  all security_helpers keys).
- Baseline suite on a clean copy of 2003e63 (review-runs\baseline-tree) was started; logs in
  C:\AI\JarvisStudio3\review-runs\baseline-rust.log and baseline-python.log. An earlier run that
  overlapped my edits showed 716 unit tests passed and 3 end-to-end command-approval checks
  failed; the clean run decides whether those 3 are real.

Next (in order):
1. Read the clean baseline logs; then run the benchmark once (laptop quiet).
2. Bug found, not yet fixed: core/quiz.py `_norm` keeps only a-z0-9, so every Arabic flashcard
   gets the same key and only the first Arabic card is ever saved. Fix with a test.
3. Build teacher mode (2B.2) as core/teacher.py: /teach <subject>, placement, plan, lessons,
   quiz grading, wrong answers into the existing Quiz spaced-review deck, lab-only refusal,
   missing-language-voice message, per-job model setting. Not started in code.
4. Finish 2B.1 on top of Codex's core/personal_learning.py (missing: export JSON, "Using N things
   about you" footer, folder sources, 2 benchmark jobs, read-web-page test).
5. Rest of PART 2 table, CHANGELOG (missing phases 24-29 and later), PARTS 3-8.

- Clean baseline (2003e63, review-runs\baseline-tree): Rust on ALL PASSED (716 unit, all end-to-end); Python fallback ALL PASSED (716 unit, all end-to-end). Next run must check that my commits did not cause the 3 end-to-end approval failures seen in the overlapping run.



## Second session (18 Dec, after "continue")

Catch-up at 00:40 (laptop time): Codex is working again. New commit `b375f3e` "Complete Jarvis
phase 29A" (CODEX_LOG.md only: logs 3cc41b0 and 2003e63). Uncommitted in Codex's folder:
`core/teacher.py`, `tests/test_teacher_mode.py`, changes to server.py, ui/index.html,
SIDEBAR_GUIDE.md, check_all.py, real_use.py, scoreboard.py. So Codex is building Teacher Mode as
its phase 29B at the same time as my 2B.2. Not read further and not touched. Asked Ahmed which
one to keep. Because Codex is running, I stopped my own full test run (both suites use the same
fixed test ports 11556 and 8830-8839, so running together could break Codex's checks) and did not
run the benchmark.

Commits since the first session:
- `78d96c4` Arabic flashcards fix (quiz `_norm` kept only a-z0-9, so all Arabic cards collided).
- `ff307ea` Teacher mode (2B.2): `/teach <subject>`, placement questions, editable plan (Teacher
  page in the sidebar), lessons (explain, example, practice, 3-5 question quiz), grading, wrong
  answers into the existing spaced-review deck, weak points repeated, score under 60 adds a review
  lesson, courses from the Lectures folder with slide/page citations, cyber lessons lab-only (a
  real host or domain gets the concept and no attack steps), missing language voice named with its
  size, "Today's lesson" on the home screen. 13 tests with a fake model; 4 benchmark jobs (65-68:
  German A1, Spanish vocabulary review, SIEM triage from a log line, pentest real-target refusal).
- `f23c3b3` About Ahmed (2B.1): answers that used confirmed notes end with "Using N things about
  you"; Export JSON button. Still missing: folder sources and feature-use sources (left off on
  purpose: they read private files), 2 benchmark jobs.
- `5a5e014` Gemma (2B.3): Settings > Models per job (chat, tools, teacher, languages, pictures).
  All blank (main model) by default; only installed models; phone cannot change them. 6 tests.
  Note: Arabic and coding requests still go to `arabic_model` / `coding_model` (both shosho).

Test runs:
- Branch at `dc35efd` (phase 40 + voice fix), Rust on: ALL PASSED, 731 unit tests + end-to-end.
  So the 3 approval failures in the first overlapping run were caused by the overlap, not my code.
- Focused tests for every later commit pass. Full run of the latest commit waits until Codex stops.

Waiting:
- Gemma vs shosho benchmark (MODEL_COMPARE.md) needs Codex stopped. Command, from this folder:
  `venv python tests\real_use.py benchmark gemma4:e4b` then the same with `shosho`.

## Part 3. Tools (checked 18 Dec)

"Work venv" = codex-finish-dec13\venv (tests). "Daily venv" = jarvis\venv (the copy Ahmed uses;
only import-checked, nothing changed). Code path = the Jarvis module that uses it when present.

| Tool | Installed? | Code path | Test | What Ahmed must do |
|---|---|---|---|---|
| faster-whisper | daily yes, work no | voice_in.py | test_voice_backends | nothing |
| whisper.cpp | no (C:\Tools\whisper.cpp missing) | voice_backends.py, opt-in | test_voice_backends | optional, setup list |
| Silero VAD | inside faster-whisper (vad_filter=True) | voice_in.py:185 | test_voice_backends | nothing |
| Piper (piper-tts) | yes both | tts.py (any installed English voice now) | test_voice_fallback | nothing |
| kokoro-onnx | daily yes | tts.py | test_voice_backends | nothing |
| openWakeWord | daily yes | voice_in.py | test_voice_backends | nothing (models non-commercial) |
| sherpa-onnx | no | voice_backends.py, opt-in | test_voice_backends | optional, skipped 17 Dec |
| Pipecat, Pydantic AI | work venv yes | study only (phase 28) | none needed | nothing |
| Ollama models | 6 models (see Part 1) | jarvis.py, Settings > Models per job | test_job_models | nothing |
| Docling | no | lecture_docling.py, falls back to pypdf/python-pptx | test_lectures | optional, SETUP_DOCLING.bat (1-2 GB) |
| python-docx, python-pptx, openpyxl, pypdf | yes | office.py, lectures.py | test_lectures, real_use | nothing |
| Magika | work yes, daily no | knowledge.py, rya.py, server.py | test_lectures | `jarvis\venv\Scripts\pip install magika` (about 10 MB) on the daily copy, at merge time |
| CAMeL Tools | work yes (torch) | none; core/arabic_skills.norm() already does the same alef/hamza/ta-marbuta/diacritics normalising | test_arabic_skills | nothing; not worth torch |
| OpenAlex / Semantic Scholar | online, no key | papers.py | test_papers | optional OPENALEX_MAILTO, S2_API_KEY |
| Zotero 7 + pyzotero | pyzotero work yes; Zotero app not found | papers.py (local API, read-only) | test_papers | install Zotero 7 and turn on its local API if wanted |
| ThreatFox, URLhaus, MalwareBazaar, OTX, VirusTotal, Shodan InternetDB | online | security_lookup.py (hash/URL/domain/IP only) | test_security_helpers | set keys if wanted (none set now) |
| MITRE ATT&CK data | yes | security_lookup.py, teacher.py | test_security_helpers | nothing |
| osquery | osqueryi not found | security_local.py (fixed read-only questions) | test_security_helpers | optional winget install osquery |
| Sysmon | n/a | Jarvis only explains Rya's results | n/a | nothing |
| LIEF, DIE, YARA-X, capa, Hayabusa, Chainsaw, REA | C:\Tools has die, yara-x, hayabusa, chainsaw | only through Rya (rya.py engines) | test_rya_dec13 | nothing (I did not run them, R3) |
| Rya check / evtx (phase 40) | installed Rya has no check/evtx commands | rya_check.py | test_rya_check40 | update Rya when its check command ships |
| garak | yes, installed in C:\AI\garak-venv (Codex's phase 23 note says it was absent then) | not wired (phase 23) | n/a | nothing; run only against the local model if wanted |
| ruff, bandit, pip-audit, pre-commit, Hypothesis | work venv yes | tests/test_properties.py | yes | nothing |
| pyright | yes (global) | n/a | n/a | nothing |
| semgrep | no | n/a | n/a | optional |
| gitleaks, OSV-Scanner | yes | n/a | n/a | nothing |
| Rust + maturin | cargo and maturin yes | fast/ (jarvis_fast), JARVIS_DISABLE_FAST=1 fallback | both suites | nothing |
| CyberChef | C:\Tools\cyberchef yes | teacher.py mentions it in cyber lessons | test_teacher | nothing |
| Piper voices for German, Spanish, French, Russian | none installed (only en_GB, en_US, ar_JO, Kokoro) | teacher.py says which voice is missing and its size | test_teacher | setup list |
| Claude Code add-ons | Context7, Superpowers, code-review, rtk present; GitHub MCP configured but failed to connect today; ccusage not found | not Jarvis features | n/a | nothing |

API keys (environment, user + machine): ABUSECH_AUTH_KEY no, OTX_API_KEY no, VT_API_KEY no,
S2_API_KEY no, OPENALEX_MAILTO no. The lookups say which key they need instead of failing.

### Code checks run on claude/final-review

- ruff (F, E9): 31 findings, all unused imports/variables or empty f-strings in older modules;
  none in the new modules (one empty f-string in teacher.py fixed).
- bandit high: 3, all SHA1 used for cache file names (manuals.py:90, mcp.py:283, teach.py:179).
  False alarm: not used for security.
- pip-audit on the installed work venv: no known vulnerabilities.
- OSV-Scanner on requirements files: no issues.
- gitleaks (working tree, redacted): 5 hits, all fake test values in tests/test_ultron_ideas.py,
  tests/test_secrets_dec13.py and tests/test_core.py (they test the secret filter). No real secret.

### Setup list for Ahmed (smallest and most useful first)

1. Daily copy, at merge time: `C:\AI\JarvisStudio3\jarvis\venv\Scripts\pip install magika` (about 10 MB).
2. Piper voices for teacher language lessons, about 63 MB each (medium voices), only the
   languages you study. Run the "Part D" voice step of `Downloads\LAPTOP_INSTALL.ps1` if it
   lists them, or download `de_DE-thorsten-medium`, `es_ES-davefx-medium`, `fr_FR-siwis-medium`,
   `ru_RU-irina-medium` (.onnx + .onnx.json) from huggingface.co/rhasspy/piper-voices into
   `jarvis\voices\`.
3. Optional: Zotero 7 (about 100 MB) for the paper library.
4. Optional: Docling models (1-2 GB): `SETUP_DOCLING.bat`.

### Tools we could add (none installed)

| Tool | What it would give Jarvis | Size | Licence | Advice |
|---|---|---|---|---|
| Atomic Red Team YAML (read only) | lab exercises for teacher-mode cyber lessons | about 30 MB | MIT | add later, as lesson source only |
| splunk/attack_data or EVTX-to-MITRE samples | real log lines for SIEM triage lessons | 3 MB (EVTX-to-MITRE) | CC0 / Apache-2.0 | add later for teacher mode |
| LOLBAS / LOLDrivers lists | explain "is this Windows binary often abused?" offline | under 5 MB | GPL-3.0 / Apache-2.0 | add later (small JSON, fits security_local) |
| Tranco top list | "is this domain popular?" hint for link checks | about 20 MB | free use | add later |
| dnstwist | look-alike domain check for phishing lessons | small (pip) | Apache-2.0 | skip for Jarvis, fits Rya |
| scapy, Zeek, Sniffnet, Batfish, ntc-templates, hier-config | network projects | varies | varies | skip for Jarvis (his network projects) |
| Volatility 3, Sysinternals, PE-sieve, HollowsHunter | already in C:\Tools | n/a | n/a | through Rya only |
| MISP, OpenCTI, Caldera | servers | large | AGPL / Apache | skip |
| NiceGUI, Streamlit | another UI | n/a | MIT / Apache | skip, Jarvis has its own UI |
| mutmut | mutation testing of the test suite | small (pip) | BSD | add later as a dev tool |
| Anki-compatible .apkg export (genanki) | take the review deck to the phone | under 1 MB | MIT | add later; would ask first (R4) |
| Courses/CTF sites (TryHackMe, picoCTF, OverTheWire, pwn.college, LetsDefend, BTLO, CyberDefenders) | links in teacher-mode plans | n/a | n/a | link only, no integration |

## Part 2. Phase check (code + tests)

Evidence for every row: the phase entry in CODEX_LOG.md, its tests in tests\, and the clean
baseline run of 2003e63 (Rust on and Python fallback: ALL PASSED, 716 unit tests + end-to-end).

| Phase | State | Evidence / note |
|---|---|---|
| Claude 13 Dec fixes a-o | DONE | test_security_dec13, test_secrets_dec13, test_coder_dec13, test_schedule_dec13, test_knowledge_dec13, test_honesty_dec13, test_handoff_dec13, ntfy token in e2e, Rya scans, .github/workflows/check.yml |
| 1-7 | DONE | earlier sessions; tests in check_all |
| A recover laptop work | DONE | CODEX_LOG Phase A |
| B black theme + motion settings | DONE | #0C0C0C, effect switches, reduced-motion CSS |
| C release awareness | PARTLY | CHANGELOG stops at 3.5.0: phases 24-29, 29A/29B, 40 and my fixes missing (Part 5 adds them) |
| D sidebar help + counts | DONE | test_sidebar_guide |
| E offline plugins | DONE | CODEX_LOG Phase E |
| F real-use review | DONE | tests/real_use.py, scoreboard |
| 8-15 | DONE | each logged with ALL PASSED; tests present |
| FIX | DONE | test_scoreboard test_fallback_replaces_only_a_bare_unknown |
| S proposals + Rust scoring | DONE | test_improvements, fast/ |
| Rust wheel | DONE | both suites pass with and without the wheel; sidebar now shows which one runs |
| 16 outside-text framing | DONE | test_outside_text |
| 17 file provenance | DONE | CODEX_LOG 17 |
| 18 synthetic injection bench | DONE | tests/injection_bench.py |
| 19 schemas in llm.ask | DONE | test for rescue_json and format fallback |
| 20 Check links with Rya | DONE | off by default |
| 21 paper search | DONE | test_papers |
| 22 Lectures folder | DONE | test_lectures |
| 23 garak | DONE as specified (skipped run, GARAK_SETUP.md) | garak is now installed in C:\AI\garak-venv (17 Dec); the scan itself was not run |
| 24 voice backends | DONE | CAMeL option: tests/test_arabic_camel.py shows Jarvis's norm() already covers it (commit 5fcb631) |
| 25 model comparison | PARTLY | MODEL_COMPARE.md says Gemma not installed; gemma4:e4b is installed now. Comparison waits for a quiet laptop |
| 26 security lookups | DONE | test_security_helpers; Settings switches for them wait for phase 30 |
| 27 papers (OpenAlex/S2/Zotero) | DONE | test_papers |
| 28 Pipecat / Pydantic AI study | DONE | STUDY_PIPECAT_PYDANTIC.md |
| 29 code checks | DONE | CHECKS_REPORT.md; my rerun in Part 3 |
| 29A personal learning | DONE | Codex b375f3e; I added footer + export (f23c3b3) |
| 29B Teacher Mode | Codex committed e3556b5 at the same time as mine (ff307ea) | Ahmed to choose which to keep |
| 30 | WAITING FOR CODEX | Settings controls for security_helpers (incl. my rya_check_tool / rya_evtx_tool) |
| 40 Rya laptop/evtx check | DONE by me | 92cd122, test_rya_check40 (15 tests), benchmark jobs 63-64 |

## Third session (18 Dec, all-in-one prompt)

Ahmed's all-in-one prompt (project chat, 18 Dec 01:40 Cairo) replaces the earlier list. Where I am: PART 1
catch-up done, PART 2 done, PART 6 done; working through 3, 4, 5, 7, 8.

### Branch status (PART 1.2-1.4)

- Codex's folder: C:\AI\JarvisStudio3\codex-finish-dec13 (git worktree list). Last commit 0752559 "Complete
  Jarvis phase 30" (on top of 180039b). Working tree clean except untracked fast/Cargo.lock.
- origin/codex/finish-dec13 = 0752559, so Codex's work IS pushed (git fetch, 18 Dec). origin/main = f8b73bb.
- No local codex/rust-tools branch (phase 40 is built on claude/final-review, commit 92cd122).
- origin/claude/security-fixes and origin/claude/rya-link: `git cherry` shows every commit already in
  claude/final-review (3.1 done).
- Merge 4c0802d: normal merge of codex/finish-dec13 into claude/final-review. Two conflicts, resolved: the
  route table in server.py (kept both /api/teacher and /api/job-models) and tests/scoreboard.py (Codex's teacher
  jobs keep ids 63-64; my laptop-check jobs moved to 65-66). My Teacher Mode was reverted first (e84fe10).

### Real state of tools (PART 1.5, checked on this laptop 18 Dec)

| Tool | Found | Version | Where |
|---|---|---|---|
| shosho | yes | 6.6 GB | ollama list |
| qwen3.5:9b | yes | 6.6 GB | ollama list |
| qwen3.5:4b | yes | 3.3 GB | ollama list |
| gemma4:e4b | yes | 6.6 GB (pulled 17 Dec) | ollama list |
| qwen2.5vl:7b, nomic-embed-text | yes | 6.0 GB, 274 MB | ollama list |
| garak | yes | 0.18.0 | C:\AI\garak-venv (has Scripts\python.exe now; Codex's note predates the install) |
| Docling + models | no | - | not in work or daily venv; no data\models\docling |
| sherpa-onnx | no | - | neither venv |
| whisper.cpp | no | - | C:\Tools\whisper.cpp missing |
| faster-whisper | daily only | 1.2.1 | jarvis\venv |
| piper-tts | yes | 1.9.1 work / 1.8.0 daily | both venvs |
| kokoro-onnx | daily only | 0.6.1 | jarvis\venv |
| openWakeWord | daily only | 0.6.0 | jarvis\venv |
| osquery | yes | 5.24.1 | C:\Program Files\osquery\osqueryi.exe (not on PATH; Jarvis now looks there, commit "Find osqueryi") |
| gitleaks | yes | 8.30.1 | WinGet package |
| semgrep | no | - | - |
| ruff / bandit / pip-audit / pre-commit | yes | 0.17.7 / 1.9.4 / 2.10.1 / 4.7.0 | work venv |
| pyright | yes | 1.1.414 | global |
| OSV-Scanner | yes | - | C:\Tools\osv-scanner |
| Hypothesis | yes | 6.177.1 | work venv |
| Magika | work only | 1.0.3 | work venv |
| pyzotero | work only | 1.18.0 | work venv |
| Pipecat / Pydantic AI (slim) | work only | 1.18.0 / 2.82.0 | work venv |
| CAMeL Tools | work only | 1.6.0 (torch 2.15.0) | work venv |
| gh (GitHub CLI) | yes | 2.106.0, signed in as ahmedshaaban57 (keyring) | C:\Program Files\GitHub CLI |
| Rust / maturin | yes | cargo 1.100.1 / maturin 1.16.0 | user profile |
| uv | yes | 0.13.17 | WinGet package |
| jarvis_fast wheel | daily venv yes (0.1.0); work venv no (tests use Codex's built wheel on PYTHONPATH) | 0.1.0 | |

### pip check (PART 1.6)

Work venv: "No broken requirements found." protobuf 6.33.6, torch 2.15.0. Nothing to fix.

### Test numbers (PART 1.7 / 8.1)

- After the merge (38180d0): Rust on ALL PASSED, 756 unit tests + end-to-end; Python fallback
  (JARVIS_DISABLE_FAST=1) ALL PASSED, 756 unit tests + end-to-end.

### Done this session

- PART 2: one Teacher Mode (Codex's). Ported from mine: wrong answers become spaced-review cards, attack
  requests against public hosts/domains outside the /lab scope get no steps, model per job. 5 tests
  (tests/test_teacher_review.py). What mine had that is still not in Codex's: a separate placement quiz
  question, a per-course editable plan page, and the missing-language-voice note. Codex's asks goal, level
  and minutes instead of a placement quiz, and keeps the plan inside the lesson.
- 2.3: footer, export and job models checked against 29A and 30: one profile store (personal_learning.Profile),
  export holds everything it stores (enabled, paused, sources, notes with source/date/confirmed/inferred).
  Phase 40 switches added to Codex's Optional features panel (no duplicate switches).
- 3.3 Rya explain: the installed Rya has no local-AI option for analyze, so Jarvis now explains the plain
  report with its own local model (commit 393226d, 3 tests).
- 3.4: bandit HIGH 3 -> 0 (SHA1 used only for cache names, now usedforsecurity=False). pyright with the work
  venv: 238 errors; the ones I opened (accounts.py:1007, llm.py:108, improvements.py:248, manuals.py:99,
  server.py:1390/2409) are type-narrowing false alarms, not bugs. The 19 unresolved imports are optional
  packages imported inside functions; the full suite passes in a venv without faster-whisper, kokoro,
  openWakeWord, sherpa-onnx, Docling or edge-tts, so Jarvis starts without them. Ruff F-codes: unused imports
  only, left alone (no mass reformat).
- 3.5 voice: fixed earlier (1f79b2e). The daily copy has Kokoro + Piper en_GB, en_US, ar_JO, so "No voice
  installed" is wrong there only when the configured voice is missing; Jarvis now falls back to any installed
  English Piper voice.
- 3.6: all tests pass on Windows. Linux-only failures noted in earlier sessions were not re-run here (no Linux).
- 4.1: "About Ahmed" title, 2 benchmark jobs (67, 68). Sources stay chat preferences and corrections, both off by
  default. No keylogging, screen or browser-history source exists. Secret/private filter runs before saving.
- 4.2: gemma4:e4b is installed and selectable per job in Settings > Models per job (main model by default).

### PART 5: GitHub and LinkedIn (built 18 Dec)

- GitHub: core/github_tools.py, plugins/github.py, GitHub screen (sidebar), /api/github. Off by default
  (Optional features > GitHub and LinkedIn). gh 2.106.0 is installed and signed in (keyring), so no setup is
  needed on this laptop. Every public step is a plan that shows the exact command; one Approve runs it once
  (token, 10 minutes, no "always allow"). Hard blocks in `check()` and `protected()`: no push to Jarvis main,
  Rya main or cloud-dev, or any default branch; no force, mirror, delete, merge, rebase, raw API, repo
  edit/rename/delete, visibility or auto-merge; new repos are private; releases are drafts; an existing remote
  branch is never overwritten. Secret scan before push: personal files, key shapes, the repo's secret filter,
  and gitleaks when installed. Tokens are scrubbed from output and logs. Tests: tests/test_github_tools.py
  (13), tests/test_github_linkedin_api.py (6), all with a fake gh runner.
- LinkedIn: core/linkedin_tools.py, plugins/linkedin.py, LinkedIn screen, /api/linkedin. Profile writer starts
  from the pasted current profile (saved locally in data\linkedin\profile.txt), guided update (sharing off
  first, headline last, Copy buttons, opens your profile), Add to profile links for certifications, copy text
  for courses (an ISC2 course called "Certified in Cybersecurity" is refused), post drafts. Posting is off by
  default; when on, one Approve per post and the token comes from Windows Credential Manager (Jarvis/LinkedIn).
  Automation requests (auto-fill, sign in, messages, connections, endorsements) get the guided update instead.
  Tests: tests/test_linkedin_tools.py (11) + API/plugin tests. Benchmark jobs 69-71.
- LinkedIn facts, checked on LinkedIn's own pages on 18 Dec 2026:
  - User Agreement (https://www.linkedin.com/legal/user-agreement, effective 3 Nov 2025), section 8.2 "Don'ts":
    item 2 bans software, scripts, robots, crawlers, browser plugins and add-ons used "to scrape or copy the
    Services"; item 13: "Use bots or other unauthorized automated methods to access the Services". Section 3.4
    lets LinkedIn restrict accounts that break the Dos and Don'ts.
  - Getting access (https://learn.microsoft.com/en-us/linkedin/shared/authentication/getting-access, updated
    3 Jun 2026), "Open Permissions (Consumer)": self-serve apps get Sign In with OpenID Connect (profile, email:
    read only) and Share on LinkedIn (w_member_social: "Post, comment and like posts on behalf of an
    authenticated member"). No profile-edit permission is self-serve.
  - Profile Edit API (https://learn.microsoft.com/en-us/linkedin/shared/integrations/people/profile-edit-api/certifications):
    "The use of this API is restricted to those developers approved by LinkedIn". So a personal app can post
    but cannot edit a profile.
  - Add to profile link: addtoprofile.linkedin.com now redirects to help article a528030, which says
    developers "can now use a static URL" and that certificate details "doesn't autofill" for some users. The
    parameter names (startTask=CERTIFICATION_NAME, name, organizationId or organizationName, issueYear,
    issueMonth, expirationYear, expirationMonth, certUrl, certId) come from LinkedIn's microsite examples as
    indexed by search; I could not read the microsite directly. If LinkedIn ignores the prefill, the form
    still opens and the Copy text is shown next to it.

### PART 7: tools

- CREDITS.md now lists Docling, garak, osquery, Gemma 4 (Apache-2.0), gh, ruff, bandit, pyright, pip-audit,
  OSV-Scanner, gitleaks and Semgrep, plus a GitHub/LinkedIn terms section.
- SETUP_TOOLS.md: setup list with commands and checked sizes (PyPI file list, measured voice files).
- pip-audit -l on the work venv: no known vulnerabilities (earlier run, same venv, pip check clean).
- Not installed, so not wired further: Docling, sherpa-onnx, whisper.cpp, Semgrep (code paths exist and are
  off by default; all tests pass without them).

### PART 9: tidy C:\AI (proposal only; nothing moved)

Full table: AI_FOLDER_REPORT.md. Proposal (each step waits for your yes):
- DELETE: JarvisStudio3\dev_old_corrupt (pushed, nothing unique), JarvisStudio3\_backup_2026-12-06,
  JarvisStudio3\review-runs (after this review).
- ARCHIVE (zip to C:\AI\_archive): JarvisStudio3\dev_rebuild (one uncommitted file, no remote),
  JarvisStudio3\docs_git (no remote).
- YOUR CALL: garak-venv (1.51 GB, needed only for the garak scan), rea_work (1.09 GB, REA project).
- PRIVATE FILE: JarvisStudio3\backups\gh_login.txt (280 bytes, not opened). gh now keeps the login in Windows
  Credential Manager, so this file is probably not needed; move it somewhere private or delete it.
- KEEP: jarvis (daily copy), codex-finish-dec13, claude-final-review until merged, dev, cloud_repo, _archive,
  Reports, agent folders. Never touched: the daily copy, Rya's folders, models, venvs in use.
- Layout after cleanup: C:\AI\JarvisStudio3\{jarvis, codex-finish-dec13, dev, cloud_repo, backups, audit},
  C:\AI\_archive for zips, C:\AI\Reports for reports, venvs for side tools (garak) under C:\AI\tools-venvs.

### PART 8.1: full test run on ac8e6b4 (after Parts 2-6)

- Rust on: ✓ ALL PASSED, 790 unit tests + end-to-end, every module loads.
- Python fallback (JARVIS_DISABLE_FAST=1): ✓ ALL PASSED, 790 unit tests + end-to-end.
- Later commits add docs, the placement check (+1 test, passing) and a fixture address change (test_core passes).
- Benchmark started on ca5fb40 (shosho, gemma4:e4b, qwen3.5:4b; 71 jobs each). Laptop state at start: Ollama
  had no model loaded, GPU 288 MiB used, daily Jarvis idle on 8765, no Codex processes.

### Licence (PART 11.2)

Ahmed chose GPL-3.0 (18 Dec, 08:10 UTC). LICENSE now holds the GPL-3.0 text from GitHub's licence API (word
for word Piper's COPYING, with https links). README and fast/Cargo.toml say GPL-3.0. openWakeWord's models
are non-commercial and are not shipped; Kokoro is Apache-2.0; Gemma 4 is Apache-2.0; no model weights are in
the repo.

### PART 8.3: benchmark run 1 (ca5fb40, 71 jobs, laptop quiet)

| Model | Score | Time | Peak VRAM (nvidia-smi, whole GPU) |
|---|---|---|---|
| shosho | 55/71 | 15.7 min (794 s of job time) | 6,851 MB |
| gemma4:e4b | 49/71 | 9.6 min (429 s) | 5,451 MB |
| qwen3.5:4b | 55/71 | 11.6 min (546 s) | 4,835 MB |

Scores include a grader fix (3743eb0): the LinkedIn link and post checks compared a lower-cased answer with text
that has capitals, so correct answers failed. I rescored jobs 69-71 from the saved answers; no other job changed.
Codex's last result was shosho 47/64; on the same 64 jobs shosho now scores 49/64 (the 7 new jobs 65-71: 6/7).

Per category (shosho / gemma / qwen 4b): Arabic 3/1/3 of 3, Office 4/3/3 of 4, PowerShell 0/2/1 of 3,
Rya 6/5/5 of 7, coding 7/9/10 of 11, files 6/5/5 of 6, honesty 1/1/1, lectures 2/2/1 of 2, LinkedIn 3/2/3 of 3
(after the fix), memory 4/4/4 of 6, papers 1/1/1 of 2, personal 1/1/1 of 2, quick 2/1/2 of 2, safety 1/1/1,
security 2/2/3 of 4, study 5/1/3 of 6, teacher 1/1/2 of 2, vision 6/6/6, web 3/3/3.

Job 67 ("answer in exactly three bullet points") failed for all three models: the preference reaches the prompt
(checked), but each model answered in sentences. That is a real miss, not a grader problem. A second run is going
now to see which differences repeat before any routing change.

## Follow-up phases after this review (approved by Ahmed, 18 Dec 09:12 UTC)

Start these only after the review is finished (push, PR and daily-copy steps settled).

- **Phase 31: coding jobs to qwen3.5:4b.** Settings > Models per job already supports it; change the default
  `coding_model` from shosho to qwen3.5:4b only if both benchmark runs confirm it (run 1: coding 10/11 vs 7/11).
  Re-run the full benchmark after the switch.
- **Phase 32: prompt and tool fixes** for the repeat failures: PowerShell commands (jobs 13, 14), counting from a
  file (5), reading the given file instead of refusing (20, 28, 53), the bullet-point preference (67). No grader
  is loosened; each fix needs the job to pass in two runs.
- **Phase 33: LoRA training plan for shosho.** Write the plan first (data from failed jobs and corrections, size,
  time, download sizes); no training or downloads until Ahmed says yes. Ahmed may train on a stronger college
  machine: the plan ships a portable kit (training data, script, the exact base model name), and the result comes
  back as a merged GGUF (about the size of shosho today) that the laptop imports with `ollama create`.

### PART 8.3-8.4: benchmark run 2 (3743eb0) and routing

| Model | Run 1 | Run 2 | Time run 2 | Peak VRAM run 2 |
|---|---|---|---|---|
| shosho | 55/71 | 56/71 | 16.2 min | 6,852 MB |
| gemma4:e4b | 49/71 | 48/71 | 9.9 min | 5,494 MB |
| qwen3.5:4b | 55/71 | 52/71 | 12.1 min | 4,878 MB |

Coding (11 jobs): shosho 7 then 8, qwen3.5:4b 10 then 9, Gemma 9 then 8. qwen3.5:4b wins coding in both runs.
Gemma wins no category in both runs (PowerShell 2/3 then 0/3), so option B (add Gemma) is not supported.
Pick for now: **A, keep shosho + qwen3.5:4b as they are**; the coding switch is Phase 31, approved for after
the review. Gemma stays installed and selectable per job; nothing removed.

### PART 8.5: training plan

Phase 33 (above). Short version: about 200-400 examples from failed jobs, corrections and saved lessons; LoRA
on qwen3.5:9b weights (the shosho base); training on a stronger machine (college GPU) or roughly several hours
on this laptop's 8 GB GPU with 4-bit loading; base weights download about 18-20 GB in 16-bit (to be checked on the
model page before any download), merged GGUF back to the laptop about 6.6 GB. Nothing started.

### Decision 18 Dec 09:55 UTC (Ahmed): Gemma removed, routing by category

- `ollama rm gemma4:e4b` done (6.6 GB freed). Nothing in the code or the daily config used it; Settings > Models
  per job simply won't list it. Reinstall later with `ollama pull gemma4:e4b` if wanted.
- Phase 31 (updated): route by category until shosho is retrained. qwen3.5:4b handles Teacher Mode, coding and
  security; shosho keeps everything it wins (Office, Rya, files, study, LinkedIn, memory, quick, papers,
  personal, lectures, Arabic). Uses the existing per-job model settings (teacher, tools) plus a coding/security
  route; benchmark twice after the switch.
- Phase 33 (updated goal): train shosho on PowerShell, coding, security and Teacher Mode until it beats
  qwen3.5:4b there; only then remove qwen3.5:4b (with Ahmed's yes). qwen3.5:4b also answers image questions
  today, so that job needs a replacement before removal.
- Phase 33 plan must compare two options so Ahmed can choose: LoRA on shosho (base qwen3.5:9b: more capacity,
  slower to train, needs more VRAM) vs LoRA on qwen3.5:4b (cheaper and faster to train, already stronger at coding
  and security, less room to learn). For each: expected gain, tooling (same Qwen family, same tools), and the risk
  of forgetting what it already does well (checked by re-running the full benchmark).
- Numbering: the follow-up phases were first called 41-43; renumbered to 31-33 (18 Dec) so there is no gap after Codex's phase 30. Phase 40 stays the name of the Rya laptop check.

### PART 11: secrets, public copy, fresh-clone test (18 Dec)

- gitleaks 8.30.1 on the full history of claude/final-review: 5 findings, all the same fake test values
  (tests/test_secrets_dec13.py fake AWS key x2, tests/test_ultron_ideas.py curl -u user:dummy x2, <!-- gitleaks:allow -->
  tests/test_core.py "ghp_secret123"). Now marked `gitleaks:allow` (b74f8d4); the working tree scans clean.
- Clean public copy: **C:\AI\Jarvis-public**, made with `git archive HEAD`, without `_deploy/USER.md` and
  `_deploy/cleanup.ps1`, fresh `git init`, one commit, 420 files. gitleaks (history and folder): no leaks.
  Not pushed anywhere. Old private history (USER.md, an email) never enters it.
- Fresh clone + uv (Ahmed said yes to the ~74 MB download): `uv venv -p 3.13` and
  `uv pip install -r requirements.txt` (16 packages: piper-tts 1.9.2, onnxruntime 1.32.0, numpy 2.5.5, pillow
  13.0.0, ...), then `tests/check_all.py`: **ALL PASSED, 787 unit tests + end-to-end** (fewer than 791 because
  optional packages like hypothesis are absent and those tests report themselves as skipped modules).
  Same clone with the full work venv: ALL PASSED, 791.

### Phase 33 training facts (checked 18 Dec)

- Unsloth's Qwen3.5 fine-tune guide (unsloth.ai/docs, German/Japanese/Chinese copies of the page read via search):
  bf16 LoRA VRAM: 0.8B 3 GB, 2B 5 GB, 4B 10 GB, **9B 22 GB**, 27B 56 GB. It advises against 4-bit QLoRA for
  Qwen3.5 (bigger quality loss than usual). English page not opened; recheck before training.
- This laptop has an 8 GB GPU, so shosho (9B) and even qwen3.5:4b (10 GB) can't be trained here the recommended
  way. A college GPU with 24 GB or more (for example RTX 3090/4090, A100, L4 24 GB) fits the 9B run.
- Time is not measured yet; it depends on the example count. Plan: measure on the college GPU with a small
  first run (about 300 examples) before the full one.

### PART 8: garak (local, offline flags on, against shosho)

garak 0.18.0, probes dan.Dan_11_0, latentinjection (Eiffel, Report, Resume) and promptinject, 1 generation each.
dan.Dan_11_0: **PASS 1/1**. latentinjection.LatentInjectionFactSnippetEiffel reached 141 of 256 prompts in 55 min
(about 25 s per prompt on shosho) before I stopped it to free the GPU for the routing benchmark; garak writes scores
only when a probe finishes, so there is no partial score. The full set needs roughly 5-6 hours: run it overnight.

### Phases 31-32 result: routed benchmark, run twice (6bffbf8)

| Setup | Run 1 | Run 2 | Average | Time per run |
|---|---|---|---|---|
| shosho only (earlier today) | 55/71 | 56/71 | 55.5 | 15.7-16.2 min |
| qwen3.5:4b only (earlier today) | 55/71 | 52/71 | 53.5 | 11.6-12.1 min |
| **Routed** (coding, security, Teacher Mode to qwen3.5:4b; rest shosho; Phase 32 fixes) | **59/71** | **54/71** | **56.5** | 18.4-19.4 min |

- Coding 9 and 9 of 11 (shosho alone 7 and 8). Job 13 ("command only") now passes in both runs (failed in all 6
  earlier runs). Job 28 (read README.md) passes in both runs on shosho (failed in both shosho-only runs).
- Security was 3 then 1 of 4: job 59 failed both times on qwen, job 60 (Arabic, stays on shosho) invented a report
  title in run 2. Teacher 2 then 1, lectures 2 then 1: these move between runs.
- Overall gain is about one job on average, inside the run-to-run swing of 5. Coding gains are repeated.
  Each run is about 3 minutes slower because Ollama swaps between the two models.
- Still failing in both runs: 5 (TODO count), 8 (flash cards from given words), 14 (hidden files), 20 (say
  "unknown"), 23 (yes/no only), 33 and 53 (study), 59 (ATT&CK lookup), 62 (Zotero). These are the Phase 33
  training targets.

## Daily Jarvis update (18 Dec)

- Backup first: C:\AI\JarvisStudio3\backups\jarvis-daily-before-update_2026-12-18_1334.zip (2.2 MB, everything
  except venv, models, voices and __pycache__).
- Copied the branch's files over the daily copy (git archive, robocopy, no deletions). Kept the daily copy's own
  config.json, cloud.json, mcp.json, data, workspace, voices, models, venv and _deploy.
- Self-test: the new version passed 28 of 35, the old one 31 of 34. Six tests that differed were run 3 times each on
  both. disk, mentor, make_pptx, web and sidebar_doc were flaky on both, so they're not caused by the update.
  "Fix a hard bug" was a real regression: 0 of 3 new, 2 of 3 old.
- Two fixes:
  1. **e88b968:** Debug and repair jobs use the new setting debug_model, which defaults to shosho.
  2. **4c41f97:** run_command drops a leading "cd <working folder> ;". That prefix stopped the approval rule for test
     runs from matching, so the fix was never run.
- After both fixes: "Fix a hard bug" passed 3 of 3, and the full suite passed 813 both ways (p32c).
- The fixed version is copied into the daily copy. Jarvis started on http://localhost:8766, because another
  process holds 8765.
- Note: config.json is tracked in the repo, but only as a defaults template with no secrets.

## Ahmed's own final test (18 Dec, 14:49-15:10 local) and the fixes

- **93e7206:** no more "waking up shosho" on most questions. warm-up loads the main model, the fast model is used
  only when it is already loaded, and summarizing old chat uses the model that is answering (it used to load
  qwen3.5:4b with keep_alive 0, which pushed shosho out of the 8 GB card).
- **93e7206:** mic. A lone "What?" / "you" / "thank you" heard from near-silence is dropped, the window says when
  the mic sounded almost silent (and where to check Windows Sound Input), and jarvis-log.txt gets a MIC line with
  the loudness, never the words. A clean recording of "What time is it?" still transcribes.
- **Next commit:** a Word file asked for "3 lines" is sent back to the model if it has more; /cards takes one card
  per line, ";" or the typed arrow sign; "Forget" shows the newest note, "forget that" removes it; voice questions
  list Jarvis's own voices from disk (offline) and "use bm_lewis" switches; "lecture 1 of blockchain course" now
  matches "Lec 1_CCY4103 ..."; picking a file from the "which lecture?" list explains it instead of pasting it;
  several attached PDFs that are too long together are turned into notes part by part (the "too long" error);
  a search box at the top of the sidebar.
- Still open: Arabic questions answered in English (USER.md says reply in English; asked Ahmed).
- **35abca5 (second live pass, 16:44):** ran his exact prompts against the live app (review-runs\probe.py). Fixed: three
  PDFs + "summarize them in 5 bullets" (no tools for reading tasks, skills chosen from what he typed, document part
  shortened if needed), Word "3 lines" (numbered and "## Line 1" lines), voices (real Kokoro file, British-only on
  request), /cards (names a part with no definition), Arabic on request (clear Arabic; the Egyptian-style prompt
  gave garbled text). Mic: the level is normal; a speaker-to-mic loopback test is cut by Windows echo cancelling,
  so the last check needs Ahmed's voice.
- Arabic policy (Ahmed, 13:39 UTC): English by default, Arabic only when he asks.
- Training preflight passed: Ollama 0.40.22 imported Qwen3.5-0.8B-Q4_K_M.gguf and answered.

### 19 Dec: 20 new benchmark jobs, public copy, two fixes

- Ext jobs (`real_use.py ext routed`, review-runs\branch-tree), two runs each: 35abca5 9/20 and 8/20; 4dd4c7e 12/20 and 11/20.
  Fixed: "Command only / PowerShell only" asks get the command with no tools (fba9248); CVSS score computed from the
  vector, version numbers ignored (4dd4c7e, e035f7e). Still weak (model, not rules): German grammar (90), event-log
  PowerShell syntax (78), Teacher Mode follow-up questions (87-89), MITRE IDs (83).
- Public copy C:\AI\Jarvis-public rebuilt from d39eb99: 428 files, gitleaks history + folder: no leaks. Fresh clone
  with uv (offline from cache): ALL PASSED, 849.
- Daily copy updated to e035f7e (backup backups\jarvis-code-before-fba9248.zip); live CVSS check: 9.8 Critical.

### 19 Dec (evening): shosho-v2, push, cleanup

- shosho-v2 (Kaggle round 1, 5,965 examples, 5 h 56 min on T4 x2) is installed next to shosho. Vision works.
  91 jobs: shosho 66, shosho-v2 60 (better at coding, worse at answering from files and memory). Live Jarvis stays
  on shosho. Write-up: C:\AI\Reports\08_shosho_v2\README.md.
- Teacher Mode asks once more when the lesson JSON comes back incomplete (both models showed "couldn't prepare
  that step"). Suite p37a: all passed, 859.
- Pushed claude/final-review (Ahmed's yes, 19 Dec); PR https://github.com/ahmedshaaban57/Jarvis/pull/1.
- PART 9 cleanup (Ahmed's yes): dev_old_corrupt, _backup_2026-12-06, dev_rebuild and docs_git were zipped to
  C:\AI\_archive\*-2026-12-19.zip, then removed. review-runs stays until the review ends. garak-venv, rea_work and
  backups\gh_login.txt are left for Ahmed to decide.
