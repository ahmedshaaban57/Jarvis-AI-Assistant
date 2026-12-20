# Publish checklist (for Ahmed)

Making Jarvis public is your decision. Nothing here has been done for you.

## Why a separate public copy

The private repo's history contains `_deploy/USER.md` (your personal notes, added 27 Nov) and an
email address in an old test (now replaced on claude/final-review, but still in history). History is not
rewritten. Instead, a clean copy with one fresh commit is prepared at `C:\AI\Jarvis-public`.

## Steps

1. Answer the licence question (see FINAL_REVIEW.md, "Licence"). The LICENSE file changes only after your yes.
2. Open `C:\AI\Jarvis-public` and skim README.md, SECURITY.md and CREDITS.md.
3. Create a NEW empty public repo on GitHub yourself (for example `Jarvis-Studio`). Don't make the
   existing private `Jarvis` repo public: its history has the personal files above.
4. In `C:\AI\Jarvis-public`, run:
   ```powershell
   git remote add origin https://github.com/ahmedshaaban57/Jarvis-Studio.git
   git push -u origin main
   ```
5. On GitHub: add a description, topics (`local-ai`, `ollama`, `voice-assistant`, `windows`, `arabic`,
   `cybersecurity`, `python`), and turn on **Private vulnerability reporting** (Settings > Security).
6. Pin the repo on your profile (Profile > Customize your pins).
7. Make a release: Releases > Draft a new release > tag `v3.6.0`, paste the 3.6.0 section of CHANGELOG.md.
8. Add screenshots to README.md (main window, Teacher Mode, Optional features). Use a fresh chat with no
   personal content.
9. Optional: post about it on LinkedIn using Jarvis's post draft (LinkedIn screen), pasted by you.

## Before every later public push

- Run `gitleaks git --redact` in the folder and make sure it finds nothing.
- Never commit config.json, cloud.json, data\, workspace\, voices\, models\, venv\ or _deploy\USER.md.
