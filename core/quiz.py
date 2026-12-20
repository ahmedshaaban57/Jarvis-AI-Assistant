"""
Quiz-me with spaced repetition: Jarvis turns your own lectures into flashcards and brings each one
back right before you'd forget it, so revision is spread over days instead of crammed.

Scheduling is a Leitner system (the paper-box method, simplified): every card lives in a "box". Get it
right and it moves up a box and won't be asked again for longer; get it wrong and it drops back so you
see it sooner. A brand-new card is due immediately. This is deliberately simple and fully offline — no
model is needed to schedule or review, only to *make* the cards in the first place (see server.py).

The boxes and their waits (in days):
    box 0 -> due again in 1 day      box 3 -> 7 days
    box 1 -> 2 days                  box 4 -> 15 days
    box 2 -> 4 days                  box 5 -> 30 days
"""

import os
import re
import sqlite3
import time
from contextlib import contextmanager

INTERVALS = [1, 2, 4, 7, 15, 30]       # days a card waits in each box before it's due again
DAY = 86400


def _norm(text):
    """A loose key for de-duplicating questions (ignore case, spacing and punctuation)."""
    return re.sub(r"[\W_]+", " ", (text or "").casefold()).strip()    # keeps Arabic letters too


class Quiz:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS cards(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL, answer TEXT NOT NULL, source TEXT, topic TEXT,
                box INTEGER DEFAULT 0, due REAL, created REAL,
                reviews INTEGER DEFAULT 0, lapses INTEGER DEFAULT 0, norm TEXT)""")

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    # ---- building the deck -----------------------------------------------------------
    def add(self, question, answer, source="", topic="", now=None):
        """Add a card. A new card is due right away. Near-identical questions are skipped so
        re-generating a topic doesn't pile up duplicates. Returns the id, or None if too thin/dup."""
        question, answer = (question or "").strip(), (answer or "").strip()
        if len(question) < 8 or len(answer) < 2:
            return None
        norm = _norm(question)
        now = time.time() if now is None else now
        with self._db() as db:
            if db.execute("SELECT 1 FROM cards WHERE norm=?", (norm,)).fetchone():
                return None
            cur = db.execute("INSERT INTO cards(question, answer, source, topic, box, due, created, norm) "
                             "VALUES(?,?,?,?,0,?,?,?)", (question, answer, source, topic, now, now, norm))
            return cur.lastrowid

    # ---- reviewing -------------------------------------------------------------------
    def due(self, topic=None, limit=20, now=None):
        """Cards ready to review (due date reached), soonest-due first."""
        now = time.time() if now is None else now
        q = "SELECT * FROM cards WHERE due<=?"
        args = [now]
        if topic:
            q += " AND topic=?"
            args.append(topic)
        q += " ORDER BY due ASC LIMIT ?"
        args.append(limit)
        with self._db() as db:
            return [dict(r) for r in db.execute(q, args).fetchall()]

    def grade(self, card_id, correct, now=None):
        """Move a card up a box if correct, down if wrong, and set when it's next due.
        Returns the updated card, or None if it doesn't exist."""
        now = time.time() if now is None else now
        with self._db() as db:
            row = db.execute("SELECT * FROM cards WHERE id=?", (card_id,)).fetchone()
            if not row:
                return None
            box = min(row["box"] + 1, len(INTERVALS) - 1) if correct else max(row["box"] - 1, 0)
            due = now + INTERVALS[box] * DAY
            db.execute("UPDATE cards SET box=?, due=?, reviews=reviews+1, lapses=lapses+? WHERE id=?",
                       (box, due, 0 if correct else 1, card_id))
            row = db.execute("SELECT * FROM cards WHERE id=?", (card_id,)).fetchone()
        return dict(row)

    # ---- housekeeping ----------------------------------------------------------------
    def topics(self):
        with self._db() as db:
            rows = db.execute("SELECT topic, COUNT(*) n FROM cards WHERE topic<>'' GROUP BY topic "
                              "ORDER BY topic").fetchall()
        return [dict(r) for r in rows]

    def stats(self, now=None):
        now = time.time() if now is None else now
        with self._db() as db:
            total = db.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
            due = db.execute("SELECT COUNT(*) FROM cards WHERE due<=?", (now,)).fetchone()[0]
            learned = db.execute("SELECT COUNT(*) FROM cards WHERE box>=?", (len(INTERVALS) - 1,)).fetchone()[0]
        return {"total": total, "due": due, "learned": learned}

    def forget(self, card_id):
        with self._db() as db:
            db.execute("DELETE FROM cards WHERE id=?", (card_id,))

    def clear(self, topic=None):
        with self._db() as db:
            if topic:
                n = db.execute("SELECT COUNT(*) FROM cards WHERE topic=?", (topic,)).fetchone()[0]
                db.execute("DELETE FROM cards WHERE topic=?", (topic,))
            else:
                n = db.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
                db.execute("DELETE FROM cards")
        return n


# ---- turning lecture text into cards -------------------------------------------------
Q_PROMPT = ("Write {n} short exam-style question-and-answer flashcards from the material below, to help "
            "a student revise. Only use facts that are actually in the material. Each answer must be one "
            "or two sentences. Output nothing but the cards, each exactly in this form:\n"
            "Q: <question>\nA: <answer>\n\nMaterial:\n{text}")

_PAIR = re.compile(r"^\s*Q:\s*(.+?)\s*\n\s*A:\s*(.+?)\s*(?=\n\s*Q:|\Z)", re.S | re.M | re.I)


def parse_cards(text):
    """Pull [(question, answer)] out of the model's 'Q:/A:' output, tolerant of extra blank lines."""
    out = []
    for q, a in _PAIR.findall(text or ""):
        q, a = " ".join(q.split()), " ".join(a.split())
        if len(q) >= 8 and len(a) >= 2:
            out.append((q, a))
    return out
