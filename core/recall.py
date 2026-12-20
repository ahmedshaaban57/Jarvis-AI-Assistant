"""
Learning database (Phase 1): Jarvis remembers answers and recalls them later.

When Jarvis researches something online, compares the AIs, or you teach it a fact, the question +
answer + sources get written to a small SQLite notebook on the laptop. On the next question it looks
in the notebook FIRST: if it already learned the answer, it replies instantly and offline instead of
searching again. The more you use it, the more it knows without the internet.

How it matches:
  - By MEANING, using a tiny local embeddings model (nomic-embed-text, ~274 MB) through Ollama. Two
    questions that mean the same thing match even if the words differ.
  - If that model isn't installed (or Ollama is down), it falls back to a careful keyword match, so
    the notebook still works — just less cleverly. Nothing else has to change when you add the model.

Staleness is respected: answers about CURRENT facts (versions, prices, "latest…") are kept only a few
days, because they go out of date; general knowledge (how ARP works) is kept for good. A stored answer
is never reused past its shelf life.

This module only stores and recalls. Deciding WHAT is worth remembering, and when to trust a recalled
answer instead of going online, is the caller's job (see server.py).
"""

import json
import math
import os
import re
import sqlite3
import time
import urllib.request
from contextlib import contextmanager

EMBED_MODEL = "nomic-embed-text"       # tiny; `ollama pull nomic-embed-text` (~274 MB). "" disables embeddings.
EMBED_KEEP_ALIVE = "8h"                # ~274 MB fits beside a big model, so keep it resident all session (no reloads)
CURRENT_TTL = 5 * 86400                # current-fact answers expire after 5 days
HIT_COSINE = 0.84                      # how alike (by meaning) a stored question must be to count as the same
HIT_KEYWORD = 0.55                     # fallback: fraction of the query's content words found in a stored one

_STOP = {"a", "an", "the", "is", "are", "was", "were", "do", "does", "did", "of", "to", "in", "on", "for",
         "and", "or", "what", "whats", "how", "why", "when", "which", "who", "me", "my", "i", "you", "it",
         "this", "that", "with", "about", "can", "could", "should", "please", "tell", "explain", "give"}


# Arabic and Egyptian filler words, so they don't count as content (codex #76: Arabic used to be dropped
# entirely, so different Arabic questions looked identical).
_STOP |= {"في", "من", "على", "عن", "ما", "هو", "هي", "ايه", "إيه", "ازاي", "إزاي", "يا", "ال", "و", "اللي",
          "انا", "أنا", "عايز", "عاوز", "ممكن", "لو", "مع", "هل", "كام", "قد"}


def _words(text):
    """Content words, in order. Unicode-aware, so Arabic words count (Ahmed often writes in Arabic)."""
    out = []
    for w in re.findall(r"[\w+#.]+", (text or "").casefold()):
        w = w.strip(".")
        if len(w) > 1 and w not in _STOP:
            out.append(w)
    return out


# Only a LEADING run of these is ignored when comparing time-sensitive questions. Every other word counts,
# so "2 vs 9 tickets" (codex #85) and "tickets to Paris vs in Paris" (codex #87) stay different.
_LEAD = {"what", "whats", "is", "are", "the", "a", "an", "how", "much", "many", "tell", "me", "please", "can",
         "could", "you", "show", "give", "do", "does", "i", "know", "ايه", "إيه", "هو", "هي", "كام", "قد", "ممكن",
         "تقولي", "قولي", "عايز", "عاوز", "اعرف", "أعرف", "يا", "جارفس", "jarvis"}


def _key(text):
    """The question as typed, minus case, apostrophes, extra spaces, end punctuation and a leading
    "what is the / tell me / قولي ..." — everything else kept verbatim, so numbers, signs ("-5", "-2%")
    and small words ("to" vs "in") still count (codex #85, #87, #89)."""
    text = " ".join((text or "").casefold().replace("'", "").replace("’", "").split())
    text = text.strip(" ?!.؟،")
    words = text.split(" ")
    while len(words) > 1 and words[0] in _LEAD:
        words.pop(0)
    return " ".join(words)


def same_question(a, b):
    """True when two questions ask the same thing: equal content words in the same order (so case,
    punctuation and filler words don't matter, but "USD to EGP" vs "EGP to USD" or another city do)."""
    return _key(a) == _key(b)


class Recall:
    def __init__(self, path, ollama="http://127.0.0.1:11434", embed_model=EMBED_MODEL):
        self.path = path
        self.ollama = ollama
        self.embed_model = embed_model or ""
        self._embed_ok = None          # None = unknown; False = failed (tried again after 5 minutes)
        self._embed_failed_at = 0.0
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._init_db()

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def _init_db(self):
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS notes(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL, answer TEXT NOT NULL, sources TEXT, kind TEXT,
                created REAL, used_at REAL, uses INTEGER DEFAULT 0, embedding TEXT)""")

    # ---- embeddings (optional) -------------------------------------------------------
    def _embed(self, text):
        """Vector for `text` via the local embeddings model, or None if it isn't available.
        A failure is retried after 5 minutes (before: never, until Jarvis restarted)."""
        if self._embed_ok is False and time.time() - self._embed_failed_at > 300:
            self._embed_ok = None
        if not self.embed_model or self._embed_ok is False:
            return None
        try:
            # num_gpu 0: run the tiny embed model on the processor (25 ms either way), so it doesn't
            # push part of the main model off the 8 GB card (measured 21 -> 55 tok/s, 2026-12-08).
            body = json.dumps({"model": self.embed_model, "prompt": text[:4000],
                               "keep_alive": EMBED_KEEP_ALIVE, "options": {"num_gpu": 0}}).encode()
            req = urllib.request.Request(self.ollama + "/api/embeddings", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                vec = json.load(r).get("embedding")
            self._embed_ok = bool(vec)
            return vec or None
        except Exception:  # noqa: BLE001 - model not pulled, Ollama down: fall back to keywords
            self._embed_ok = False
            self._embed_failed_at = time.time()
            return None

    @staticmethod
    def _cosine(a, b):
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        return dot / (na * nb) if na and nb else 0.0

    @staticmethod
    def _keyword_score(query_words, stored_words):
        """Fraction of the query's content words that appear in the stored question (0..1)."""
        query_set, stored_set = set(query_words or ()), set(stored_words or ())
        if not query_set or not stored_set:
            return 0.0
        hit = len(query_set & stored_set)          # each shared word counts once (repeats can't inflate it)
        frac_q = hit / len(query_set)
        frac_s = hit / len(stored_set)             # guards against matching a much longer, vaguer note
        return min(frac_q, frac_s + 0.15)

    # ---- the two things the caller uses ----------------------------------------------
    def remember(self, question, answer, sources=None, kind="general"):
        """Store (or refresh) an answer. kind: 'general' (kept) or 'current' (expires in a few days).
        Near-identical existing questions are updated in place rather than duplicated."""
        question, answer = (question or "").strip(), (answer or "").strip()
        if len(question) < 5 or len(answer) < 20:
            return None                            # too thin to be worth remembering
        vec = self._embed(question)
        now = time.time()
        existing = self._best(question, vec, include_stale=True, current=(kind == "current"))
        with self._db() as db:
            if existing and existing["score"] >= HIT_COSINE:
                db.execute("UPDATE notes SET answer=?, sources=?, kind=?, created=?, embedding=? WHERE id=?",
                           (answer, json.dumps(sources or []), kind, now,
                            json.dumps(vec) if vec else None, existing["id"]))
                return existing["id"]
            cur = db.execute("INSERT INTO notes(question, answer, sources, kind, created, embedding) "
                             "VALUES(?,?,?,?,?,?)",
                             (question, answer, json.dumps(sources or []), kind, now,
                              json.dumps(vec) if vec else None))
            return cur.lastrowid

    def recall(self, question, current=None):
        """The best remembered answer for this question, or None. Honors staleness. Returns a dict:
        {id, answer, sources, kind, created, age_days, score, by}. current=True: the question is about
        something that changes (weather, prices, news), so only the same question counts."""
        question = (question or "").strip()
        if len(question) < 5:
            return None
        vec = self._embed(question)
        hit = self._best(question, vec, include_stale=False, current=bool(current))
        if not hit:
            return None
        threshold = HIT_COSINE if hit["by"] == "meaning" else HIT_KEYWORD
        if hit["score"] < threshold:
            return None
        with self._db() as db:
            db.execute("UPDATE notes SET uses=uses+1, used_at=? WHERE id=?", (time.time(), hit["id"]))
        return hit

    # ---- internals + housekeeping ----------------------------------------------------
    def _best(self, question, vec, include_stale, current=False):
        qwords = _words(question)
        now = time.time()
        best = None
        with self._db() as db:
            rows = db.execute("SELECT * FROM notes").fetchall()
        for row in rows:
            age = now - (row["created"] or 0)
            if not include_stale and (row["kind"] == "current" or current) and age > CURRENT_TTL:
                # a time-sensitive question never gets an old answer, even one saved as "general" before
                # Arabic questions were recognised as time-sensitive (codex #91)
                continue                           # a stale current-fact: don't reuse it
            if current or row["kind"] == "current":
                # time-sensitive: "weather in Alexandria" must never get Cairo's answer, which meaning
                # and keyword scores both allowed (codex #69/#76/#78; Ahmed approved 2026-12-08)
                if not same_question(question, row["question"]):
                    continue
                score, by = 1.0, "exact"
            elif vec and row["embedding"]:
                try:
                    score, by = self._cosine(vec, json.loads(row["embedding"])), "meaning"
                except Exception:  # noqa: BLE001
                    score, by = self._keyword_score(qwords, _words(row["question"])), "keyword"
            else:
                score, by = self._keyword_score(qwords, _words(row["question"])), "keyword"
            if best is None or score > best["score"]:
                best = {"id": row["id"], "answer": row["answer"],
                        "sources": json.loads(row["sources"] or "[]"), "kind": row["kind"],
                        "created": row["created"], "age_days": age / 86400.0, "score": score, "by": by}
        return best

    def forget(self, note_id):
        with self._db() as db:
            db.execute("DELETE FROM notes WHERE id=?", (note_id,))

    def recent(self, n=50):
        with self._db() as db:
            rows = db.execute("SELECT id, question, answer, sources, kind, created, used_at, uses "
                              "FROM notes ORDER BY created DESC LIMIT ?", (n,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["sources"] = json.loads(d["sources"]) if d["sources"] else []
            except (TypeError, ValueError):
                d["sources"] = []
            out.append(d)
        return out

    def clear(self):
        """Forget everything (the whole notebook). Returns how many notes were removed."""
        with self._db() as db:
            n = db.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
            db.execute("DELETE FROM notes")
        return n

    def count(self):
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
