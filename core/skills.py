"""
Skills: step-by-step know-how that Jarvis loads only when a task needs it.

Format: the open agentskills.io standard, also used by Hermes Agent, OpenJarvis, OpenClaw and
Claude. A skill is a folder with a SKILL.md file:

    skills/nmap-lab-scan/SKILL.md
    ---
    name: nmap-lab-scan
    description: One line saying when to use it.
    ---
    The steps, commands and pitfalls...

Only the name and description of every skill go into the prompt. The model reads the full
skill with the use_skill tool when it decides it needs it, and can write new skills with
save_skill after it works out how to do something (the learning loop from Hermes Agent).
Skills downloaded from those projects can be dropped into the skills folder as they are.
"""

import os
import re

MAX_SKILL = 20000


def _frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("\"'")
    return meta, m.group(2)


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s[:60]


def prepare_skill(name, description, body):
    if not all(isinstance(value, str) for value in (name, description, body)):
        return {"error": "A skill's name, description and instructions must be text."}
    name = slug(name)
    if not name:
        return {"error": "A skill needs a short name like windows-wifi-fix."}
    description = " ".join(description.split())[:300]
    body = body.strip()
    if not description or not body:
        return {"error": "A skill needs a description and the steps."}
    if len(body) > MAX_SKILL:
        return {"error": "That skill is too long; keep it under 20,000 characters."}
    return {"name": name, "text": f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n"}


class Skills:
    def __init__(self, folder, library=None, user_folder=None):
        self.folder = folder
        self.user_folder = user_folder
        os.makedirs(folder, exist_ok=True)
        self._library_dir = library or os.path.join(os.path.dirname(os.path.abspath(folder)), "skill_library")
        self._library = None
        self.policy = None           # core.skillpolicy.Policy, set by the server from config.json (off by default)

    @property
    def library(self):
        """The big on-disk shelf of extra skills (core/skilllib.py), searched only when needed."""
        if self._library is None:
            from core.skilllib import Library
            self._library = Library(self._library_dir)
        self._library.policy = self.policy
        return self._library

    def library_count(self):
        if not os.path.isdir(self._library_dir):
            return 0
        try:
            return self.library.count()
        except OSError:
            return 0

    def all(self):
        found = {}
        for folder in (self.folder, self.user_folder):
            if folder and os.path.isdir(folder):
                for entry in sorted(os.listdir(folder)):
                    path = os.path.join(folder, entry, "SKILL.md")
                    if os.path.isfile(path):
                        found[entry] = path
        out = []
        for entry, path in sorted(found.items()):
            if not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    meta, _ = _frontmatter(f.read(4000))
            except OSError:
                continue
            out.append({"name": meta.get("name") or entry, "folder": entry,
                        "description": meta.get("description", "")[:300], "path": path})
        return out

    def prompt_block(self, max_chars=1800):
        items = self.all()
        if not items:
            return ""
        names = ", ".join(s["name"] for s in items)     # names only: pick_skill already loads a clear match
        more = self.library_count()
        return (f"Skills (use_skill with a name loads one; a clear match is loaded for you): {names}."
                + (f" {more} more in the library: find_skills." if more else ""))

    def find(self, name):
        want = slug(name)
        for s in self.all():
            if slug(s["name"]) == want or s["folder"] == want:
                return s
        return None

    def load(self, name):
        """(text, skill name or library ID) when a skill opened, else (message, None)."""
        s = self.find(name)
        if not s:
            from_lib, library_id = None, None
            if self.library_count():
                try:
                    from_lib, library_id = self.library.load(name)
                except OSError:
                    from_lib, library_id = None, None
            if from_lib:
                return from_lib, library_id
            names = ", ".join(x["name"] for x in self.all()) or "none yet"
            return f"No skill called '{name}'. Skills: {names}. Search the library with find_skills.", None
        with open(s["path"], encoding="utf-8") as f:
            text = f.read(MAX_SKILL)
        extras = [f for f in os.listdir(os.path.dirname(s["path"])) if f != "SKILL.md"]
        if extras:
            text += "\n\nOther files in this skill's folder: " + ", ".join(extras)
        return text, s["name"]

    def view(self, name):
        return self.load(name)[0]

    def save(self, name, description, body):
        draft = prepare_skill(name or "", description or "", body or "")
        if "error" in draft:
            return draft
        name = draft["name"]
        folder = os.path.join(self.folder, name)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "SKILL.md")
        existed = os.path.exists(path)
        with open(path, "w", encoding="utf-8") as f:
            f.write(draft["text"])
        return {"ok": True, "name": name, "path": path, "updated": existed}
