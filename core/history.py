"""
Every conversation saved to a small database, so you can reopen old chats and Jarvis can
search them ("what did we decide about the RAM upgrade?").

Idea from Hermes Agent (FTS5 session search) and Open WebUI (chat history sidebar).
Uses SQLite, which is built into Python: nothing to download.
"""

import re
import sqlite3
from contextlib import contextmanager
import threading
import time
import uuid


class History:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions(
                    id TEXT PRIMARY KEY, title TEXT, created REAL, updated REAL);
                CREATE TABLE IF NOT EXISTS messages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT,
                    content TEXT, ts REAL);
                CREATE INDEX IF NOT EXISTS messages_session ON messages(session_id);
            """)
            try:
                db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING "
                           "fts5(content, session_id UNINDEXED, msg_id UNINDEXED)")
                self.fts = True
            except sqlite3.OperationalError:     # very old SQLite without FTS5
                self.fts = False

    @contextmanager
    def _db(self):
        """Opens the database, commits on success, and always closes it (Windows locks open files)."""
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def new_session(self, title="New chat"):
        sid = uuid.uuid4().hex[:16]
        now = time.time()
        with self.lock, self._db() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (sid, title, now, now))
        return sid

    def add(self, sid, role, content):
        now = time.time()
        with self.lock, self._db() as db:
            cur = db.execute("INSERT INTO messages(session_id, role, content, ts) VALUES(?,?,?,?)",
                             (sid, role, content, now))
            if self.fts:
                db.execute("INSERT INTO messages_fts(content, session_id, msg_id) VALUES(?,?,?)",
                           (content, sid, cur.lastrowid))
            row = db.execute("SELECT title FROM sessions WHERE id=?", (sid,)).fetchone()
            if row is None:
                db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (sid, "New chat", now, now))
                row = {"title": "New chat"}
            if role == "user" and row["title"] == "New chat":
                db.execute("UPDATE sessions SET title=? WHERE id=?", (self._title(content), sid))
            db.execute("UPDATE sessions SET updated=? WHERE id=?", (now, sid))

    @staticmethod
    def _title(text):
        text = re.sub(r"```.*?```", " ", text, flags=re.S)
        text = re.sub(r"^(Document .*?:\s*|I ran this.*?:\s*)", "", text.strip())
        text = " ".join(text.split())
        return (text[:60] + "...") if len(text) > 60 else (text or "Untitled")

    def sessions(self, limit=40):
        with self.lock, self._db() as db:
            rows = db.execute("""SELECT s.id, s.title, s.updated, COUNT(m.id) AS n FROM sessions s
                                 JOIN messages m ON m.session_id = s.id
                                 GROUP BY s.id ORDER BY s.updated DESC LIMIT ?""", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def load(self, sid):
        with self.lock, self._db() as db:
            rows = db.execute("SELECT role, content, ts FROM messages WHERE session_id=? ORDER BY id",
                              (sid,)).fetchall()
        return [dict(r) for r in rows]

    def rename(self, sid, title):
        with self.lock, self._db() as db:
            db.execute("UPDATE sessions SET title=? WHERE id=?", (title.strip()[:80] or "Untitled", sid))

    def delete(self, sid):
        with self.lock, self._db() as db:
            db.execute("DELETE FROM messages WHERE session_id=?", (sid,))
            db.execute("DELETE FROM sessions WHERE id=?", (sid,))
            if self.fts:
                db.execute("DELETE FROM messages_fts WHERE session_id=?", (sid,))

    def search(self, query, limit=8, exclude=None):
        words = re.findall(r"\w+", query or "", flags=re.U)
        if not words:
            return []
        with self.lock, self._db() as db:
            if self.fts:
                match = " OR ".join('"' + w.replace('"', "") + '"' for w in words[:12])
                rows = db.execute("""
                    SELECT f.session_id, s.title, m.role, m.ts,
                           snippet(messages_fts, 0, '[', ']', ' ... ', 24) AS snip
                    FROM messages_fts f JOIN messages m ON m.id = f.msg_id
                    JOIN sessions s ON s.id = f.session_id
                    WHERE messages_fts MATCH ? AND f.session_id != ?
                    ORDER BY bm25(messages_fts) LIMIT ?""",
                                  (match, exclude or "", limit)).fetchall()
            else:
                like = f"%{words[0]}%"
                rows = db.execute("""
                    SELECT m.session_id, s.title, m.role, m.ts, substr(m.content, 1, 200) AS snip
                    FROM messages m JOIN sessions s ON s.id = m.session_id
                    WHERE m.content LIKE ? AND m.session_id != ? ORDER BY m.id DESC LIMIT ?""",
                                  (like, exclude or "", limit)).fetchall()
        return [{"session": r["session_id"], "title": r["title"], "role": r["role"],
                 "date": time.strftime("%Y-%m-%d", time.localtime(r["ts"])),
                 "text": " ".join((r["snip"] or "").split())} for r in rows]
