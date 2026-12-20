---
name: github-repo-work
description: "Work on Ahmed's GitHub repo: what did I change (git status, diff), read, edit, test, commit, pull and push changes (never force)"
---

# Working on a repo: read, edit, commit, push

## Quick answer
- **"What did I change?":** run `git status`, then `git diff` (and `git diff --stat`), and report the real output. `list_files` hides the `.git` folder, so never decide "there is no repo" from list_files; `git status` tells you ("not a git repository" means there is none).
- **SSH key for GitHub (push without a password):** Windows 10/11 already have the OpenSSH client, so install nothing. (1) `ssh-keygen -t ed25519 -C "your_email@example.com"` (Enter for the default path; a passphrase is optional). (2) Admin PowerShell, once: `Get-Service ssh-agent | Set-Service -StartupType Automatic`, then `Start-Service ssh-agent`; then `ssh-add $env:USERPROFILE\.ssh\id_ed25519`. (3) Copy the PUBLIC key: `Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub | Set-Clipboard`. (4) On github.com: Settings → SSH and GPG keys → New SSH key, paste, save. (5) Test: `ssh -T git@github.com` (answer yes once; it greets him by user name). (6) Use SSH for the repo: `git remote set-url origin git@github.com:OWNER/REPO.git`. Never share or upload the private key (`id_ed25519` without `.pub`).
- **Commit:** `git add -- file1 file2` (exact files, never `-A` or `.`), then `git commit -m "Short imperative message"`, then `git log -1 --stat`. Three separate run_command calls; a declined or failed step is NOT done.
- **Push rejected ("non-fast-forward", "tip of your current branch is behind"):** the remote has new commits you don't have (someone else pushed, or you pushed from another PC). Get them first: `git pull --rebase origin BRANCH` (or `git fetch` then `git merge origin/BRANCH`), fix any conflicts, run the tests, then `git push origin BRANCH` again.
- **Don't use `--force`:** a force push overwrites the remote branch and can delete other people's commits for good. Only consider `--force-with-lease`, on his own branch, if Ahmed explicitly asks and understands that.
- Before pushing: `git remote -v`, `git branch --show-current`, `git log origin/BRANCH..HEAD --oneline`, and tell Ahmed what goes to which repo and branch.

Commands run in PowerShell through run_command, one git command per call (no `&&`); Ahmed approves each. Offline: clone, pull, push and the `github` tool need the internet; say so and keep working locally (a commit is safe on his laptop).

## 1. Find or get the repo
- On disk? `git status --short --branch` in its folder.
- Which repo? `github` with `repos`, then `repo` (shows the default branch). Not connected: Accounts in the sidebar.
- To edit a copy: `git clone https://github.com/OWNER/REPO.git repos\REPO`. Never put a token in a URL, command or file; if Git asks for sign-in, Ahmed finishes it in the window.
- Don't use `get_repo` for a repo he will edit: it downloads a zip with no `.git`.

## 2. Read and plan
`list_files`, then `read_file` README.md and the main files. Secret files (`.env`, keys) are blocked: leave them. Quick look without cloning: `github` with `read_file` (`path`, `ref`). Give a short numbered plan (files, changes, why) and wait for his OK unless he said go ahead. For anything bigger than a typo, branch first: `git switch -c short-name`.

## 3. Edit and test
`edit_file` in small steps (copy the SEARCH text exactly). Tests: a `tests` folder, `pytest.ini` or `test_*.py` → `python -m pytest`, or `python -m unittest`. Report the real result; no tests: say so.

## 4. Check before committing
`git status --short`, `git diff` (`--stat` first if long). Secrets: no `.env`, `.pem`, `.key`, `id_rsa`, `cloud.json`, and no `api_key`, `password`, `token` or `AIza` in the changes; if found, stop and tell Ahmed (a committed key must be revoked at its provider). "Please tell me who you are": ask him for name and email; don't invent them.

## 5. Push only when he asks
`git push origin BRANCH` (first push of a new branch: `git push -u origin BRANCH`). Rejected: follow the quick answer above. Never `git reset --hard`, `git clean -fd` or `git branch -D` unless he asks for exactly that.

## 6. Pull request, issue, tiny fix
No pull request action: after a branch push, give `https://github.com/OWNER/REPO/pull/new/BRANCH`. `github` can `create_issue` or `comment` (he approves the text). `github` `write_file` commits one file straight to the repo (default branch unless `ref`); only if Ahmed asks.
