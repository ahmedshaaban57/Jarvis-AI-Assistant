---
name: code-review
description: Review the changes in a repo, a branch or a pasted diff (git diff) before you commit: read the files, list real bugs first with file:line, then small cleanups; read-only, never edit without Ahmed's OK
---

# Review a change

## Quick answer
1. Get the change. In a repo: `git diff` (uncommitted), `git diff --staged` (staged), or `git diff BASE...HEAD` for a branch, where BASE is the branch it will merge into (check with `git branch -a` or ask; don't assume main). Pasted diff: use it as given. No diff and no repo: ask what to review, or read the files he names.
2. Read enough to judge it. A diff shows the changed lines, not the function around them. `read_file` each changed file so you see the whole function, the imports, and how the changed code is called. Don't review from the diff alone.
3. Report in two lists, bugs first:
   - **Bugs** (most serious first), each as `file:line - what breaks and when`. A bug is something that gives a wrong result, crashes, loses data, or opens a security hole.
   - **Cleanups** (optional), each one line: naming, dead code, a missing test, a clearer way.
4. Change nothing. Offer to fix the top items, then wait for his OK. Only after a yes, use `edit_file` in small steps (and the github-repo-work skill to commit).

Commands run in PowerShell through run_command, one per call; Ahmed approves each. Line numbers come from the diff's `@@` headers or from `read_file`; never guess them.

## What to look for (in order)
1. **Correctness:** off-by-one, a wrong or flipped condition, `=` vs `==`, the wrong variable, an unhandled None/empty/zero, a loop that never ends or never runs.
2. **Error handling:** an exception that is swallowed, a file or network call with no failure path, a `return` missing so the function falls through.
3. **Security** (he is a security student, so weigh this): a secret or key hardcoded or printed, a password logged, SQL or a shell command built by string concatenation (injection), `eval`/`exec`/`pickle` on input, a path built from input with no check (traversal), `verify=False` on TLS, a weak hash (md5/sha1) for a password.
4. **Resource and data:** a file or socket not closed (prefer `with`), a mutable default argument, a shared list or dict mutated, an integer or money value held as float.
5. **Tests:** does a changed function have a test? If not, say which case to add (the bug you found is a good first test).

## How to say it
- Quote the smallest line that shows the problem, then say what input makes it go wrong. "Looks fine" for a line is not a review; say why.
- Separate "this is a bug" from "I would write it differently". Don't drown a real bug in style notes.
- If the change is large, review the riskiest file first and say you did, rather than rushing all of it.
- If you are not sure a line is wrong, say so and say what you'd check, instead of guessing.

## Pitfalls
- Don't trust a comment or a commit message about what the code does; read the code.
- A green test suite is not proof the change is correct; the test may not cover the new path.
- Don't rewrite his style to your taste. Match the file's existing style.
- Generated files, vendored libraries and lockfiles: skip them, say you skipped them.
