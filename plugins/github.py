"""/github - read-only GitHub commands for chat and voice. Public steps open the GitHub screen to approve."""

COMMAND = "github"
DESCRIPTION = "Your GitHub repos, PRs, issues and local work not on GitHub yet (read-only)"
USAGE = "/github repos  |  /github repo NAME  |  /github local FOLDER  |  /github status"

PUBLIC = ("push", "create", "issue", "pr", "comment", "release", "merge", "delete")


def run(arg, ctx):
    if not ctx.cfg.get("github_tool"):
        return "GitHub is off. Turn it on in Optional features (sidebar)."
    words = (arg or "").split(maxsplit=1)
    verb = words[0].lower() if words else "status"
    rest = words[1].strip() if len(words) > 1 else ""
    gh = ctx.github
    try:
        if verb == "status":
            return gh.status()["text"]
        if verb == "repos":
            return gh.repos()
        if verb == "repo" and rest:
            view = gh.overview(rest)
            return "\n\n".join(f"{name.title()}:\n{text.strip() or '(none)'}" for name, text in view.items())
        if verb == "local" and rest:
            rows = gh.unpushed(rest)
            lines = rows["branches"] + [f"uncommitted: {line}" for line in rows["uncommitted"]]
            return "\n".join(lines) or "Everything here is on GitHub."
    except (ValueError, RuntimeError) as exc:
        return str(exc)
    if verb in PUBLIC:
        return ("That changes GitHub, so it needs your Approve: open GitHub in the sidebar. "
                "Jarvis never merges, force-pushes, deletes or pushes to main.")
    return USAGE
