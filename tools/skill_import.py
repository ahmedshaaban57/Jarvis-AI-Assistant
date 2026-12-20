"""List or import skills from a reviewed repo in core.skilllib.CATALOG (Hermes, OpenClaw, ...).

  python tools/skill_import.py list  NousResearch/hermes-agent      -> name, folder, scripts?, description
  python tools/skill_import.py import NousResearch/hermes-agent name1,name2 [library_folder]

Import goes through the same pinned-commit + licence-notice path as Jarvis's fetch_skill. Scripts are never
copied, so skills that depend on their own scripts are flagged and should be skipped.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import skilllib  # noqa: E402


def _front(text):
    m = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    meta = {}
    for line in (m.group(1).splitlines() if m else []):
        k, _, v = line.partition(":")
        if v and not line.startswith((" ", "\t")):
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def listing(repo):
    commit, tree = skilllib.pinned_tree(repo)          # same bounded enumerator as Jarvis's fetch_skill
    paths = skilllib.skill_paths(tree)
    files = {t["path"] for t in tree}
    rows = []
    for p in sorted(paths):
        folder = p.rsplit("/", 1)[0]
        has_scripts = any(f.startswith(folder + "/scripts/") or (f.startswith(folder + "/") and
                          f.endswith((".py", ".sh", ".js", ".ts", ".ps1"))) for f in files)
        try:
            meta = _front(skilllib.download(repo, p, commit))
        except Exception as exc:  # noqa: BLE001
            meta = {"description": f"(couldn't read: {exc})"}
        rows.append({"name": os.path.basename(folder), "path": p, "scripts": has_scripts,
                     "description": meta.get("description", "")[:200]})
    return commit, rows


def main():
    cmd, repo = sys.argv[1], sys.argv[2]
    if cmd == "list":
        commit, rows = listing(repo)
        print(f"{repo} @ {commit[:12]}: {len(rows)} skills")
        for r in rows:
            print(f"{'S' if r['scripts'] else ' '} {r['name']:34} {r['path'][:60]:60} {r['description'][:110]}")
    elif cmd == "import":
        folder = sys.argv[4] if len(sys.argv) > 4 else os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "skill_library")
        lib = skilllib.Library(folder)
        for name in sys.argv[3].split(","):
            path, commit, lic, notices = skilllib.locate(repo, name)
            entry = lib.add(repo, name, skilllib.download(repo, path, commit), commit, lic, path,
                            notices=skilllib.download_notices(repo, notices, commit))
            print("added", entry, lic, commit[:12])


if __name__ == "__main__":
    main()
