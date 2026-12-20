---
name: publish-to-github
description: Put a project (like Jarvis Studio itself) on GitHub safely, without uploading secrets, keys or private data.
---

# Publishing a project to GitHub safely

Ahmed's GitHub username is ahmedshaaban57.

## Before the first commit
1. Check `.gitignore` exists and lists secrets and private folders. For Jarvis: cloud.json,
   data/, workspace/, models/, voices/, venv/.
2. Look for secrets in the files: `Select-String -Path *.py,*.json,*.md -Pattern "api_key|password|token|AIza|sk-" -List`
   Anything real must be removed or moved to an ignored file first.
3. `git init` then `git add -A` then `git status`: read the list. Nothing private may be in it.

## First push
1. `git commit -m "First version"`
2. With the GitHub CLI (winget install GitHub.cli, then `gh auth login` once):
   `gh repo create PROJECT-NAME --public --source . --push`
   Use `--private` first if unsure; it can be made public later.

## If a secret was pushed by mistake
Deleting the file is not enough: it stays in the history. Revoke the key at its provider
first (for Gemini: aistudio.google.com, delete the key), then make a new one.

## Make it look like his own work
- A README.md that explains what it does, screenshots, how to install.
- LICENSE (MIT is simple) and CREDITS.md naming the projects that inspired it.
