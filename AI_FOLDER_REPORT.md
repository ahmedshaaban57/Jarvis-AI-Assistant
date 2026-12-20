# What is in C:\AI (read-only inventory, 18 Dec 2026)

Nothing was moved or deleted. Sizes are on-disk file totals.

| Folder | Size | What it is | Advice |
|---|---:|---|---|
| JarvisStudio3\codex-finish-dec13 | 1.98 GB | Codex's work copy (branch codex/finish-dec13, includes venv) | keep, Codex is still working |
| JarvisStudio3\jarvis | 1.27 GB | daily Jarvis (port 8765, no git) | keep, never touch |
| JarvisStudio3\rea_work | 1.09 GB | REA reverse-engineering work, git, last commit 12 Dec | keep if REA work continues; else archive |
| garak-venv | 1.51 GB | garak installed (Python 3.13) for the phase 23 AI-safety scan | keep if you want the garak test; else delete to free 1.5 GB |
| JarvisStudio3\dev_rebuild | 0.13 GB | older rebuild of the overnight agent, git, 1 uncommitted file, no remote | archive |
| JarvisStudio3\dev | 0.01 GB | durable dev copy (overnight agent), git, pushed, last commit 17 Dec | keep |
| JarvisStudio3\dev_old_corrupt | small | old broken copy, git, pushed (nothing unique) | delete candidate |
| JarvisStudio3\cloud_repo | 0.01 GB | cloud snapshot repo, pushed, 17 Dec | keep |
| JarvisStudio3\docs_git | small | docs snapshots 12 Dec, git, no remote | archive |
| JarvisStudio3\_backup_2026-12-06 | small | single-file backups from 6 Dec | delete candidate (Codex's branch has all of it) |
| JarvisStudio3\backups | 0.01 GB | pre-deploy and safety backups; also `gh_login.txt` (280 bytes) | keep; `gh_login.txt` may hold a GitHub login: move it somewhere private or delete it if it's old (I did not open it) |
| JarvisStudio3\drafts, overnight_trials, audit | small | drafts, trial logs, audit reports | keep (small) |
| JarvisStudio3\review-runs | small | my test worktrees and logs for this review | delete after the review |
| JarvisStudio3\claude-final-review | small | this review's worktree | keep until merged |
| _archive, Reports | 0.05 GB | archived notes and the sorted report folders | keep |
| agent_bridge, .codex, .gemini, .agents | tiny | agent settings and the review-room bridge | keep |

Biggest possible saving: garak-venv (1.5 GB) and rea_work (1.1 GB) if those projects are done.
Safe small cleanup: dev_old_corrupt, _backup_2026-12-06, review-runs (after the review).
