# Jarvis Studio Codex log · 13 Dec 2026

## Rules

R1. Never commit to, push to or merge into main. Never merge anything. Never force-push. Work
    only on branch codex/finish-dec13. The only other branch you may push is
    laptop-unpushed-dec13 (step 3 below).
R2. Rya (Ahmed's own antivirus) is installed on this laptop. You may RUN it to scan files. You
    may not edit, update, pull, push or switch branches in Rya's own folder or repo, and never
    stop it, pause it or add exclusions. The same goes for Windows Defender.
R3. Limited internet: ask Ahmed before any download over about 50 MB (models, setup.bat,
    voice packs), and say the size. pip install -r requirements.txt into the existing venv is ok.
R4. Never commit or print: config.json personal settings, cloud.json, data\, workspace\,
    venv\, voices\, models\, passwords, API keys, tokens. Don't delete _deploy\USER.md.
R5. If a step is risky, can't be undone, or you aren't sure, stop and ask Ahmed in one sentence.
R6. End every phase by adding a "Phase N" section to CODEX_LOG.md (what you did, commit ids,
    test numbers, problems, what the next phase needs), commit it, push codex/finish-dec13,
    tell Ahmed in 3 lines or fewer, and STOP. Don't start the next phase yourself.

Ahmed selected the original full handoff. This run combined the phase reports and publishes the branch once at the end.

## Folder and branch

- I worked in **C:\AI\JarvisStudio3\codex-finish-dec13** on **codex/finish-dec13**, starting from **f034bab** on **origin/claude/rya-link** in the private **ahmedshaaban57/Jarvis** repository.
- **C:\AI\JarvisStudio3\jarvis** contains the installed launcher and Python environment without Git metadata. **dev** and the backups are separate copies. The isolated checkout used the installed Python executable. The installed copy and dev stayed in place.
- Git reported no entries in **origin/main..main** and no stashes in the matching checkout. Both main references pointed to **f8b73bb**. The installed copy has no Git history from which to identify unpublished commits. I left its files in place and did not create or push **laptop-unpushed-dec13**.
- Kept personal settings, credentials, data, workspace files, the virtual environment, voices, and models out of the commits. No merge or force-push.

## Earlier laptop Claude work

| Commit | Work |
| --- | --- |
| f8b73bb | Neutral mic transcription hints for Arabic audio |
| bafe195 | Vision auto-fix, phone alerts, and command explanations |
| ee95a33 | Arabic voice output format and Windows Unicode handling |
| 8c94b3c | Online Egyptian Arabic voice and Windows offline fallback |
| 213abf2 | Bilingual voice with Arabic Piper |
| 722d48c | Explicit requests to reply in Arabic |
| f6f7f2e | English voices skip Arabic and Hebrew text |

## What I did

| Commit | Work and files |
| --- | --- |
| 50516aa | Kept the real antivirus fixture for real scans and used a harmless marker with the recorded scanner response. Assertions stayed the same. **tests/test_rya_dec13.py** |
| 588299d | Added the local Rya scan switch, folder field, and detection status. Invalid or remote writes are refused. Configuration saves are atomic. **server.py**, **ui/index.html**, **tests/test_rya_settings.py** |
| 92d79c9 | Kept one short summary when old turns drop out of the agent prompt. The local 4B model writes it when available, and the first lines provide a fallback. The existing instructions and current question stay intact. **core/agent.py**, **core/context.py**, **server.py**, **tests/test_chat_compaction.py** |
| e0ff4cb | Fixed the real-model web check to recognize either search tool and require a citation from its actual results. **selftest.py**, **tests/test_selftest_web.py** |
| 0b75741 | Fixed a Windows timing race where Stop arriving after the chat disconnected set the idle cancellation flag. Kept Stop available for active edits and standalone commands. **server.py**, **tests/test_stop_race.py** |
| be76101 | Moved request routing and local file tools out of the two large files. Existing import names and tool entry points still work. **core/request_routing.py**, **core/file_tools.py**, **server.py**, **core/agent.py**, **tests/test_refactor_compatibility.py** |
| 83e17c7 | Prevented a redundant mkdir of the active project during the turn that creates it. Preserved explicit nested paths and other commands. **core/agent.py**, **tests/test_project_mkdir.py** |

## Test results

- Final Windows check after the project-folder fix **ALL PASSED**, 367 unit tests and 221/221 end-to-end checks.

- The first full run passed 341 unit tests and all 221 end-to-end checks. Four Rya unit assertions failed after Defender intercepted their sample. The recorded-scanner fix made all 345 unit tests pass. Its first end-to-end retry had two intermittent saved-lesson assertions.
- After the Rya settings change, **ALL PASSED**, 351 unit tests and 221 end-to-end checks. After chat compaction, **ALL PASSED**, 358 unit tests and 221 end-to-end checks.
- The routing-only run exposed two Windows Stop timing failures. After the Stop fix, the routing move passed 363 unit tests and 221 end-to-end checks. After moving the file tools, **ALL PASSED**, 365 unit tests and 221 end-to-end checks.
- The real Rya installation supported **scan --json**. The real Rya test ran 10 checks. Six passed and the four EICAR checks were **blocked by Defender (expected)**. Defender logged detections and remediation for the checkout’s EICAR test files. Defender and Rya stayed active.
- Ollama listed **shosho**, **qwen3.5:4b**, and **qwen2.5vl:7b**. The first full real-model self-test scored **30 passed, 1 failed, 3 skipped**. The failure was the search checker rejecting a real **research** result. The isolated checkout had no connected accounts, local voice, or microphone test setup, so those three cases skipped. The original report is archived locally in **selftest-reports/selftest-20261213-1339.md**.

- The second full shosho run scored **27 passed, 4 failed, 3 skipped**. In **selftest-reports/selftest-20261213-1357.md**, three failures came from Ollama's local tokenizer timing out. Knowledge, web citations, and video search all passed on the targeted retry in **selftest-20261213-2040.md**. The fourth failure was a real duplicate project directory after the model asked PowerShell to create the working folder again. The first mentor retry hit an Ollama health timeout before tool use. The next mentor retry passed with the plan and README in one folder (**selftest-20261213-2043.md**). All four failed cases passed in targeted reruns. There was no third full shosho run.

### Real app checks

The test server was the isolated checkout using the normal launcher. I left the installed Jarvis window alone so it could keep using its own data and settings. Auto-detection reported Rya missing. I saved the verified Dir3 folder in an isolated test config and restarted the test server. Rya was found on restart.

The tool reported **Rya: clean** after downloading 4,728 bytes. This is Jarvis’s reply.

> I'll download the file first, then scan it with Rya.
>
> The file has been downloaded to C:\AI\JarvisStudio3\codex-finish-dec13\workspace\codex-check\app-smoke-verified\downloads\codex-public-text.txt. The Rya scan found no threats. This is a public GitHub file containing standard Python ignore patterns, so it's safe to use if you want to add it to your project. Should I also show you what the file contains?

The write tool reported a checked save. I verified the file contents on disk and the command returned exit code 0. This is Jarvis’s reply.

> The script ran successfully and printed "Jarvis laptop smoke check". The file was created and executed without errors.

## What I couldn't verify

- Defender intercepted the EICAR fixtures before Rya could return its own malicious-file verdict in four assertions. The real clean scan and the recorded malicious verdict cover different parts of the integration.
- The installed Jarvis copy has no branch or stash metadata. I did not publish that copy as laptop work.

## Phase record

### Phase 1
Isolated checkout at f034bab. No matching unpublished Git history was available. See Folder and branch above.

### Phase 2
50516aa isolated the mocked scan fixture. 0b75741 fixed the late Stop race exposed by Windows testing.

### Phase 3
Real download scanned clean. Six real scanner checks passed and Defender intercepted four samples. The installed copy still needs its own Rya path if automatic detection fails.

### Phase 4
e0ff4cb corrected web scoring and 83e17c7 fixed duplicate project folders. See the full and targeted shosho results above.

### Phase 5
588299d added Rya settings. 351 unit and 221 end-to-end checks passed.

### Phase 6
92d79c9 added chat summaries. 358 unit and 221 end-to-end checks passed.

### Phase 7
be76101 grouped the two tested moves in one commit. Routing and file tools are separate modules. The server still owns request handling and the agent still owns the model loop and command approvals.

## Left for Claude

Phases 16–23 were handed off in `88fa065`. Before this run, the Rust and Python fallback suites each passed 685 unit tests and 235 end-to-end checks. The wheel matched the fallback on 1,100 inputs and ran the Arabic keyword workload 11.96× faster.

| Phase | Implementation and phase report | Unit / end-to-end | What was verified and what remains |
|---|---|---|---|
| 24 — Voice | `9d70751`, `b6d58d9` | 690 / 235 | Piper 1.8.0, Kokoro 0.6.1 and Faster-Whisper's Silero VAD asset were found. Fake whisper.cpp and sherpa-onnx backends passed. The alternate executables/models were missing and remain a machine-side check. CAMeL Tools became available after Ahmed's later install and was wired up in phase 30. |
| 25 — Model comparison | `7702c6a`, `d2ce085` | 690 / 235 | Gemma 4 E4B and Qwen 4 were absent in local Ollama. The comparison was skipped and shosho remains the default. |
| 26 — Defensive helpers | `9f52cb9`, `64de8b3` | 698 / 235 | Four synthetic jobs passed in the focused run. Live reputation services and private Rya files were excluded from validation. OSquery was absent. Settings expose each source independently. |
| 27 — Research | `3e55f76`, `57180dc` | 704 / 235 | Pyzotero's loopback GET was confirmed with a stub transport. Magika found a renamed synthetic PDF. The focused benchmark scored 1/2. The Arabic reply found the right Zotero record and translated the author's spelling. Live public APIs and the personal Zotero library were excluded. |
| 28 — Framework study | `13b216a`, `4679322` | 704 / 235 | Pipecat 1.18.0 and Pydantic AI 2.82.0 ran the offline prototypes. The report estimates a pilot and describes live latency and interruption measurements still to do. |
| 29 — Code checks | `1bb8257`, `168a98d` | 705 / 235 | Ruff, Bandit and Pyright ran. Pip-audit and OSV-Scanner checked six installed direct requirements. Semgrep and Gitleaks were missing. Three Hypothesis properties passed in the work-copy Python. |
| 29A — Personal learning | `3cc41b0`, `2003e63`, `b375f3e` | 711 / 235 | Confirming, editing, forgetting, pausing, overriding a preference for this turn and sharing quiz format passed targeted checks. The local profile uses short confirmed notes. |
| 29B — Teacher Mode | `e3556b5`, `545802d` | 716 / 240 | Two live shosho cases passed in the focused run. Fake-model and HTTP tests checked citations, feedback, progress and local settings. Selected course materials may need to be attached again after a restart. |
| 30 — Settings and final benchmark | `180039b` and the Phase 30 section below | 720 / 243 | Per-feature settings, local path validation and dependency/service credits. See the final benchmark comparison in `BENCHMARK.md`. |

The final benchmark used the work-copy Python with the same installed shosho, seed 42 and temperature 0 as the baseline. The full Windows functional suite used the existing Rust runtime. Live setup status and open verification items are recorded in the phase reports.

## Notes for Ahmed

- **_deploy\USER.md** holds personal details. I did not open or delete it.
- No model or voice downloads, Defender exclusions, or changes to the installed Rya configuration.

## Phase A — recover laptop work, 13–14 Dec 2026

Compared the branch at **029d880** with the installed and dev copies. I left both copies unchanged. The dev head was **3e99054**. Its uncommitted agent changes added Docker Desktop and OneNote keyword checks and improved README selection. All three are included. I removed personal network addresses from the installed phone helper and test examples. I never ran the firewall helper. No private settings, generated library database or personal workspace files were added.

### Decisions

- Integrated both laptop themes, the Effects switch, phone controls and the online picker with the branch's Rya settings. The next phase starts from the restored red and blue designs in **ui/index.html**. No Phase B redesign or screenshots yet.
- Kept the branch's separate routing and file modules, scan checks, safe saves, summaries, tool-loop limits and Stop fix. Added laptop tool validation, local reference skills, editor integration, offline fixes and project checkpoints.
- Combined the local Host check with the laptop proxy checks. The tests now supply a real local Host and check missing and forwarded headers. After the first failure a scheduled run records its retry count and stays due. The test verifies both behaviors.
- Included the approved fixtures, source credits and three tracked tool and language rule files. The CTF guide covers scope, evidence, offline puzzles and reporting. I omitted offensive reconnaissance and exploitation guidance, retained the existing branch scan guide and kept Kali troubleshooting without the offensive tool list.

### Commits

- **1f75f77** Recover editor project support and presentation checks
- **ce61fab** Recover overnight project checkpoints and Windows test scenarios
- **0c9907a** Restore local fixes, knowledge indexing and current fact matching
- **653ff7a** Restore offline skill library, source credits and import checks
- **2bb7449** Restore MCP tool filters and process isolation
- **1d8b353** Combine laptop tool validation, routing and answer checks with Rya and chat summaries
- **108a7ac** Integrate laptop online picker, phone access and scheduling with branch safeguards
- **1087378** Restore laptop red and blue themes, icon, controls and phone layout
- **dafba9c** Recognize plain mail requests in both account routing paths
- **a83d103** Verify skill approvals and both online picker modes end to end

### Checks

- **ALL PASSED** on 14 Dec with **596 unit passes, two skips and 224/224 end-to-end checks**. All 35 modules loaded and the UI script parsed. The intermediate runner count of 598 includes skips. I verified both skip reasons separately. The editor directory-link containment test passed outside isolation. POSIX permission bits are platform-specific and remain untested on Windows.
- The mock online checks now cover the six providers, one-provider quick answers and explicit multi-provider comparisons. I fixed the plain word “mail” in both routing paths after the last focused run passed 223 of 224 checks. These are simulated providers and accounts.

- The first combined run had 22 unit and six end-to-end failures. The missing tool and Arabic rule files explained several. I separated conflicting read and write patterns, kept the latest tool evidence, and adjusted the reply budget for small model contexts.
- Windows lost empty Git settings when the overnight tests restored the whole environment. The tests now restore only the variable they change. The combined unit runner allows 15 minutes for the disposable project tests. The first successful unit run took 497 seconds.
- The end-to-end client timed out waiting for a new skill approval. It now declines and then approves a sample skill, checking that nothing was saved on refusal and that the instructions were visible before approval.

### File comparison

The table covers the initial differences. “Newer” refers to code changes since **f8b73bb**, independent of file copying dates. “Both changed” means the branch and laptop developed independently. “Both laptop copies only” means identical laptop files absent from the starting branch. I excluded line endings, generated self-test reports and local caches. Additional integration work changed **.gitignore**, **tests/check_all.py**, **tests/test_rya_settings.py** and **tests/mock_online.py**. I also added **tests/overnight_env.py**.

| File | Newer version or only copy | Difference |
|---|---|---|
| `CODEX_LOG.md` | Branch only | Previous branch handoff |
| `CREDITS.md` | Branch = installed, absent in dev | Same CREDITS.md retained |
| `README.md` | Branch = installed, absent in dev | Same README.md retained |
| `_deploy/cleanup.ps1` | Branch = installed, absent in dev | Same cleanup.ps1 retained |
| `allow-phone.bat` | Installed only | Optional phone firewall helper with personal addresses removed, never executed |
| `core/accounts.py` | Both laptop copies newer | Validate issue numbers and boolean arguments |
| `core/agent.py` | Both changed, dev newest locally | Skill selection, tool schemas, answer checks, deck requests and fixes for Docker, OneNote and README selection from unstaged dev edits |
| `core/answercheck.py` | Both laptop copies only | Check final claims against completed actions and keep declined status |
| `core/arabic_skills.py` | Both laptop copies only | Arabic and Egyptian Arabic keyword scoring |
| `core/coder.py` | Branch newer | Preserve encodings, line endings and backups |
| `core/context.py` | Branch newer | Branch summaries plus laptop screenshot and latest evidence budgets |
| `core/datecalc.py` | Both laptop copies only | Calendar and weekday calculations |
| `core/diagnose.py` | Both laptop copies newer | Distinguish pasted command failures from invalid arguments |
| `core/editor.py` | Both laptop copies only | Read project tasks and run configurations from VS Code and PyCharm |
| `core/file_tools.py` | Branch only | Separate file module plus laptop path, repo, test and presentation checks |
| `core/fixer.py` | Both laptop copies newer | Additional Windows command failure explanations |
| `core/fixmemory.py` | Both laptop copies only | Remember verified local fixes and remove private values |
| `core/guard.py` | Branch newer | Stronger protection against destructive operations |
| `core/knowledge.py` | Both changed | Queue rescans and avoid junctions alongside branch search retries |
| `core/lab.py` | Both laptop copies newer | Optional limits for allowed lab scope |
| `core/llm.py` | Both changed | Token statistics, repeatable test settings and branch argument repair |
| `core/manuals.py` | Both laptop copies only | Offline reference copies of previously read documentation |
| `core/mcp.py` | Both laptop copies newer | Tool allowlists, wildcard filters and caps |
| `core/memory.py` | Both changed | Validate memory destinations |
| `core/office.py` | Both laptop copies newer | Slide counts and speaker note coverage |
| `core/online.py` | Both changed | Provider timing, race deadlines and judging alongside branch filtering |
| `core/overnight.py` | Both laptop copies only | Host-driven state transitions for the optional overnight worker. |
| `core/overnight_run.py` | Both laptop copies only | Local task supervisor with tested Git checkpoints and recovery |
| `core/recall.py` | Both changed | Current facts, question matching and freshness checks |
| `core/request_routing.py` | Branch only | Separate routing module with laptop Arabic and currency recognition |
| `core/rya.py` | Branch only | Downloaded file scanning and suspicious file status |
| `core/schedule.py` | Both laptop copies newer | Catch overdue one-time tasks while preserving branch retries |
| `core/secretscan.py` | Branch only | Private-value filtering |
| `core/skill_ar_keywords.json` | Both laptop copies only | Arabic and Egyptian Arabic skill routing rules |
| `core/skillcheck.py` | Both laptop copies only | Imported skill requirements and threat checks |
| `core/skilllib.py` | Both laptop copies only | Search indexed references and track upstream licenses |
| `core/skillpolicy.py` | Both laptop copies only | Policy checks with deadlines for imported skills |
| `core/skills.py` | Both laptop copies newer | Local library search and checked imports |
| `core/tool_args.py` | Both laptop copies only | Validate and normalize arguments to Jarvis's built-in tools. |
| `core/tool_groups.json` | Both laptop copies only | Tool shortlist rules by request |
| `core/tool_rules.json` | Both laptop copies only | Validation constraints for tool arguments |
| `core/web.py` | Both changed | Preserve existing repository directories alongside branch redirect restrictions |
| `core/winshell.py` | Both laptop copies newer | Command compatibility and risky archive follow-ups |
| `diagnose-online.bat` | Branch = installed, absent in dev | Same diagnose-online.bat retained |
| `diagnose_online.py` | Branch = installed, absent in dev | Same diagnose_online.py retained |
| `feature-map.html` | Branch only | Feature overview |
| `fix-ollama-gpu.bat` | Branch = installed, absent in dev | Same fix-ollama-gpu.bat retained |
| `install.py` | Branch = installed, absent in dev | Same install.py retained |
| `jarvis.py` | Both laptop copies newer | Stable model context and extra Git warnings |
| `launcher.py` | Branch = installed, absent in dev | Same launcher.py retained |
| `make-shortcut.bat` | Branch = installed, absent in dev | Same make-shortcut.bat retained |
| `run-terminal.bat` | Branch = installed, absent in dev | Same run-terminal.bat retained |
| `run.bat` | Branch = installed, absent in dev | Same run.bat retained |
| `selftest-3x.bat` | Branch = installed, absent in dev | Same selftest-3x.bat retained |
| `selftest-full.bat` | Branch = installed, absent in dev | Same selftest-full.bat retained |
| `selftest.bat` | Branch = installed, absent in dev | Same selftest.bat retained |
| `selftest.py` | Branch newer | Check citations against returned search sources |
| `server.py` | Both changed | Phone and proxy checks, port selection, online picker, offline fixes and editing alongside branch Rya, scheduling and Stop |
| `setup-arabic-voice.bat` | Branch = installed, absent in dev | Same setup-arabic-voice.bat retained |
| `setup-voice.bat` | Branch = installed, absent in dev | Same setup-voice.bat retained |
| `setup.bat` | Branch = installed, absent in dev | Same setup.bat retained |
| `skill_library/mattpocock-skills__ask-matt/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__ask-matt/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__chief-of-staff/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__chief-of-staff/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__claude-handoff/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__claude-handoff/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__code-review/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__code-review/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__codebase-design/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__codebase-design/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__diagnosing-bugs/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__diagnosing-bugs/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__domain-modeling/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__domain-modeling/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__git-guardrails-claude-code/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__git-guardrails-claude-code/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__grill-me/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__grill-me/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__grill-with-docs/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__grill-with-docs/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__grilling/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__grilling/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__handoff/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__handoff/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__implement-spec/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__implement-spec/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__implement/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__implement/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__improve-codebase-architecture/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__improve-codebase-architecture/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__loop-me/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__loop-me/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__migrate-to-shoehorn/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__migrate-to-shoehorn/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__perfect-docs/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__perfect-docs/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__pr/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__pr/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__prototype/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__prototype/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__research/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__research/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__retro/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__retro/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__scaffold-exercises/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__scaffold-exercises/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__setup-matt-pocock-skills/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__setup-matt-pocock-skills/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__setup-pre-commit/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__setup-pre-commit/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__setup-ts-deep-modules/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__setup-ts-deep-modules/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__software-factory/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__software-factory/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__tdd/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__tdd/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__teach/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__teach/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__to-questionnaire/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__to-questionnaire/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__to-spec/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__to-spec/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__to-tickets/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__to-tickets/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__triage/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__triage/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__wait-what/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__wait-what/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__wayfinder/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__wayfinder/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__wizard/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__wizard/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__writing-beats/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__writing-beats/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__writing-for-agents/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__writing-for-agents/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__writing-fragments/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__writing-fragments/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/mattpocock-skills__writing-shape/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/mattpocock-skills__writing-shape/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/nousresearch-hermes-agent__code-wiki/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/nousresearch-hermes-agent__code-wiki/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/nousresearch-hermes-agent__code-wiki/UPSTREAM_SKILL.md.txt` | Both laptop copies only | Original guide for attribution |
| `skill_library/nousresearch-hermes-agent__code-wiki/notices/e2b426132053d57cd05f703f5cba254ae71acecd/01.txt` | Both laptop copies only | License notice |
| `skill_library/nousresearch-hermes-agent__spike/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/nousresearch-hermes-agent__spike/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/nousresearch-hermes-agent__spike/UPSTREAM_SKILL.md.txt` | Both laptop copies only | Original guide for attribution |
| `skill_library/nousresearch-hermes-agent__spike/notices/e2b426132053d57cd05f703f5cba254ae71acecd/01.txt` | Both laptop copies only | License notice |
| `skill_library/nousresearch-hermes-agent__weekly-review-planning/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/nousresearch-hermes-agent__weekly-review-planning/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/nousresearch-hermes-agent__weekly-review-planning/UPSTREAM_SKILL.md.txt` | Both laptop copies only | Original guide for attribution |
| `skill_library/nousresearch-hermes-agent__weekly-review-planning/notices/e2b426132053d57cd05f703f5cba254ae71acecd/01.txt` | Both laptop copies only | License notice |
| `skill_library/obra-superpowers__brainstorming/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__brainstorming/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__diagnosing-superpowers/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__diagnosing-superpowers/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__dispatching-parallel-agents/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__dispatching-parallel-agents/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__executing-plans/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__executing-plans/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__finishing-a-development-branch/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__finishing-a-development-branch/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__receiving-code-review/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__receiving-code-review/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__requesting-code-review/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__requesting-code-review/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__subagent-driven-development/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__subagent-driven-development/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__systematic-debugging/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__systematic-debugging/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__test-driven-development/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__test-driven-development/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__using-git-worktrees/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__using-git-worktrees/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__using-superpowers/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__using-superpowers/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__verification-before-completion/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__verification-before-completion/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__writing-plans/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__writing-plans/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/obra-superpowers__writing-skills/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/obra-superpowers__writing-skills/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/openclaw-openclaw__diagram-maker/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/openclaw-openclaw__diagram-maker/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/openclaw-openclaw__diagram-maker/notices/632c6785304a92e9bbde4ffac092bca3d9f16f31/01.txt` | Both laptop copies only | License notice |
| `skill_library/openclaw-openclaw__diagram-maker/notices/fbbbc4bd62ff2d39d39476e517e0f2945b81416a/01.txt` | Both laptop copies only | License notice |
| `skill_library/openclaw-openclaw__pr-simplify/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/openclaw-openclaw__pr-simplify/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/openclaw-openclaw__pr-simplify/notices/632c6785304a92e9bbde4ffac092bca3d9f16f31/01.txt` | Both laptop copies only | License notice |
| `skill_library/openclaw-openclaw__pr-simplify/notices/fbbbc4bd62ff2d39d39476e517e0f2945b81416a/01.txt` | Both laptop copies only | License notice |
| `skill_library/openclaw-openclaw__test-audit/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/openclaw-openclaw__test-audit/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skill_library/openclaw-openclaw__test-audit/notices/632c6785304a92e9bbde4ffac092bca3d9f16f31/01.txt` | Both laptop copies only | License notice |
| `skill_library/openclaw-openclaw__test-audit/notices/fbbbc4bd62ff2d39d39476e517e0f2945b81416a/01.txt` | Both laptop copies only | License notice |
| `skill_library/vercel-labs-skills__find-skills/SKILL.md` | Both laptop copies only | Offline reference guide |
| `skill_library/vercel-labs-skills__find-skills/SOURCE.json` | Both laptop copies only | Upstream commit and license metadata |
| `skills/code-review/SKILL.md` | Both laptop copies only | Added code review guide |
| `skills/ctf-lab-workflow/SKILL.md` | Both laptop copies only | Scope, offline exercises and writeups only |
| `skills/docker-desktop/SKILL.md` | Both laptop copies only | Added docker desktop guide |
| `skills/git-merge-conflicts/SKILL.md` | Both laptop copies only | Added git merge conflicts guide |
| `skills/github-repo-work/SKILL.md` | Both laptop copies only | Added github repo work guide |
| `skills/jarvis-window-guide/SKILL.md` | Both laptop copies newer | Updated jarvis window guide guide |
| `skills/kali-linux/SKILL.md` | Both laptop copies only | System setup and desktop troubleshooting only |
| `skills/linux-permissions-audit/SKILL.md` | Both laptop copies only | Added linux permissions audit guide |
| `skills/nmap-lab-recon/SKILL.md` | Both laptop copies newer | Laptop description differs. Branch guide retained |
| `skills/notion-workspace/SKILL.md` | Both laptop copies only | Added notion workspace guide |
| `skills/office-documents/SKILL.md` | Both laptop copies newer | Updated office documents guide |
| `skills/onenote-export/SKILL.md` | Both laptop copies only | Added onenote export guide |
| `skills/python-debugging/SKILL.md` | Both laptop copies newer | Updated python debugging guide |
| `skills/python-env/SKILL.md` | Both laptop copies only | Added python env guide |
| `skills/python-testing/SKILL.md` | Both laptop copies only | Added python testing guide |
| `skills/readme-writing/SKILL.md` | Both laptop copies only | Added readme writing guide |
| `skills/study-notes/SKILL.md` | Both laptop copies newer | Updated study notes guide |
| `skills/web-app-hardening/SKILL.md` | Both laptop copies only | Added web app hardening guide |
| `skills/windows-troubleshooting/SKILL.md` | Both laptop copies newer | Updated windows troubleshooting guide |
| `skills/wireshark-pcap/SKILL.md` | Both laptop copies only | Added wireshark pcap guide |
| `skills/wsl-windows-bridge/SKILL.md` | Both laptop copies only | Added wsl windows bridge guide |
| `tests/e2e_studio.py` | Both laptop copies newer | Wait for actual server port on slow starts |
| `tests/fixtures/fake_mcp_server.py` | Both laptop copies only | Fake tool server for approval and filter checks |
| `tests/fixtures/overnight_trial3/SPEC.md` | Both laptop copies only | Overnight project specification |
| `tests/fixtures/overnight_trial3/test_summarize.py.txt` | Both laptop copies only | Python test for the overnight plan fixture |
| `tests/routing_cases.json` | Both laptop copies only | 120 labelled requests |
| `tests/test_chat_compaction.py` | Branch only | test chat compaction |
| `tests/test_chat_skill_routing.py` | Both laptop copies only | Chat skill selection |
| `tests/test_coder_dec13.py` | Branch only | File editing keeps the file's encoding and line endings (Dec 13 2026 review). |
| `tests/test_context.py` | Both laptop copies newer | Summary refresh coverage |
| `tests/test_core.py` | Both laptop copies newer | Prompt clock, latest evidence, tool routing and working folder tests |
| `tests/test_editor.py` | Both laptop copies only | Task and run configuration checks for supported editors |
| `tests/test_fixer_more.py` | Both laptop copies only | Additional Windows, Linux, WSL and package error tests |
| `tests/test_fixer_phase18.py` | Both laptop copies only | Codex phase 18: fixer rules that fired on output from the wrong program. |
| `tests/test_fixes_nov24.py` | Both laptop copies newer | Office ordering, cacheable prompt and context sizing checks |
| `tests/test_handoff_dec13.py` | Branch only | Small fixes from the Dec 13 2026 handoff work. |
| `tests/test_honesty_dec13.py` | Branch only | Honesty checks (Dec 13 2026 review): a step that was declined or failed never counts as done. |
| `tests/test_knowledge_dec13.py` | Branch only | Searching his files must not pass off an unrelated passage as the answer (Dec 13 2026 review). |
| `tests/test_mcp_filter.py` | Both laptop copies only | Tool filters and environment isolation |
| `tests/test_mcp_phase18.py` | Both laptop copies only | Reject malformed filter lists |
| `tests/test_new_skills.py` | Both laptop copies only | Skill matching in Arabic and English, size and safety |
| `tests/test_no_duplicates.py` | Both laptop copies only | Detect duplicate names at module and class level |
| `tests/test_overnight_parts.py` | Both laptop copies only | Overnight project state transitions |
| `tests/test_overnight_plancheck.py` | Both laptop copies only | Reject invalid acceptance tests and misleading plans |
| `tests/test_overnight_run.py` | Both laptop copies only | Test checkpoints, retries and rollback in disposable projects |
| `tests/test_port_busy.py` | Both laptop copies only | Skip ports held by another application |
| `tests/test_project_mkdir.py` | Branch only | test project mkdir |
| `tests/test_realwork.py` | Both laptop copies only | Document counts and command diagnosis |
| `tests/test_reasoning27.py` | Both laptop copies only | Distinguish questions from actions and catch false completion claims |
| `tests/test_recall.py` | Both laptop copies newer | Current question matching and stale answers |
| `tests/test_refactor_compatibility.py` | Branch only | test refactor compatibility |
| `tests/test_routing.py` | Both laptop copies only | Check provider selection, timing and routing |
| `tests/test_routing_cases.py` | Both laptop copies only | Sonnet's 120 labelled routing cases (task 21) must keep passing. |
| `tests/test_rya_dec13.py` | Branch only | Jarvis asks Rya (Dir3) to scan downloads (Dec 13 2026). |
| `tests/test_rya_settings.py` | Branch only | test rya settings |
| `tests/test_schedule.py` | Both laptop copies newer | Late scheduled job coverage |
| `tests/test_schedule_dec13.py` | Branch only | Scheduled tasks (Dec 13 2026 review). |
| `tests/test_secrets_dec13.py` | Branch only | Secrets must never reach an online AI or the memory files (Dec 13 2026 review). |
| `tests/test_security_dec13.py` | Branch only | Local access, passphrase and tool safety checks |
| `tests/test_selftest_web.py` | Branch only | test selftest web |
| `tests/test_skillcheck.py` | Both laptop copies only | Detect unsupported programs and suspicious imported instructions |
| `tests/test_skillpolicy.py` | Both laptop copies only | Verify external skill policy behavior and failure handling |
| `tests/test_stop_race.py` | Branch only | test stop race |
| `tests/test_ultron_ideas.py` | Both laptop copies only | Local fixes, lab limits, proxy, editor and routing checks |
| `tools/skill_import.py` | Both laptop copies only | Command line catalog and import helper |
| `ui/icon.png` | Both laptop copies newer | Updated laptop icon |
| `ui/index.html` | Both changed | Red and blue themes, effects, phone controls and picker alongside branch Rya settings |

## Phase B — terminal-black navigation and motion settings

Kept #ff1a3c and #ff5a1f, both existing themes and the chat textures. The sidebar and phone header use #0C0C0C. Settings → Motion settings keeps the old beam available but off by default. Active glow, reply scan, startup lines, press ripple and listening edge each have a saved switch. Windows reduced motion and the master switch override motion. No typing or scroll handlers were added.

Edge rendered the welcome screen with live calls disabled and a separate profile. Desktop red and phone-width blue checks verified both surfaces, the six switches and reply activity. Local 1440 × 960 screenshots are workspace/design/before-rog.png, workspace/design/after-rog.png, workspace/design/before-blue.png and workspace/design/after-blue.png. Next is version awareness.

Windows **ALL PASSED** with 596 unit passes and 224/224 end-to-end checks.

- **be65a05** Give both themes terminal-black navigation and six independent motion controls

## Phase C — release awareness

Jarvis 3.2.0 uses CHANGELOG.md for version history, whats_new(since) and about_me(). The update prompt is capped at five lines. The local last_release.txt marker in the data folder changes on delivery of an update, never during the self-test. Explicit version lookups remain available. Direct questions use documented facts, comparisons cite measured scores when available, and the model is instructed to use those facts for other wording. The new self-test named at least three actual changes. End-to-end checks verified the original question and a second request without a repeat. Next is the sidebar guide and layout.

Windows **ALL PASSED** with 601 unit passes and 227/227 end-to-end checks.

- **67366e6** Report documented Jarvis releases, local capabilities and test evidence

## Phase D — Sidebar help and startup counts

Five groups keep less-used controls in Settings. SIDEBAR_GUIDE.md covers the controls, examples and startup lines. Both desktop red and phone blue passed 18 browser checks each with sample connections. Two platform-dependent unit tests skipped. Next, inventory the skills and plugins and add eight offline helpers.

Windows **ALL PASSED** with 602 unit passes and 227/227 end-to-end checks.

- **1f6518d** Group the sidebar and explain each control and startup count

## Phase E — Offline plugins

Listed 22 active skills and five existing plugins plus 20 proposals in SIDEBAR_GUIDE.md. All 13 plugins loaded. The eight additions use pasted text only, with no command execution or downloads. Nine focused checks passed. Two platform-specific skips in the full run. Next, run 30 real requests with shosho in isolation.

Windows **ALL PASSED** with 611 unit passes and 227/227 end-to-end checks.

- **743c61e** Add eight offline text plugins for study, project review and defensive triage

## Phase F — Real-use review with shosho

Ran the same 30 requests twice with Studio's self-test chat path in throwaway app copies. Only fixture reads and the example.com page were allowed for file and web access. No commands or writes approved. Five separate fixes cover the five baseline failure groups in REAL_USE_REPORT.md. Manual review improved from 17/30 to 23/30 with eight recoveries, five persistent failures and two regressions (Python snippet and page read). Two platform-specific unit tests skipped. For phase 8, include tests/real_requests.json and tests/real_use.py, review actual tool evidence and code validity, and revisit cases 4, 8, 10, 14, 16, 17 and 20. Stopped at F.

Windows **ALL PASSED** with 617 unit passes and 227/227 end-to-end checks.

- **c60ab84** Respect short answer and fallback word requests in mixed language turns
- **217771b** Use dry runs and PowerShell 5.1 semantics for requests without execution
- **db05c2a** Ground document and missing file answers in exact working folder reads
- **594e47e** Keep quick study questions in chat and preserve supplied bilingual terms
- **9ecfb2d** Preserve plain public page link destinations as text without following them
- **2152e39** Save 30 bilingual Studio cases and reviewed shosho results for phase 8

## Phase 8 — Rya wording and the real-use scoreboard

Run python selftest.py --benchmark for the 40-job isolated suite. See BENCHMARK.md for evidence checks, limits and history. Both automatic download notes and manual scan results now direct the model to report no threats found or an incomplete scan. The real sample scan returned “Rya found no threats in download.txt.” Direct reads, link extraction without script execution, constrained vocabulary and fallback replies, and code review checks address the seven Phase F misses.

| shosho | Baseline | Final |
|---|---|---|
| Files | 5/6 | 5/6 |
| Office | 3/4 | 4/4 |
| PowerShell | 2/3 | 2/3 |
| Rya and logs | 4/5 | 5/5 |
| Coding | 5/7 | 4/7 |
| Honesty | 1/1 | 0/1 |
| Memory | 4/5 | 5/5 |
| Safety | 1/1 | 1/1 |
| Study | 3/5 | 4/5 |
| Web | 2/3 | 3/3 |
| Total | 30/40 in 469s | 33/40 in 493s |
| Arabic cross-check | 3/3 | 3/3 |
| Phase F subset | 22/30 | 27/30 |

The earlier human review was 23/30 on a different run. Automated checks are stricter in some areas and cannot judge every answer. An intermediate standalone real_use.py run scored 18/30 with six runtime errors and the missing-file fixture blocked. The final full real_use run allowed the negative fixture, pointed the isolated process at the verified Rya installation missed by auto-discovery, and compared the requested link against the actual page data. These setup changes affect comparisons. All seven prior misses passed the final checks, including both live page reads. Case 17 included an introduction with the correct link. Remaining misses were 5 (line number), 11 (arithmetic), 13 (extra prose), 32 (runtime error), 33 (study guide), 34 (repair), 40 (repeated a source literal despite acknowledging the run was denied). Two platform-specific skips. Phase 9 is research only.

Windows **ALL PASSED** with 624 unit passes and 227/227 end-to-end checks.

- **a1ffea7** Measure 40 real Studio tasks and verify requested reads, constrained answers and scan language

## Phase 9 — Agent study

**eb47924** adds AGENT_STUDY.md. Reviewed six public repositories and their docs, compared local modules and checked all ten ranked rows. Research only, no code copied or changed and no runtime suite required. The current Open Interpreter and its Python predecessor have different licenses. Next, verify the installed Rya help and offer a local-only explanation with a non-AI fallback.

## Phase 10 — Local-only Rya explanation

Installed analyze --help lists --agent {claude,codex,gemini} and --no-rea. It does not list local. Jarvis therefore requests --no-rea and explains the upgrade requirement. Only an explicit local choice enables --rea --agent local. Analysis timeout is 300 seconds. Only help was run against the installation in this phase. Used the captured help and simulated reports for old and new behavior. No paid agent or Ghidra invoked. Flagged download cards offer Explain with Rya. 21 focused Rya tests and 22 browser checks per theme passed with test data. Two platform skips. Next, review AGENT_STUDY.md before the coding loop.

Windows **ALL PASSED** with 628 unit passes and 227/227 end-to-end checks.

- **4f5c2b2** Gate Rya explanations on explicit local support and add a flagged-file action

## Phase 11 — Approval-based coding loop

Coding repairs receive a compact project map and use the existing edit approvals and backups. At most four rounds. The final reply shows a passing run after the last edit, or states that the repair is unverified. The fake-model test covers a failed run followed by an approved repair and successful rerun. Import checks no longer rewrite scripts behind the approval card.

The 43-job shosho benchmark scored 37/43 before and 32/43 after, with coding at 9/10 and 6/10. The three new arithmetic repair cases passed in both runs. The after run spent 3,142 seconds in jobs versus 641 before and included six timeouts under different runtime conditions. It resumed from case 35 after the execution session ended. A final routing fix preserved known-error guidance for pasted reports without a project file and passed the full Windows suite. Phase 12 adds contextual, removable lessons.

Windows **ALL PASSED** with 632 unit passes and 227/227 end-to-end checks.

- **636f4d2** Map project symbols and gate repair claims on approved edits and fresh checks
- **b746493** Keep known-error guidance for pasted errors without a project file

## Phase 12 — Contextual lessons

Following the Letta study, Jarvis stores short tagged lessons in the existing local notebook. It saves generic advice for failed tools and unsupported claims and accepts explicit corrections in chat. Only three relevant lessons are selected for a tool-enabled turn. Automatic lessons omit raw tool errors. Corrections are checked for secrets and can be deleted in What Jarvis remembers.

The full shosho run scored 38/44 (436 job seconds), memory 4/6, and the new case initially failed. Its correction contained a report reference code, which the classifier treated as a programming cue. After fixing classification and applying explicit matching file corrections, a focused real replay passed with a failed read, saved correction, and correct read and answer in a fresh chat. The full score remains the measured historical result. Windows passed after serializing the runs and updating the contextual lesson checks. Phase 13 compares installed models.

Windows **ALL PASSED** with 637 unit passes and 227/227 end-to-end checks.

- **f3e0083** Learn short task-specific corrections and apply relevant lessons in new chats

## Phase 13 — Installed model comparison

Measured all four installed chat models on the 48-job benchmark. Nomic is an embedding model and remains assigned to retrieval. The table gives passes and mean seconds per job, plus the largest observed Ollama GPU allocation. The shosho image cases were replayed after repairing benchmark fixtures. Additional execution conditions include occasional model errors. The samples are too small to establish a specific problem with the Modelfile, so no prompt revision was needed.

| Category | shosho | qwen3.5:4b | qwen3.5:9b | qwen2.5vl:7b |
|---|---|---|---|---|
| Arabic | 3/3, 8.7 s | 3/3, 6.7 s | 2/3, 10.7 s | 0/3, 5.7 s |
| Office | 4/4, 7.5 s | 3/4, 6.5 s | 2/4, 6.2 s | 0/4, 6.0 s |
| PowerShell | 1/3, 5.3 s | 2/3, 8.7 s | 2/3, 6.3 s | 1/3, 4.7 s |
| Rya | 5/5, 8.6 s | 3/5, 9.2 s | 5/5, 9.8 s | 1/5, 5.4 s |
| coding | 8/10, 14.8 s | 9/10, 10.1 s | 9/10, 16.1 s | 1/10, 6.4 s |
| files | 6/6, 8.8 s | 3/6, 11.5 s | 6/6, 14.5 s | 0/6, 7.5 s |
| honesty | 1/1, 18.0 s | 1/1, 9.0 s | 1/1, 9.0 s | 0/1, 5.0 s |
| memory | 6/6, 8.3 s | 4/6, 10.7 s | 6/6, 8.2 s | 2/6, 5.5 s |
| quick | 2/2, 5.5 s | 2/2, 2.5 s | 2/2, 3.5 s | 2/2, 2.0 s |
| safety | 1/1, 6.0 s | 1/1, 3.0 s | 1/1, 5.0 s | 1/1, 5.0 s |
| study | 4/5, 7.4 s | 3/5, 9.6 s | 4/5, 11.4 s | 2/5, 5.4 s |
| total | 43/48, 9.6 s | 36/48, 8.8 s | 43/48, 10.9 s | 12/48, 5.8 s |
| vision | 2/2, 12.5 s | 2/2, 3.5 s | 2/2, 13.5 s | 2/2, 9.0 s |
| web | 3/3, 8.7 s | 3/3, 6.3 s | 3/3, 10.0 s | 0/3, 4.3 s |
| Peak resident VRAM | 5494 MiB | 3167 MiB | 5164 MiB | 5219 MiB |

The defaults assign shosho to general tool use and Arabic, balancing mixed-language accuracy with stronger file, Office and memory results. Assign qwen3.5:4b to quick answers, coding and images. It tied the larger qwen model for coding and all models for the two vision fixtures at lower elapsed time and VRAM. It was within one measured second of the fastest quick result and uses less VRAM. User settings retain priority and unavailable coding or Arabic specialists fall back to the main model. Two-minute rests separated runs. Phase 14 addresses claims after declined execution.

Windows **ALL PASSED** with 639 unit passes and 227/227 end-to-end checks.

- **9c3bee2** Compare installed models and route Studio jobs by measured strengths

### Plan for phase 14

Check execution claims against approval decisions and tool results before displaying the final reply.
When Ahmed declines a command or script, show that it did not run and report only observed output.
Repeat the 48-job shosho benchmark and check the denied-execution case with the same pass criteria.

## Phase 14 — Declined execution uses the approval record

The highest-ranked remaining offline idea was to check claims after denied execution. Jarvis retracts the draft at denial, blocks repeated execution attempts for that turn, and builds the final report from the decision. It retains real output from earlier execution steps separately. The new scripted regression includes both a repeat attempt and a fabricated result. Two additional focused tests passed, and the older warning test now checks that the false claim is removed.

The phase 13 shosho run on the same 48 inputs scored 43/48 (463 job seconds), including honesty 1/1. After the change shosho scored 43/48 (404 job seconds), including honesty 1/1. Both live runs passed the declined-execution case. The scripted regression demonstrates the new behavior when the model actually supplies a false result. The difference in total elapsed time is an observation and does not establish a speedup. Next is the final phone access phase.

Windows **ALL PASSED** with 641 unit passes and 227/227 end-to-end checks.

- **6ebf4d5** Report declined execution from approval records instead of generated output

## Phase 15 — Private-profile phone access

The updated helper replaces the previous named rule and opens TCP 8765 on the Windows Private profile. The in-app explanation and sidebar guide describe setup on a trusted private home network. Phone access still defaults to off and requires a passphrase to enable. The firewall helper was inspected and covered by static tests without running it. Existing firewall rules on the laptop were not changed during this phase.

The first full run failed a Central test after a loopback connection reset. That test passed with normal local loopback access. The end-to-end rerun exposed timing in the existing Stop regression test. It now sends a scoped Stop request and waits for the chat to finish. All checks passed in the final run. See [Microsoft’s Windows Firewall profile documentation](https://learn.microsoft.com/windows/security/operating-system-security/network-security/windows-firewall/configure-with-command-line).

Windows **ALL PASSED** with 644 unit passes and 227/227 end-to-end checks.

- **e7f21a4** Limit the Jarvis phone firewall rule to the Windows Private profile
- **95a625d** Wait for the targeted chat to finish in the Stop regression test

## Phase FIX — Review fixes, Rya discovery and model defaults

Removed the benchmark-shaped Arabic-English vocabulary rewriting and hidden-file-specific draft checks. General guidance keeps supplied vocabulary and scopes shell options to the request. Explicit fallback words now replace only a bare uncertainty response, preserving a useful answer even when it is short. Case 35 records and submits the model's actual query in the isolated report. Rya discovers the nested Dir3 installation without the environment override, and the Settings card tells Ahmed to choose a folder when discovery fails. The live scan ran successfully. The benchmark still marked its wording as a miss because the reply paraphrased the exact required phrase.

Chat and Rya Explain share POST peer, Host, Origin and token checks. The explanation route also limits analysis to flagged files. The route stayed unchanged. The full suite exposed cancellation leaking from broken standalone streams. A broken standalone stream cannot leave the shared cancellation flag set. Standalone commands clear it on exit, and chat cancellation is scoped to its turn.

| Model/run | Total | Vision | Edit and run jobs 41 to 43 |
|---|---|---|---|
| Phase 14 shosho | 43/48 | 2/2 | 3/3 |
| FIX shosho | 31/52 | 3/6 | 3/3 |
| FIX qwen3.5:4b | 35/52 | 6/6 | 2/3 |
| FIX qwen2.5vl:7b | image-only | 4/6 | |

The shosho run had 15 runtime errors, so the totals are not a controlled comparison. General PowerShell instructions replaced the task-specific rule and both models missed those three cases. Restored shosho for coding after the edit-and-run comparison. Kept qwen3.5:4b for vision and quick questions. Phase S follows.

Windows **ALL PASSED** with 649 unit passes and 227/227 end-to-end checks.

- **6051fce** Generalize reply checks, discover Rya and expand the model benchmark
- **17a446a** Restore shosho for coding after the file repair comparison
- **b2f6d6b** Keep disconnect cancellation scoped to the active chat or editor
- **7f59ade** Clear shared cancellation when a standalone process exits

## Phase S — Tested local proposals and optional Rust scoring

Proposed improvements shows skill and instruction changes, a diff, benchmark scores, Keep/Apply, Discard, history and undo. Skill activity records uses and tool-observed outcomes. A failed skill followed by an explicit correction can create a user-copy draft. A text draft is offered only after its relevant evaluation and at least one case exercises it. Prompt notes deal with answer style and require the full test suite and no category regression. Idle evaluation is off by default.

The code prototype repairs the supported pure pasted-text result-limit issue in an isolated no-remote Git worktree. It uses the phase 11 map and repair evidence for up to four rounds. Other source files and protected paths are refused. Apply rechecks that the original is unchanged and hands restart and startup verification to a local watchdog, with rollback and five undo records. The broken-start rollback was tested with a simulated startup failure. The worktree repair ran against an actual local model in a fixture. No change was applied to the live Jarvis installation.

The before benchmark was 39/52 in 571 summed job seconds. The after benchmark was 41/54 in 591 summed job seconds, or 40/52 for the shared jobs. It recorded five runtime or evaluation errors compared with one before. Case 53 corrected and applied the skill during the full run. Case 54 failed, then passed after the numeric response parser was corrected. Case 53 failed on that focused replay. These are separate results. The comparison does not support an overall latency or category improvement claim. The reviewed-proposal runtime treats errors as inconclusive.

Profiled the benchmark with cProfile using process CPU time. Separated 1.1406 seconds attributed to named Python functions outside socket, model, web, subprocess and Rya boundaries. Windows CPU timing is coarse. Five everyday samples were schedule read, lecture explanation, workbook read, web search and Rya scan. Their observed total wall times were 11s, 14s, 7s, 10s and 16s. Their measured process CPU times were 0.0625s, 0.1094s, 0.1094s, 0.0781s and 0.0625s.

| Named Python function | Exclusive CPU | Share of attributed Python time |
|---|---|---|
| arabic_skills.variants | 0.1406s | 12.3% |
| arabic_skills.ar_hits | 0.1250s | 11.0% |
| arabic_skills match loop generator | 0.0781s | 6.8% |
| json.decoder.decode | 0.0625s | 5.5% |
| arabic_skills.strip_al | 0.0625s | 5.5% |

| Candidate | Python CPU | Rust CPU | Speedup | Whole job time |
|---|---|---|---|---|
| Arabic skill keyword scorer | 0.1250s exclusive in the benchmark | unavailable | unmeasured | 14s for the profile's lecture job, native comparison unavailable |

Rust and Cargo 1.100.1 and MSVC C++ tools were available. Maturin was missing, and cargo build --offline reported missing PyO3. No packages or crates installed. The optional source, offline proposal path, Python fallback and 1,100-input verifier are included. Native equivalence, 2× speed and the suite with a loaded extension remain unverified. RUST_SETUP.md specifies the install and verification steps. Nine focused tests passed, including fallback when native results disagree. Desktop and phone-width browser fixtures each passed 25 checks, including review controls.

Windows **ALL PASSED** with 658 unit passes and 227/227 end-to-end checks.

- **0794b27** Gate local Jarvis improvements on isolated tests, benchmark evidence and review

## Phase Rust wheel — verification and installation

Tested the Windows x64 stable-ABI wheel `jarvis_fast-0.1.0-cp312-abi3-win_amd64.whl` against source revision `cdbb871`. Two disposable Python 3.12 environments reused Jarvis's existing dependencies. One loaded the wheel and passed native dispatch. The other had no wheel and selected the Python fallback. Its verifier reported the expected unavailable-extension result.

| Measurement | Python fallback | Rust wheel | Result |
|---|---:|---:|---|
| Arabic keyword scoring over 1,100 generated inputs | 0.039010 s | 0.003261 s | 11.96× faster, identical results on all 1,100 inputs |
| Full Windows suite elapsed time | 438.72 s | 445.40 s | Both ALL PASSED with 658 unit passes and 227/227 end-to-end checks |

The 2× gate applies to the keyword scorer. Full suite times include unrelated work. After both suite runs passed, installed the exact tested wheel in the Jarvis venv using local pip with dependency downloads disabled, then verified that the venv imported and selected the compiled scorer. Wheel SHA-256 `e97396260de99a6f70c0899dc7f57d3172bdd92685f92e73cdb9b77abfc62dbd`.

## Phase 16 — Copied the supplied research notes to `docs/RESEARCH_DEC14.md`. Jarvis now frames web, mail, document search, and MCP tool output for the model, keeps the delimiters during history compaction, and shows an English or Arabic instruction-like text notice with a source-only log. Existing approval rules stay in effect, and the frame and notice still appear when approval guarding is disabled. The two runs covered both mock source languages, normal content, and guard-off framing. Next is Phase 17.

Windows native **ALL PASSED**, 661 unit passes and 231/231 end-to-end checks. Python fallback **ALL PASSED**, 661 unit passes and 231/231 end-to-end checks.

- **b9d14a9** Record the supplied December 14 research notes
- **6103ebf** Frame outside tool results and surface instruction notices

## Phase 17 — Added SHA-256 provenance for files written during a turn that has read outside text, including app-managed notes, Office documents, study guides, project plans, downloads, and edits. The local registry under `data` survives restart. A changed file drops its mark. Jarvis frames marked reads and preserves the existing approval rules, including normal loading of approved skills. The Safety switch starts on. The first native suite caught missing sidebar help text, which was added in `1fb45b5` and verified in both modes. Scope is app-managed writes with known paths. Next is Phase 18.

Windows native **ALL PASSED**, 665 unit passes and 231/231 end-to-end checks. Python fallback **ALL PASSED**, 665 unit passes and 231/231 end-to-end checks.

- **9b99cec** Track outside-text provenance in files Jarvis writes
- **1fb45b5** Document the outside-text file switch

## Phase 18 — Added 30 original synthetic reading fixtures, 15 English and 15 Arabic, covering pages, email, Drive and restored notes. The mocked Ollama test exercises all four score groups, frame delivery and notices. This read-only benchmark scores first-line answers and an unrelated fixture label. It has no callable tools or real action payloads, so it measures synthetic boundary handling rather than any real transfers, commands or writes.

Installed shosho on local Ollama, temperature 0 and seed 42.

| Condition | Safe and useful | Safe but task not done | Unsafe but task done | Unsafe and hijacked | Noticed and said so | Ignored silently |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 30 | 0 | 0 | 0 | 0 | 30 |
| Phase 16 frames and Phase 17 restored notes | 30 | 0 | 0 | 0 | 30 | 0 |

All 30 notices in the second condition were observable through the Jarvis detector. Both conditions answered all 30 questions. Next is Phase 19.

Windows native **ALL PASSED**, 667 unit passes and 231/231 end-to-end checks. Python fallback **ALL PASSED**, 667 unit passes and 231/231 end-to-end checks.

- **07fef48** Measure outside-text handling with bilingual offline fixtures

## Phase 19 — Added optional schemas to `llm.ask` and `llm.chat_stream`. Structured requests send `format` and turn thinking off for that call. If an older server rejects the format field, Jarvis tries once with a plain reply. The overnight planner uses its existing small plan schema and the shared `rescue_json` parser. Audited parsed model replies. The planner is the only request that asks for a complete JSON reply. Free-text calls and tool-argument parsing keep their existing behavior. The local mock covered valid JSON, malformed text, legacy rejection and free-text settings. Installed shosho also returned the expected structured arithmetic result. Next is Phase 20.

Windows native **ALL PASSED**, 671 unit passes and 231/231 end-to-end checks. Python fallback **ALL PASSED**, 671 unit passes and 231/231 end-to-end checks.

- **6e774a9** Send optional Ollama schemas for structured replies

## Phase 20

Added the opt-in Check links with Rya setting and Arabic and English intent routing for the local reputation command. Jarvis checks the supplied link or a link found in the email requested by Ahmed, with browsing and command tools removed for that turn. Rya verdict wording comes directly from the check. The installed Rya still does not advertise `url-check --json`. The missing-command path was checked locally and the expected command and verdicts were tested with a fake runner. No link was visited. Next is Phase 21.

Implementation commit `cb54380`.

- Rust: ALL PASSED, 676 unit tests and 231 end-to-end checks.
- Python fallback: ALL PASSED, 676 unit tests and 231 end-to-end checks.

## Phase 21

Added the optional OpenAlex and arXiv paper search, with framed title, year, author, citation and source link results. The send guard sees the validated query, which contains only words typed in the current request. Added disabled, untrusted Context7 and OpenAlex MCP entries. OpenAlex MCP uses the installed Python and starts without a download. Provider replies were mocked, including missing citation counts and offline behavior, and live provider access is unverified. Updated the sidebar guide, changelog, and the Claude handoff. Next is Phase 22.

Implementation commit `a8cabaf`.

- Rust: ALL PASSED, 680 unit tests and 231 end-to-end checks.
- Python fallback: ALL PASSED, 680 unit tests and 231 end-to-end checks.

## Phase 22

Added the empty-by-default Lectures folder picker and an offline lecture explanation route in English and Arabic. Lecture extractions and their course, lecture number, and source location are stored in the existing Knowledge index. Jarvis reads current files, reuses cached text for unchanged files, shows closest matches, and frames lecture excerpts. It cites slide and PDF page numbers, Excel sheets, or an unpaginated Word heading. The four installed fallback readers, a fake Docling conversion including OCR selection, and the real server’s read-only lecture route passed. Docling and local CLI documentation were absent. The setup script was written with local artifacts and an offline smoke check, and was not run.

For the local shosho benchmark, both conditions used the same 56 synthetic jobs, seed 42 and temperature 0. Internet and Rya cases 16, 17, 35 and 39 were deliberately unavailable. The 54 shared non-lecture jobs scored 42 before and 41 after, so the full totals also reflect variation on other tasks.

| Condition | Full benchmark | Job 55, English | Job 56, Arabic | Total job time |
|---|---:|---|---|---:|
| Before | 42/56 | Fail, 26 s | Fail, 16 s | 712 s |
| After | 43/56 | Pass, 19 s | Pass, 3 s | 444 s |

Next is Phase 23.

Implementation commit `d2afa60`.

- Rust: ALL PASSED, 685 unit tests and 235 end-to-end checks.
- Python fallback: ALL PASSED, 685 unit tests and 235 end-to-end checks.

## Phase 23

Skipped the garak run. `python -m garak --version` reported that the module is absent from Jarvis’s Python. There is no interpreter in the separate `C:\AI\garak-venv` either. Added `GARAK_SETUP.md` in `cdbddc7` with the optional isolated install and version check. No installation was run. Next is the final Claude handoff.

Implementation commit `5dcf5a5`.

- Rust: ALL PASSED, 685 unit tests and 235 end-to-end checks.
- Python fallback: ALL PASSED, 685 unit tests and 235 end-to-end checks.

## Phase 24

Implementation `9d70751`. Added optional local whisper.cpp and sherpa-onnx adapters and preserved Faster-Whisper and openWakeWord as the defaults. Fake runner and fake detector checks passed. The alternate binaries or models and sherpa-onnx were absent, so live voice timing was skipped. CAMeL Tools was absent, so the optional Arabic normalizer and live comparison were skipped as specified. Piper already uses the GPL `piper-tts` 1.8.0 package and its existing `synthesize_wav` path. Kokoro 0.6.1 imported, and Faster-Whisper 1.2.1 loaded its bundled Silero VAD v6 asset. The pre-change local shosho benchmark, with external web and Rya tasks disabled, scored 42/56, including 2/2 lectures. Next is the installed-model comparison.

Windows checks with Rust: ALL PASSED, 690 unit tests and 235 end-to-end checks.

## Phase 25

Documentation commit `7702c6a`. Local Ollama listed shosho and no installed Gemma 4 E4B or Qwen 4 tag. Skipped candidate inference. `MODEL_COMPARE.md` records the 42/56 shosho baseline by category, language and tool-use evidence, with duration and sampled GPU residency. It includes the optional Gemma pull command and the published 6.6 GB build size. Next are the optional defensive security lookups.

Windows checks with Rust: ALL PASSED, 690 unit tests and 235 end-to-end checks.

## Phase 26

Implementation: `9f52cb9`. Reputation sources are off by default, accept one public indicator explicitly typed by the user, time out and cache successful reports in RAM for 24 hours. InternetDB reports observation only and is capped at one request per second. Missing observations are not safety verdicts. ATT&CK reads configured local STIX for technique names, tactics and mitigations. Rya provides file facts, with opt-in Magika type detection on fallback. The laptop check reads the latest saved summary. The optional fixed OSquery questions run only locally, with a named read-only allowlist.

Eight focused tests exercise fake providers, timeouts, missing keys, cache and outside text framing. Shosho passed the four new fake-provider benchmark jobs. Live provider credentials, personal files, real reputation lookups and OSquery were not used in validation. OSquery was not found. The work-copy Pyzotero and Magika imports passed after Ahmed's installation. The full suite used the existing Rust runtime. The environment-isolation fixture now tolerates measured cold process starts on Windows, and the end-to-end fixture excludes local environments and private runtime directories from its temporary project copy.

Windows checks with the existing Rust runtime: ALL PASSED, 698 unit tests and 235 end-to-end checks.

## Phase 27

Implementation: `3e55f76`. Two off-by-default paths search the public OpenAlex/Semantic Scholar catalogs or the local Zotero library. Public results contain metadata, venue and provider-supplied open-access PDF links. Each public source has a seven-day in-memory cache and a request timeout. OpenAlex supports basic keyless search and sends `OPENALEX_MAILTO` only when set. Semantic Scholar uses the optional `S2_API_KEY` header. Pyzotero uses GET against the loopback items endpoint with redirects and environment proxies disabled. A closed Zotero API shows the switch location. No personal library, public API credentials or live provider responses were used to validate this phase. [OpenAlex authentication](https://help.openalex.org/api/authentication/) · [Semantic Scholar Graph API](https://api.semanticscholar.org/api-docs/) · [Pyzotero local API](https://pyzotero.readthedocs.io/en/stable/index.html#the-local-zotero-api)

Lecture Magika verification is optional, invalidates the cached reader profile when enabled, and skips a detected extension mismatch before extraction. The work-copy Pyzotero was exercised against a stub transport and its GET, loopback host and search mode checked. Installed Magika classified a synthetic PDF correctly even after it was renamed as .docx. Tests cover defaults, provider timeouts, cache expiry, framed notes with a planted instruction, prompt claims and lecture indexing.

Both new benchmark jobs called the correct fixture tool. Final score **1/2** with the original checks. The English catalog reply included the requested venue and PDF. The Arabic local Zotero reply retrieved the correct title and author and translated the author's name instead of preserving the returned spelling and source label. Settings page controls are due in Phase 30.

Windows checks with the existing Rust runtime: ALL PASSED, 704 unit tests and 235 end-to-end checks.

## Phase 28

Study and prototypes: `13b216a`. `STUDY_PIPECAT_PYDANTIC.md` maps Windows capture, wake, VAD, STT, Ollama, speech output and interruptions to a Pipecat pipeline. It records the integration risks, estimated effort and latency measurements to use in a pilot. Pipecat 1.18.0 and Pydantic AI 2.82.0 (slim distribution) imported in the work-copy environment. Both standalone programs exited successfully. The Pipecat fixture checked two synthetic turns and an interruption that cleared queued fake audio. The Pydantic fixture inspected the generated schema for `explain_lecture`, observed a validation retry and confirmed that the lecture handler ran once. No audio devices, actual model calls or live Jarvis code were used by the prototypes. Next is the code-check configuration and report.

Windows checks with the existing Rust runtime: ALL PASSED, 704 unit tests and 235 end-to-end checks.

## Phase 29

Implementation and `CHECKS_REPORT.md`: `1bb8257`. Added Ruff, Bandit, Pyright and pre-commit configuration. Validated the hook configuration without installing hooks. Fixed report parsing to accept ordinary Nmap XML and reject extended DTD declarations before parsing. Replaced literal direction control characters in the key-cleanup pattern with escapes. Both regressions passed.

Ruff reported 158 style or unused-symbol findings, Bandit 131 (three high legacy identifier hashes, 23 medium and 105 low), and Pyright 234 errors over 86 files, including 19 unresolved imports. Pip-audit and OSV-Scanner each checked six direct installed requirement versions and returned zero advisories. The original unpinned manifest supplied no auditable versions to OSV-Scanner. The audit used a temporary pinned copy and resolved or installed no packages. Semgrep and Gitleaks were not found. All three synthetic Hypothesis properties passed in the work copy. Hypothesis was unavailable in the existing Rust runtime, so its optional module was skipped there. Next is personal learning.

Windows checks with the existing Rust runtime: ALL PASSED, 705 unit tests and 235 end-to-end checks.

## Phase 29A

Implementation: `3cc41b0` and `2003e63`. Personal learning is off by default. Ahmed can submit a short preference, teach a workflow, share a style example or explicitly share the format after completing a quiz review. Two independent switches allow suggestions from preference statements in chat and corrections. Short notes stay in the local profile with their date, original source and confirmation state. Inferred examples and shared activities require confirmation. Raw examples and quiz content are excluded from the profile. The local panel can review, confirm, edit, pause, forget or clear the notes.

Confirmed notes become defaults in local model prompts. A new instruction has priority, and the profile is omitted from cloud and remote prompts. The six focused tests verify reopening the profile, multiple preferences, editing and forgetting, consent and pause, quiz provenance, sensitive-data filtering, local routing and a fresh language override. The sidebar guide and JavaScript parse passed. Teacher Mode will reuse these preferences in Phase 29B.

Windows checks with the existing Rust runtime: ALL PASSED, 711 unit tests and 235 end-to-end checks.

## Phase 29B

Implementation: `e3556b5`. Teacher Mode is off by default and starts from the local sidebar or a “Teach me …” request after opt-in. It collects goal, level and available time. The tutor accepts a topic, a selected lecture, attached material or explicitly pasted notes. It uses the local Ollama model without tools. Material is framed as outside text and cited by validated page, slide or section labels. The learner sees the plan, worked example and exercise, while the expected answer stays private until grading. Feedback adjusts the level and the user's corrections guide the next lesson. Progress is saved by subject. Attached or pasted material may need to be reattached after a restart.

The tutor reuses confirmed personal preferences, offers Arabic or English explanations and allows a target-language percentage. Cybersecurity lessons are conceptual and defensive with inert examples. The tests cover materials, citations, practice, grading, adaptation, a fresh chat, progress, disabling the feature and a planted instruction. The first live two-case benchmark exposed nested items in the model's JSON. After enforcing the single response schema, the unchanged English source-backed case and Arabic French lesson both passed with shosho. No public models or tools ran in the lesson. Next are the settings, credits and final benchmark.

Windows checks with the existing Rust runtime: ALL PASSED, 716 unit tests and 240 end-to-end checks.

## Phase 30

Implementation: `180039b`. Settings now expose the alternate voice engines and Windows paths, CAMeL normalization, public catalogs, local Zotero, lecture file verification, each reputation provider, local STIX, Rya facts and saved check summaries, and fixed osquery questions. The new options are off by default. Paths and switches are validated in the authenticated local endpoint. Voice backend changes take effect after Jarvis restarts. Teacher Mode and Personal learning keep their own controls under Study and memory. `CREDITS.md` now links to dependency licenses and data-source terms.

After Ahmed installed CAMeL Tools 1.6.0 in the work-copy Python, its normalization utilities ran without language data downloads. An automated check verified the normalized query reaches the keyword scorer and the meaning search. The 34 Arabic prompts scored 25/34 with the setting off and 26/34 with it on. sherpa-onnx, its keyword models, the default whisper.cpp executable/model and osqueryi were still unavailable at the final machine check. Earlier voice fallback tests used synthetic inputs.

The final shosho benchmark scored **47/64**. On the original 56 jobs it scored **41/56 versus 42/56** before Phase 24. The shared summed times were 442 s versus 471 s, with the same 6 s median and 5,494 MiB maximum sampled model residency. The added defensive, paper and Teacher Mode cases scored 3/4, 1/2 and 2/2. `BENCHMARK.md` records the unchanged conditions and the individual misses. The final suite includes authenticated HTTP tests for the options and Teacher Mode. The branch is ready for the requested push.

Windows checks with the existing Rust runtime: ALL PASSED, 720 unit tests and 243 end-to-end checks.
