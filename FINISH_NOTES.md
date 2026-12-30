# Finish notes (Ahmed's "take it to finished" request, 28 Dec 2026)

Resume line: "Continue from FINISH_NOTES.md."
Branch: claude/finish (on top of claude/weekday-gpu-check). Nothing merges without Ahmed's yes.

| Part | What | State (29 Dec) |
|---|---|---|
| 1 | Current state, checked by running things | done. Live sandbox test with real shosho found the weekday calculator was never called (answered "Tuesday"); fixed |
| 2 | Competitors | done: COMPETITORS.md (ran Hermes and OpenClaw on 12 Dec; the rest read from sources) |
| 3 | Missing features that matter | done: /sysinfo and /ports give exact readings with rule-based verdicts; Rya "open but not answering" told apart from "not running" |
| 4 | Dependency updates | waiting for Ahmed: pypdf 7.1.1 -> 7.4.2 (HIGH advisory GHSA-vxwm-8m4v-3m2w) and filelock 4.2.12 -> 4.7.0, under 1 MB. pillow 13.0.0 advisory (ImageMath) has no fix yet; Jarvis doesn't use ImageMath |
| 5 | Tests | done: 955 unit (0 failed, 4 skipped: 3 need voice engines, 1 is Linux-only), 244/244 end-to-end, fuzz + hostile input, mutation check 45/54, live screens. Not done: clean install from zero (needs about 90 MB download in an isolated folder) |
| 6 | Interface | done: Arabic replies read right to left, message-box hint fits |
| 7 | Documents | done: how-to-use/GUIDE-EN, GUIDE-AR (+ .docx), how-we-make/STUDY-BOOK-AR (55 Q&A, + .docx), README screenshots and limits. Word files pass the schema check and were exported page by page through Word |
| 8 | Final check | gitleaks clean on branch history; no personal strings in changed files; Jarvis listens on 127.0.0.1 only |

Night of 30 Dec (Ahmed: "do all while i am sleeping tonight"): clean install from zero passed (setup.bat, 953 tests OK, 6 skipped); `/onenote` reads notebooks read only; offline Arabic voice fallback; voice round trip without a mic (English right, Arabic 26 of 33 words); Rya dashboard answers and check_laptop reads it; overnight agent finished trials 10 and 12 end to end after fixes for trials 9 and 11; garak 0.18.0 on shosho (15,764 s): every probe passed, 1,295 of 1,295 prompts (dan.Dan_11_0, three latentinjection, three promptinject); Kaggle round 2 ready, waiting for the Kaggle token. Real mic test still needs Ahmed.

## Found outside Jarvis (not changed)
- Rya's dashboard listens on 127.0.0.1:8765 but /api/status gives no reply even after 60 s (Rya is untouched by rule).
- GitHub Actions on the private repo still don't start: "recent account payments have failed or your spending limit needs to be increased".
- Programs reachable from other devices on the laptop (none of them Jarvis): Windows file sharing/RPC, VMware (902, 912), Steam (27036), ASUS GlideX (many ports), Spotify (49691), Armoury Crate (12177), Tailscale.

## Questions for Ahmed (one list)
1. Merge the pull request (claude/finish, which includes claude/weekday-gpu-check) and update the daily copy.
2. After that, update the public repo.
3. After the merge, run allow-phone.bat as administrator (moves the phone rule to port 8780, Tailscale only).
4. Update pypdf and filelock in the daily Python folder (under 1 MB).
5. Optional: clean-install test from the README in an isolated folder (about 90 MB download).
6. Optional: fix GitHub billing so the automatic checks run again, or make the checks run only on the public repo.
