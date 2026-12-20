---
name: git-merge-conflicts
description: "Fix git merge, rebase or pull conflicts (a conflict, CONFLICT markers) and unrelated histories: read both sides, stage only the fixed files"
---

# Git merge conflicts

## Quick answer (when Ahmed asks HOW, give these steps in the reply; don't stop to run git status first)
Always tell him the way out too: `git merge --abort` (or `git rebase --abort`) puts everything back to before the merge started.

1. `git status`: files under "Unmerged paths" have conflicts; it also says whether a merge or a rebase is in progress.
2. Open each file and find the conflict markers:
   ```
   <<<<<<< HEAD
   the current branch's version
   =======
   the other branch's version
   >>>>>>> other-branch
   ```
   Keep one side, both, or a mix, and delete all three marker lines (`<<<<<<<`, `=======`, `>>>>>>>`).
3. `git diff --check` must print nothing (no markers left). Run the tests if there are any.
4. `git add -- FILE` for each fixed file (only those; never `git add .` or `-A`), then `git status` again.
5. Finish. A merge finishes with `git commit` (or `git merge --continue`). A rebase continues with `git rebase --continue`; it may stop again at the next commit, so repeat from step 1.
6. Give up and go back to the start: `git merge --abort` or `git rebase --abort`.

**"refusing to merge unrelated histories":** the two histories share no common commit (a local `git init` plus a GitHub repo made with a README). First check it is really the same project: `git remote -v` (right URL?), `git fetch`, then `git log --oneline -3` and `git log --oneline -3 origin/main`. If he agrees: `git pull origin main --allow-unrelated-histories`, then fix the README / .gitignore conflicts with the steps above. Wrong repo: stop. Never force-push past it.

**Rebase swaps the sides:** during `git rebase main`, "ours" / HEAD is `main` (the branch you rebase onto), and "theirs" is your own commit being replayed. In a merge it is the opposite: ours is your current branch, theirs is the branch being merged in. `git checkout --ours/--theirs -- FILE` follow the same swap.

## Working in his repo with tools
Use run_command (PowerShell, one command per call, no `&&`). Look first, change second. Never stage everything (`add .` or `-A`), never throw work away with a hard reset, `checkout .` or `clean`, and never force-push. Don't commit, continue a rebase or push unless Ahmed asked.
- See: `git status`; `git diff --name-only --diff-filter=U` lists only the conflicted files. Note other uncommitted changes too.
- Read: read_file each conflicted file. With `merge.conflictStyle zdiff3` there is also a `|||||||` part with the original text. `git log --merge -p -- FILE` shows the commits from both sides; `git show :1:FILE` (ancestor), `:2:` (ours), `:3:` (theirs).
- Explain per conflict, in plain English, what each side changed and what you suggest. If you can't tell what was meant (logic, config, data files), ask him. Don't guess.
- Resolve with edit_file: replace the whole block, marker lines included. Binary files can't be merged: ask, then take one side with `git checkout --ours -- FILE` or `--theirs` (remember the rebase swap).
- Then steps 3 to 5 above.

## Aborting safely
An abort may not restore changes that were uncommitted when the merge started, so before any merge or pull ask Ahmed to commit or stash them. `git rebase --skip` drops the commit being replayed; use it only if he says so.

## Pull conflicts
`git pull` is a fetch plus a merge (or a rebase if `pull.rebase` is set). To look first: `git fetch`, then `git log --oneline 'HEAD..@{u}'` (quoted, or PowerShell reads `@{` as a hashtable). `git pull --ff-only` refuses when the branches have diverged; then ask Ahmed whether to merge or rebase. Don't change his git config.

SOURCES: git-scm.com/docs: git-merge, git-rebase, git-diff, git-pull, git-checkout.
