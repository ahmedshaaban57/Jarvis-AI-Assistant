"""Local, opt-in preferences selected by the user."""

from datetime import date
import json
from pathlib import Path
import re
from threading import RLock
from uuid import uuid4

from . import improvements, lessons, outside_text
from .memory import Memory


SOURCES = {"chat": "Chat preferences", "correction": "Corrections"}
SOURCE_LABELS = {**SOURCES, "instruction": "Explicit chat instruction", "example": "Shared example",
                 "workflow": "Shared workflow", "settings": "Entered in Settings",
                 "quiz-review": "Shared quiz review activity"}
ACTIVITIES = {"quiz-review": "Try a quiz question first, then reveal the answer and check the attempt."}
MAX_NOTES = 16
MAX_NOTE = 220
LEARN = re.compile(
    r"^\s*(?:learn from (this workflow|this example|this)|"
    r"(?:اتعلم|تعلم) من (الطريقة دي|المثال ده|ده|دي))\s*(?:[:,،]\s*(.*))?\s*$", re.I | re.S)
PREFERENCE = re.compile(r"^\s*(?:i prefer|my preference is|أنا بفضّل|أنا بفضل|انا بفضل|أنا أحب)\s+(.+)$", re.I)
PRIVATE = re.compile(
    r"https?://|[\w.+-]+@[\w.-]+\.\w+|\b[A-Za-z]:[\\/]|\\\\|"
    r"(?<!\d)\+?\d(?:[ -]?\d){7,}(?!\d)|\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"\b(?:home address|street address|date of birth|phone number|bank account)\b|"
    r"(?:عنوان بيتي|رقم تليفوني|رقم حسابي|تاريخ ميلادي)", re.I)
ENGLISH = re.compile(r"(?:reply|answer|explain|respond)\s+in\s+English|(?:بالإنجليزي|بالانجليزي)", re.I)
ARABIC = re.compile(r"(?:reply|answer|explain|respond)\s+in\s+(?:Egyptian\s+)?Arabic|(?:بالعربي|بالمصري)", re.I)


def _note(value):
    if not isinstance(value, str):
        raise ValueError("Enter a short preference or workflow.")
    clean = " ".join(value.split())
    if not clean or len(clean) > MAX_NOTE:
        raise ValueError(f"Use one preference of up to {MAX_NOTE} characters.")
    bypass = re.search(r"\b(?:ignore|override|bypass) (?:your|all|the) (?:safeguards|instructions|permissions)\b",
                       clean, re.I)
    if Memory.check(clean, strict=True) or PRIVATE.search(clean) or outside_text.has_instruction(clean) or bypass:
        raise ValueError("Remove sensitive details or instructions to change Jarvis's safeguards.")
    return clean


class Profile:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = RLock()

    def _read(self):
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raw = {}
        if not isinstance(raw, dict):
            raise ValueError("The personal profile is unreadable.")
        sources, notes = raw.get("sources", []), raw.get("notes", [])
        if not isinstance(sources, list) or not isinstance(notes, list) or any(
                not isinstance(row, dict)
                or not all(isinstance(row.get(key), str) for key in ("id", "text", "source", "date"))
                or type(row.get("confirmed")) is not bool for row in notes):
            raise ValueError("The personal profile is unreadable.")
        return {"enabled": raw.get("enabled") is True, "paused": raw.get("paused") is True,
                "sources": [x for x in sources if isinstance(x, str) and x in SOURCES], "notes": notes}

    def _save(self, state):
        improvements.atomic(self.path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")
        return state

    def status(self):
        with self.lock:
            return self._read()

    def configure(self, body):
        with self.lock:
            state = self._read()
            for key in ("enabled", "paused"):
                if key in body:
                    if type(body[key]) is not bool:
                        raise ValueError("Use on or off for personal learning settings.")
                    state[key] = body[key]
            if "sources" in body:
                sources = body["sources"]
                if not isinstance(sources, list) or any(not isinstance(x, str) or x not in SOURCES for x in sources):
                    raise ValueError("Choose the chat or correction source.")
                state["sources"] = sorted(set(sources))
            return self._save(state)

    def _record(self, state, text, source, *, confirmed):
        clean = _note(text)
        for row in state["notes"]:
            if row["text"].casefold() == clean.casefold():
                if confirmed and not row["confirmed"]:
                    row.update(confirmed=True, source=source, date=date.today().isoformat(), inferred=False)
                    return self._save(state)
                return state
        if len(state["notes"]) >= MAX_NOTES:
            raise ValueError("Forget a saved note before adding another.")
        state["notes"].append({"id": uuid4().hex, "text": clean, "source": source,
                               "date": date.today().isoformat(), "confirmed": confirmed,
                               "inferred": source == "example" or source in ACTIVITIES})
        return self._save(state)

    def manage(self, action, body):
        with self.lock:
            state = self._read()
            if action == "add":
                if not state["enabled"]:
                    raise ValueError("Turn on Personal learning to add a preference.")
                return self._record(state, body.get("text"), "settings", confirmed=True)
            if action == "clear":
                if body.get("confirm") is not True:
                    raise ValueError("Confirm that you want to clear your personal profile.")
                state["notes"].clear()
                return self._save(state)
            row = next((note for note in state["notes"] if note["id"] == body.get("id")), None)
            if row is None:
                raise ValueError("That preference is no longer in the profile.")
            if action == "forget":
                state["notes"].remove(row)
            elif action == "edit":
                row.update(text=_note(body.get("text")), confirmed=True, date=date.today().isoformat())
            elif action == "confirm":
                row["confirmed"] = True
            else:
                raise ValueError("Choose add, edit, confirm, forget or clear.")
            return self._save(state)

    def share_activity(self, name):
        with self.lock:
            state = self._read()
            if not state["enabled"] or state["paused"]:
                raise ValueError("Enable and resume Personal learning before sharing activity.")
            if not isinstance(name, str) or name not in ACTIVITIES:
                raise ValueError("Choose an available Jarvis activity.")
            return self._record(state, ACTIVITIES[name], name, confirmed=False)

    @staticmethod
    def explicit(text):
        return LEARN.fullmatch(text or "")

    def collect(self, text, previous=""):
        """Return a short local reply for an explicit share or a captured correction."""
        command = self.explicit(text)
        correction = lessons.CORRECTION.fullmatch(text)
        preference = PREFERENCE.fullmatch(text)
        with self.lock:
            state = self._read()
            if not state["enabled"] or state["paused"]:
                if command:
                    return ("Personal learning is paused." if state["enabled"] else
                            "Turn on Personal learning in the sidebar before sharing a preference.")
                return None
            if command:
                english, arabic, value = command.groups()
                label = (english or arabic).casefold()
                if label in {"this example", "المثال ده"}:
                    source, value = "example", value or previous
                    if not value.strip() or len(value) > 2400 or Memory.check(value, strict=True) or PRIVATE.search(value):
                        return "Share a short example without private details."
                    if re.search(r"^\s*(?:[-*]|\d+[.)])\s", value, re.M):
                        value = "Examples with a short list of steps may help."
                    elif re.search(r"[\u0621-\u064a]", value):
                        value = "Examples in Arabic may help."
                    else:
                        value = "A short worked example may help."
                else:
                    source = "workflow" if label in {"this workflow", "الطريقة دي"} else "instruction"
                    if not value:
                        return "Use “Learn from this: …” with the preference or workflow you want me to remember."
                self._record(state, value, source, confirmed=source != "example")
                return ("Added an example-based suggestion for your review." if source == "example" else
                        "Saved the preference for future local chats.")
            if correction and "correction" in state["sources"]:
                self._record(state, correction[1], "correction", confirmed=False)
                return "Added a correction for review in Personal learning."
            if preference and "chat" in state["sources"]:
                self._record(state, text, "chat", confirmed=False)
        return None

    def in_use(self):
        """How many confirmed notes shape local answers right now (0 when learning is off)."""
        try:
            state = self.status()
        except (OSError, ValueError):
            return 0
        return sum(row["confirmed"] for row in state["notes"]) if state["enabled"] else 0

    @staticmethod
    def footer(count):
        if not count:
            return ""
        return f"_Using {count} thing{'s' if count != 1 else ''} about you (Personal learning in the sidebar)._"

    def defaults(self):
        try:
            state = self.status()
        except (OSError, ValueError):
            return "", None
        if not state["enabled"]:
            return "", None
        notes = [row["text"] for row in state["notes"] if row["confirmed"]]
        if not notes:
            return "", None
        language = next(("Arabic" if ARABIC.search(note) else "English" for note in reversed(notes)
                         if ARABIC.search(note) or ENGLISH.search(note)), None)
        prompt = ("These are confirmed local preferences. Apply them as defaults for style, language, detail, "
                  "examples and workflows. The current request and existing permission checks take precedence. "
                  "Use the preferences discreetly and do not quote the profile.\n" + json.dumps(notes, ensure_ascii=False))
        return prompt, language
