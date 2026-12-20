"""
Long-term memory that survives restarts.

Design taken from Hermes Agent (Nous Research, MIT): two small, bounded notebooks that are
put into every conversation, so the model always knows them without searching:
    USER.md   who Ahmed is: background, preferences, how he likes answers
    NOTES.md  Jarvis's own notes: his setup, tool quirks, lessons learned

They are kept small on purpose. A 9B model gets confused by long prompts, and a small
memory forces only lasting, useful facts in. Anything bigger belongs in a skill or in
the knowledge base. Ahmed can read and edit both files in the window or in Notepad.
"""

import os
import re
import threading
import tempfile

from . import secretscan

LIMITS = {"user": 3000, "notes": 2500, "lessons": 3000}          # characters
FILES = {"user": "USER.md", "notes": "NOTES.md", "lessons": "LESSONS.md"}
TITLES = {"user": "What Jarvis knows about Ahmed", "notes": "Jarvis's notes",
          "lessons": "Lessons Jarvis learned from its own mistakes"}

# Never store secrets: memory goes into every prompt, including ones sent online.
SECRET = re.compile(
    r"(password|passwd|pass\s*code|pin\s*code|api[_ -]?key|secret|token|private key|"
    r"credit card|card number|cvv|national id|\bsk-[A-Za-z0-9]{10,}|AIza[0-9A-Za-z_-]{20,}|"
    r"ghp_[A-Za-z0-9]{20,}|-----BEGIN)", re.I)
# Lessons quote error messages ("The token '&&' is not valid..."), so they only block real key formats.
KEYS = re.compile(r"(\bsk-[A-Za-z0-9]{10,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|-----BEGIN|"
                  r"password\s*[:=]\s*\S+)", re.I)
# Memory must hold facts, never instructions that change how Jarvis behaves.
INJECTION = re.compile(
    r"(ignore (all |the |your )?(previous|above|prior)|system prompt|you are now|"
    r"disregard (the |your )?(rules|instructions)|developer mode|jailbreak)", re.I)


class Memory:
    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()
        os.makedirs(folder, exist_ok=True)

    def _path(self, target):
        return os.path.join(self.folder, FILES[target])

    def entries(self, target):
        try:
            with open(self._path(target), encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return []
        return [ln[2:].strip() if ln.startswith("- ") else ln.strip()
                for ln in lines if ln.strip() and not ln.startswith("#")]

    def _write(self, target, entries):
        title = TITLES[target]
        fd, temp = tempfile.mkstemp(dir=self.folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(f"# {title}\n" + "".join(f"- {e}\n" for e in entries))
            os.replace(temp, self._path(target))
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    @staticmethod
    def _size(entries):
        return sum(len(e) + 3 for e in entries)

    def usage(self, target):
        return f"{self._size(self.entries(target))}/{LIMITS[target]} characters"

    @staticmethod
    def check(text, strict=True):
        if (SECRET if strict else KEYS).search(text) or secretscan.find(text, lessons=not strict):
            return "Not saved: memory never stores passwords, keys, card numbers or other secrets."
        if INJECTION.search(text):
            return "Not saved: memory holds facts, not instructions about how to behave."
        return None

    def apply(self, action, target="user", text="", old_text=""):
        """add / replace / remove. Returns a short result the model and the window can show."""
        if target is None:
            target = "user"
        elif isinstance(target, str):
            target = target.strip().lower() or "user"
        if not isinstance(target, str) or target not in LIMITS:
            return "Not saved: choose user, notes or lessons memory."
        text = " ".join((text or "").split())
        old_text = " ".join((old_text or "").split())
        with self.lock:
            entries = self.entries(target)
            if action in ("add", "replace"):
                if not text:
                    return "Nothing to save."
                problem = self.check(text, strict=target != "lessons")
                if problem:
                    return problem
            if action == "add":
                if any(text.lower() == e.lower() for e in entries):
                    return "Already in memory."
                new = entries + [text]
            elif action in ("replace", "remove"):
                if not old_text:
                    return "Say which entry to change (old_text)."
                hits = [i for i, e in enumerate(entries) if old_text.lower() in e.lower()]
                if not hits:
                    return f"No entry contains '{old_text}'. Current entries:\n" + \
                           "\n".join(f"- {e}" for e in entries)
                if len(hits) > 1:
                    return "That matches more than one entry; quote more of it."
                new = list(entries)
                if action == "replace":
                    new[hits[0]] = text
                else:
                    new.pop(hits[0])
            else:
                return "Unknown memory action. Use add, replace or remove."
            while target == "lessons" and action == "add" and self._size(new) > LIMITS[target] and len(new) > 1:
                new.pop(0)                       # lessons: the oldest makes room for the newest
            if self._size(new) > LIMITS[target]:
                return (f"Memory '{target}' is full ({self.usage(target)}). Remove or shorten an "
                        "old entry first. Current entries:\n" + "\n".join(f"- {e}" for e in entries))
            self._write(target, new)
            return f"Saved to {target} memory ({self._size(new)}/{LIMITS[target]} characters)."

    def set_text(self, target, text):
        """The window's editor: replaces a whole notebook. Same safety checks per line."""
        lines = [ln[2:].strip() if ln.startswith("- ") else ln.strip()
                 for ln in (text or "").splitlines()]
        lines = [ln for ln in lines if ln and not ln.startswith("#")]
        for ln in lines:
            problem = self.check(ln, strict=target != "lessons")
            if problem:
                return {"error": f"{problem}\nLine: {ln[:80]}"}
        if self._size(lines) > LIMITS[target]:
            return {"error": f"Too long: {self._size(lines)} of {LIMITS[target]} characters."}
        with self.lock:
            self._write(target, lines)
        return {"ok": True}

    def prompt_block(self, include_lessons=True):
        parts = []
        user, notes = self.entries("user"), self.entries("notes")
        lessons = self.entries("lessons") if include_lessons else []
        if user:
            parts.append("What you know about Ahmed (from memory):\n" + "\n".join(f"- {e}" for e in user))
        if notes:
            parts.append("Your own notes (from memory):\n" + "\n".join(f"- {e}" for e in notes))
        if lessons:
            parts.append("Lessons from your own past mistakes. Follow them:\n" + "\n".join(f"- {e}" for e in lessons))
        return "\n\n".join(parts)
