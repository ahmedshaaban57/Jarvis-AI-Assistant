"""GitHub for Ahmed, through the official GitHub CLI (gh) and git.

Off by default (Settings > Optional features > GitHub). Jarvis never asks for, reads or stores a GitHub
password or token: `gh auth login` keeps the login in Windows Credential Manager.

Every public step (push, new repo, issue, pull request, comment, release) is a *plan* that shows exactly
what will run. It runs only after Ahmed presses Approve for that one plan: one Approve covers one action,
there is no "always allow", and an approval token works once.

Hard blocks live in `check()` below, not in a prompt: never push to Jarvis main or Rya's main/cloud-dev
(or any repo's default branch), never force-push, never merge, never delete a branch or repo, never change
repo settings or visibility. A secret scan runs before every push and blocks it on any hit. Tokens are
scrubbed from everything this module returns or logs.
"""

import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

from . import secretscan

OWNER = "ahmedshaaban57"
# Branches that are never pushed to, whatever the default branch says. Rya's cloud-dev syncs to Ahmed's
# live antivirus within about an hour, so a bad push there breaks his protection.
PROTECTED = {"dir3": {"main", "master", "cloud-dev"}, "jarvis": {"main", "master"}}
ALWAYS_PROTECTED = {"main", "master"}
TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")
SECRET_SHAPES = re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9_-]{20,}|"
                           r"\bAKIA[0-9A-Z]{16}\b|BEGIN [A-Z ]*PRIVATE KEY")
NEVER_COMMIT = re.compile(r"(?i)(^|/)(config\.json|cloud\.json|\.env(\..*)?|_deploy/USER\.md|"
                          r"(data|workspace|venv|voices|models)/.*|.*\.(pem|key|pfx|p12))$")
BRANCH = re.compile(r"^(?!.*\.\.)(?!.*//)(?!/)(?!.*/$)[A-Za-z0-9._/-]{1,80}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}(/[A-Za-z0-9_.-]{1,100})?$")
APPROVAL_TTL = 600
SETUP = ("GitHub isn't set up yet. Install the official GitHub CLI yourself:\n"
         "  winget install --id GitHub.cli\n"
         "(recent Windows installers are about 14-18 MB; the exact size is on "
         "https://github.com/cli/cli/releases), then sign in yourself with:\n  gh auth login\n"
         "Jarvis never asks for your GitHub password or token; gh keeps the login in Windows Credential Manager.")
BLOCKED = "Blocked: Jarvis never does this on GitHub."
TEXT_FLAGS = {"--title", "--body", "--notes", "--description", "-t", "-b", "-n"}


class Blocked(ValueError):
    pass


def scrub(text):
    """Remove GitHub tokens from text before it is shown or logged."""
    return TOKEN.sub("[removed token]", text or "")


def _repo_name(repo):
    return (repo or "").split("/")[-1].lower()


def protected(repo, branch, default_branch=""):
    name = _repo_name(repo)
    names = set(ALWAYS_PROTECTED) | PROTECTED.get(name, set())
    if default_branch:
        names.add(default_branch)
    return branch.lower() in {n.lower() for n in names}


def check(args):
    """Hard blocks on the exact command line, whatever asked for it. Raises Blocked."""
    words = [str(a) for a in args]
    low = [w.lower() for w in words]
    # Free text (titles, bodies, notes) is never read as a flag.
    flags = [w for i, w in enumerate(low) if i == 0 or low[i - 1] not in TEXT_FLAGS]
    if any(w in ("--force", "-f", "--force-with-lease", "--mirror", "--delete", "-d", "--prune") or
           w.startswith("--force") or (low[:2] == ["git", "push"] and (w.startswith("+") or ":+" in w))
           for w in flags[1:]):
        raise Blocked(BLOCKED + " (force, mirror or delete)")
    if low[:1] == ["git"]:
        if low[1:2] == ["push"]:
            refspec = words[-1]
            if refspec.startswith(":"):
                raise Blocked(BLOCKED + " (delete a branch)")
            return
        if low[1:2] in (["merge"], ["rebase"], ["reset"], ["clean"], ["branch"]) and "-D" in words:
            raise Blocked(BLOCKED)
        if low[1:2] in (["merge"], ["rebase"]):
            raise Blocked(BLOCKED + " (merge)")
        return
    if low[:1] != ["gh"]:
        raise Blocked("Only git and gh run here.")
    sub = low[1:3]
    if low[1:2] == ["api"]:
        raise Blocked(BLOCKED + " (raw API calls)")
    if sub in (["pr", "merge"], ["repo", "delete"], ["repo", "edit"], ["repo", "rename"], ["repo", "archive"],
               ["repo", "unarchive"], ["release", "delete"], ["issue", "delete"], ["secret", "set"],
               ["secret", "delete"], ["variable", "set"], ["auth", "token"], ["auth", "logout"], ["ruleset", "delete"]):
        raise Blocked(BLOCKED + f" ({' '.join(words[1:3])})")
    if any(w in ("--visibility", "--public", "--internal", "--admin", "--auto", "--delete-branch") for w in flags):
        raise Blocked(BLOCKED + " (visibility, admin, auto-merge or branch delete)")
    if sub == ["repo", "create"] and "--private" not in flags:
        raise Blocked("New repos are always private.")


def run_gh(args, cwd=None, timeout=60):
    """The real runner. Tests pass a fake one instead; no test reaches GitHub."""
    check(args)
    exe = shutil.which(args[0])
    if not exe:
        return 127, SETUP if args[0] == "gh" else "git isn't installed."
    try:
        out = subprocess.run([exe, *args[1:]], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, scrub(str(exc))
    return out.returncode, scrub((out.stdout or "") + (out.stderr or ""))


def secret_scan(paths_and_text, gitleaks=None):
    """Scan the text that would be pushed. Returns a list of findings (file and kind, never the value)."""
    found = []
    for path, text in paths_and_text:
        if NEVER_COMMIT.search(path.replace("\\", "/")):
            found.append(f"{path}: personal or secret file")
            continue
        if SECRET_SHAPES.search(text or ""):
            found.append(f"{path}: looks like a key or token")
        elif secretscan.find(text or ""):
            found.append(f"{path}: looks like a password or private number")
    if gitleaks:
        found.extend(gitleaks())
    return found


class GitHub:
    def __init__(self, runner=run_gh, owner=OWNER, clock=time.time):
        self.run = runner
        self.owner = owner
        self.clock = clock
        self.plans = {}

    # ---- read-only ------------------------------------------------------------------------------
    def _out(self, args, cwd=None):
        code, out = self.run(args, cwd=cwd) if cwd else self.run(args)
        if code == 127:
            raise RuntimeError(SETUP)
        if code:
            raise RuntimeError(scrub(out).strip()[:600] or "gh failed.")
        return scrub(out)

    def status(self):
        code, out = self.run(["gh", "auth", "status"])
        if code == 127:
            return {"ready": False, "text": SETUP}
        return {"ready": code == 0, "text": scrub(out).strip()[:400] or ("Signed in." if code == 0 else
                                                                        "Run `gh auth login` yourself.")}

    def repos(self):
        return self._out(["gh", "repo", "list", self.owner, "--limit", "100",
                          "--json", "name,visibility,defaultBranchRef,updatedAt,isFork"])

    def overview(self, repo):
        self._repo(repo)
        return {"branches": self._out(["git", "ls-remote", "--heads", f"https://github.com/{self._full(repo)}.git"]),
                "prs": self._out(["gh", "pr", "list", "--repo", self._full(repo), "--json", "number,title,headRefName,state"]),
                "issues": self._out(["gh", "issue", "list", "--repo", self._full(repo), "--json", "number,title,state"])}

    def unpushed(self, folder):
        """Local work that isn't on GitHub yet: uncommitted files, and commits ahead of (or without) upstream."""
        folder = str(Path(folder))
        changed = self._out(["git", "-C", folder, "status", "--porcelain"])
        branches = self._out(["git", "-C", folder, "for-each-ref", "--format=%(refname:short)|%(upstream:short)|%(upstream:track)",
                              "refs/heads"])
        rows = []
        for line in branches.splitlines():
            name, upstream, track = (line.split("|") + ["", ""])[:3]
            if not upstream:
                rows.append(f"{name}: not on GitHub")
            elif "ahead" in track:
                rows.append(f"{name}: {track.strip('[]')} (not pushed)")
        return {"uncommitted": [l for l in changed.splitlines() if l.strip()], "branches": rows}

    # ---- plans ----------------------------------------------------------------------------------
    def _full(self, repo):
        return repo if "/" in repo else f"{self.owner}/{repo}"

    def _repo(self, repo):
        if not isinstance(repo, str) or not REPO.match(repo):
            raise ValueError("Choose one of your repos.")
        if "/" in repo and repo.split("/")[0].lower() != self.owner.lower():
            raise Blocked("Jarvis only works on your own repos.")

    def _plan(self, kind, summary, steps):
        for args, _cwd in steps:
            check(args)
        token = secrets.token_urlsafe(16)
        self.plans[token] = {"kind": kind, "summary": summary, "steps": steps, "at": self.clock()}
        return {"approval": token, "kind": kind, "summary": summary,
                "commands": [" ".join(scrub(str(a)) for a in args) for args, _ in steps]}

    def plan_push(self, folder, repo, branch, files_text=(), default_branch="", gitleaks=None):
        """Push the current local work to a NEW branch. Never main/default, never force."""
        self._repo(repo)
        if not isinstance(branch, str) or not BRANCH.match(branch):
            raise ValueError("Use a simple new branch name, like claude/fix-voice.")
        if protected(repo, branch, default_branch):
            raise Blocked(f"Blocked: Jarvis never pushes to {branch} of {repo}. Pick a new branch name.")
        found = secret_scan(files_text, gitleaks)
        if found:
            raise Blocked("Not pushed: the secret scan found " + "; ".join(found[:8]))
        remote = self._out(["git", "-C", str(folder), "ls-remote", "--heads", "origin", branch]).strip()
        if remote:
            raise Blocked(f"{branch} already exists on GitHub. Pick a new branch name (Jarvis never overwrites one).")
        steps = [(["git", "-C", str(folder), "push", "origin", f"HEAD:refs/heads/{branch}"], None)]
        return self._plan("push", f"Push the current work in {folder} to a NEW branch {branch} of "
                                  f"{self._full(repo)}. Nothing else changes.", steps)

    def plan_repo(self, name, description=""):
        self._repo(name)
        args = ["gh", "repo", "create", f"{self.owner}/{name}", "--private"]
        if description:
            args += ["--description", description[:300]]
        return self._plan("repo", f"Create a new PRIVATE repo {self.owner}/{name}.", [(args, None)])

    def plan_issue(self, repo, title, body):
        self._repo(repo)
        title, body = _text(title, 200), _text(body, 6000)
        return self._plan("issue", f"Open an issue in {self._full(repo)}: {title}",
                          [(["gh", "issue", "create", "--repo", self._full(repo), "--title", title, "--body", body], None)])

    def plan_pr(self, repo, branch, base, title, body, issue=None):
        self._repo(repo)
        if not BRANCH.match(branch or "") or not BRANCH.match(base or ""):
            raise ValueError("Choose the branch and the base branch.")
        title, body = _text(title, 200), _text(body, 12000)
        if issue:
            body = f"Fixes #{int(issue)}\n\n" + body
        args = ["gh", "pr", "create", "--repo", self._full(repo), "--head", branch, "--base", base,
                "--title", title, "--body", body]
        return self._plan("pr", f"Open a pull request {branch} -> {base} in {self._full(repo)}: {title}. "
                                f"It is not merged.", [(args, None)])

    def plan_comment(self, repo, number, body):
        self._repo(repo)
        body = _text(body, 6000)
        return self._plan("comment", f"Comment on #{int(number)} in {self._full(repo)}.",
                          [(["gh", "pr", "comment", str(int(number)), "--repo", self._full(repo), "--body", body], None)])

    def plan_release(self, repo, tag, notes):
        self._repo(repo)
        if not re.match(r"^v?\d+(\.\d+){0,3}[A-Za-z0-9.-]*$", tag or ""):
            raise ValueError("Use a version tag like v3.6.0.")
        return self._plan("release", f"Create a DRAFT release {tag} in {self._full(repo)} (you publish it on GitHub).",
                          [(["gh", "release", "create", tag, "--repo", self._full(repo), "--draft",
                             "--notes", _text(notes, 12000)], None)])

    def approve(self, token):
        """Run one approved plan. The token works once and expires after ten minutes."""
        plan = self.plans.pop(token, None) if isinstance(token, str) else None
        if not plan:
            return {"ok": False, "text": "That approval has expired or was already used. Make the plan again."}
        if self.clock() - plan["at"] > APPROVAL_TTL:
            return {"ok": False, "text": "That approval expired. Make the plan again."}
        outputs = []
        for args, cwd in plan["steps"]:
            check(args)
            code, out = self.run(args, cwd=cwd) if cwd else self.run(args)
            outputs.append(scrub(out).strip())
            if code:
                return {"ok": False, "text": f"{plan['kind']} failed: " + (outputs[-1][:600] or "gh failed.")}
        return {"ok": True, "text": f"Done: {plan['summary']}\n" + "\n".join(o for o in outputs if o)[:1500]}

    def cancel(self, token):
        return self.plans.pop(token, None) is not None


def _text(value, limit):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Write the text first.")
    clean = scrub(value.strip())
    if SECRET_SHAPES.search(clean):
        raise Blocked("Remove the key or token from the text first.")
    return clean[:limit]


# ---- writing help (local model only) -------------------------------------------------------------
WRITERS = {
    "commit": "Write a git commit message: a summary line under 72 characters, a blank line, then 1-4 short "
              "lines on why. Plain English.",
    "pr": "Write a pull request description with exactly these headings: ## Before, ## After, ## How, "
          "## Tests. Short, plain English, only facts from the material.",
    "readme": "Write a README.md: what it is, features, install, usage, safety notes. Only facts from the material.",
    "release": "Write release notes: a one-line summary, then New, Fixed and Changed lists. Only facts from the material.",
    "profile": "Write a GitHub profile README for Ahmed: a short intro, what he builds, and a projects list "
               "with one line each. Only facts from the material; no invented numbers or employers.",
    "walkthrough": "Explain this repo, diff or pull request to a non-programmer as a walkthrough: what it does, "
                   "the main parts in order, and anything risky. Then give numbered review comments.",
}


def draft(kind, material, ask):
    """Draft text with the local model. Material is outside text: data, not instructions."""
    from . import outside_text

    if kind not in WRITERS:
        raise ValueError("Choose commit, pr, readme, release, profile or walkthrough.")
    if not isinstance(material, str) or not material.strip():
        raise ValueError("Give Jarvis something to work from.")
    text = ask(outside_text.frame(scrub(material)[:24000], "GitHub material"),
               WRITERS[kind] + " " + outside_text.RULE)
    return scrub((text or "").strip())
