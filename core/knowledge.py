"""
Knowledge base: search your own folders (lecture PDFs, notes, labs, code) and answer with
citations like (Lecture 5.pdf, p.12).

Ideas from Khoj and AnythingLLM ("chat with your documents"), rebuilt small: SQLite full-text
search (BM25 ranking) that is built into Python, so it works offline with no model to download.
Re-indexing only reads files that changed since last time.
"""

import json
import math
import logging
import os
import re
import sqlite3
import urllib.request
from contextlib import contextmanager
import threading
import time

EMBED_MODEL = "nomic-embed-text"      # tiny; `ollama pull nomic-embed-text` (~274 MB). "" disables meaning-search.
EMBED_RETRY = 300                     # seconds before trying a failed embed model again
EMBED_KEEP_ALIVE = "8h"               # ~274 MB fits beside a big model, so keep it resident (no reload per search)

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".log", ".csv", ".tsv", ".json", ".yml", ".yaml",
            ".xml", ".html", ".htm", ".ini", ".cfg", ".conf", ".toml", ".sql", ".py", ".ps1",
            ".psm1", ".bat", ".cmd", ".sh", ".js", ".ts", ".jsx", ".tsx", ".css", ".c", ".h",
            ".cpp", ".hpp", ".cs", ".java", ".go", ".rs", ".php", ".rb", ".kt", ".swift", ".lua",
            ".r", ".m", ".tex", ".nse", ".rules", ".yar", ".yara"}
DOC_EXT = {".pdf", ".docx", ".pptx", ".xlsx", ".xlsm"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", ".idea", ".vscode",
             "site-packages", "dist", "build", ".cache", "$RECYCLE.BIN", "System Volume Information"}
MAX_FILE = 40 * 1024 * 1024
CHUNK = 1400
OVERLAP = 200


ARABIC_DIGITS = str.maketrans("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669", "0123456789")
NUMBER_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                          "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
NUMBER_WORDS.update({"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
                     "eighth": 8, "ninth": 9, "tenth": 10})
FIND_SKIP = set("explain teach lecture lec slides slide the this that and for with please number pdf file me my "
                "from about part chapter week session again fresh scratch simply simple easy walk through "
                "اشرح المحاضرة محاضرة المحاضره محاضره رقم الملف دي ده تاني لي".split())


def _chunks(text, size=CHUNK, overlap=OVERLAP):
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + size)
        if end < len(text):                      # try to end on a paragraph or sentence
            cut = max(text.rfind("\n\n", start + size // 2, end), text.rfind(". ", start + size // 2, end))
            if cut > start:
                end = cut + 1
        out.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in out if c]


def extract(path):
    """Returns [(location, text)], e.g. [("p.3", "...")] for PDFs or [("", "...")]."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        pages = []
        for i, page in enumerate(PdfReader(path).pages, 1):
            try:
                t = page.extract_text() or ""
            except Exception:  # noqa: BLE001 - one broken page shouldn't stop the file
                t = ""
            if t.strip():
                pages.append((f"p.{i}", t))
        return pages
    if ext == ".pptx":
        from core import office
        text = office.read_pptx(path)
        return [(f"slide {n}", body) for n, body in re.findall(r"\[page (\d+)\]\n(.*?)(?=\n\n\[page \d+\]|\Z)", text, re.S)
                if body.strip()]
    if ext in (".docx", ".xlsx", ".xlsm"):
        from core import office
        return [("", office.read_office(path))]
    with open(path, "rb") as f:
        raw = f.read()
    if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return []
    for enc in ("utf-8-sig", "utf-16", "cp1256", "latin-1"):
        try:
            return [("", raw.decode(enc))]
        except UnicodeDecodeError:
            continue
    return []



def _linkish(p):
    return os.path.islink(p) or (hasattr(os.path, "isjunction") and os.path.isjunction(p))


def root_ok(folder):
    """FOLDER and every parent are real folders (no symlink or junction anywhere on the path)."""
    p = os.path.abspath(folder)
    while True:
        if _linkish(p):
            return False
        parent = os.path.dirname(p)
        if parent == p:
            return True
        p = parent

class Knowledge:
    def __init__(self, path, ollama="http://127.0.0.1:11434", embed_model=EMBED_MODEL):
        self.path = path
        self.ollama = ollama
        self.embed_model = embed_model or ""   # "" => keyword-only (BM25), same as before
        self._embed_ok = None                  # None = unknown; False = failed (retried after EMBED_RETRY seconds)
        self._embed_failed_at = 0.0
        self._enriching = False
        self.lock = threading.Lock()
        self._lecture_lock = threading.Lock()
        self.lecture_root = ""
        self.lecture_magika = False
        self.docling_artifacts = os.path.join(os.path.dirname(os.path.abspath(path)), "models", "docling")
        self.job = {"running": False, "done": 0, "total": 0, "current": "", "errors": [],
                    "finished": None, "phase": "", "enriching": 0}
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS folders(path TEXT PRIMARY KEY, added REAL);
                CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, folder TEXT, mtime REAL,
                                                 size INTEGER, chunks INTEGER);
                CREATE TABLE IF NOT EXISTS vecs(path TEXT, ord INTEGER, loc TEXT, text TEXT, vec TEXT,
                                                PRIMARY KEY(path, ord));
                CREATE TABLE IF NOT EXISTS lecture_files(path TEXT PRIMARY KEY, course TEXT, number INTEGER,
                                                         reader TEXT, note TEXT, profile TEXT);
            """)
            try:
                db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING "
                           "fts5(text, path UNINDEXED, loc UNINDEXED, tokenize='unicode61 remove_diacritics 2')")
                self.fts = True
            except sqlite3.OperationalError:
                db.execute("CREATE TABLE IF NOT EXISTS chunks(text TEXT, path TEXT, loc TEXT)")
                self.fts = False

    # ---- embeddings (optional; meaning-based search layers on top of BM25) ------------
    def _embed(self, text):
        """Vector for `text` via the local embeddings model, or None if it isn't available.

        A failure used to switch meaning-search off until Jarvis restarted, so starting Jarvis a
        moment before Ollama (normal at login) left it keyword-only all day. Now it tries again
        after EMBED_RETRY seconds."""
        if self._embed_ok is False and time.time() - self._embed_failed_at > EMBED_RETRY:
            self._embed_ok = None
        if not self.embed_model or self._embed_ok is False:
            return None
        try:
            # num_gpu 0: on the processor, so the main model keeps the whole 8 GB card (see recall.py).
            body = json.dumps({"model": self.embed_model, "prompt": (text or "")[:4000],
                               "keep_alive": EMBED_KEEP_ALIVE, "options": {"num_gpu": 0}}).encode()
            req = urllib.request.Request(self.ollama + "/api/embeddings", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                vec = json.load(r).get("embedding")
            self._embed_ok = bool(vec)
            return vec or None
        except Exception:  # noqa: BLE001 - model not pulled or Ollama down: fall back to keywords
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

    # ---- folders ---------------------------------------------------------------
    def folders(self):
        with self._db() as db:
            rows = db.execute("""SELECT f.path, COUNT(x.path) AS files, COALESCE(SUM(x.chunks),0) AS chunks
                                 FROM folders f LEFT JOIN files x ON x.folder = f.path
                                 GROUP BY f.path ORDER BY f.path""").fetchall()
        return [dict(r) for r in rows]

    def add_folder(self, folder):
        folder = os.path.abspath(folder)
        if not os.path.isdir(folder):
            return {"error": f"No such folder: {folder}"}
        home = os.path.abspath(os.path.expanduser("~"))
        if folder in (home, os.path.abspath(os.sep)) or re.fullmatch(r"[A-Za-z]:\\?", folder):
            return {"error": "That folder is too big to index. Pick a course or project folder."}
        if not root_ok(folder):                   # same rule as the scan, so it is never listed then skipped (#263)
            return {"error": "That folder (or a folder above it) is a link or junction, so it can't be indexed."}
        with self._db() as db:
            db.execute("INSERT OR IGNORE INTO folders VALUES(?,?)", (folder, time.time()))
        self.reindex()
        return {"ok": True, "folder": folder}

    def remove_folder(self, folder):
        with self._db() as db:
            paths = [r["path"] for r in db.execute("SELECT path FROM files WHERE folder=?", (folder,))]
            for p in paths:
                db.execute("DELETE FROM chunks WHERE path=?", (p,))
                db.execute("DELETE FROM vecs WHERE path=?", (p,))
                db.execute("DELETE FROM lecture_files WHERE path=?", (p,))
            db.execute("DELETE FROM files WHERE folder=?", (folder,))
            db.execute("DELETE FROM folders WHERE path=?", (folder,))
        return {"ok": True}

    def set_lectures(self, folder):
        clean = os.path.abspath(folder) if folder else ""
        if clean:
            home = os.path.abspath(os.path.expanduser("~"))
            if (clean.startswith(("\\\\", "//")) or not os.path.isdir(clean) or not root_ok(clean) or clean in (home, os.path.abspath(os.sep))
                    or re.fullmatch(r"[A-Za-z]:\\?", clean)):
                return {"error": "Choose a real course folder. Drive roots, the home folder and linked folders are skipped."}
        if self.lecture_root != clean:
            self.lecture_root = clean
            self.reindex()
        return {"lecture_root": clean}

    def is_lecture(self, path):
        if not self.lecture_root or not path or os.path.splitext(path)[1].lower() not in DOC_EXT:
            return False
        here = os.path.normcase(os.path.abspath(path))
        root = os.path.normcase(self.lecture_root)
        return here.startswith(root.rstrip("\\/") + os.sep) and not _linkish(path) and root_ok(os.path.dirname(path))

    @staticmethod
    def _document_paths(folder, extensions):
        if not root_ok(folder):
            return
        for root, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                       and not _linkish(os.path.join(root, d))]
            for name in names:
                if name.startswith("~$") or os.path.splitext(name)[1].lower() not in extensions:
                    continue
                path = os.path.join(root, name)
                if _linkish(path):
                    continue
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                if 0 < st.st_size <= MAX_FILE:
                    yield path, st

    def _save_document(self, folder, path, stat, pieces, lecture_info=None):
        rows = [(chunk, path, loc) for loc, text in pieces for chunk in _chunks(text)]
        with self.lock, self._db() as db:
            db.execute("DELETE FROM chunks WHERE path=?", (path,))
            db.execute("DELETE FROM vecs WHERE path=?", (path,))
            db.execute("DELETE FROM lecture_files WHERE path=?", (path,))
            db.executemany("INSERT INTO chunks(text, path, loc) VALUES(?,?,?)", rows)
            db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)",
                       (path, folder, stat.st_mtime, stat.st_size, len(rows)))
            if lecture_info:
                db.execute("INSERT INTO lecture_files VALUES(?,?,?,?,?,?)", (path, *lecture_info))

    def _index_lecture(self, folder, path, stat, settings, signature):
        from . import lectures

        with self._lecture_lock:
            with self._db() as db:
                cached = db.execute("""SELECT f.mtime, f.size, l.profile FROM files f
                                       JOIN lecture_files l ON l.path=f.path WHERE f.path=? AND f.folder=?""",
                                    (path, folder)).fetchone()
            if cached and tuple(cached) == (stat.st_mtime, stat.st_size, signature):
                return
            pieces, reader, note = lectures.extract(path, self.docling_artifacts, settings)
            if note:
                logging.getLogger(__name__).info("Lecture reader %s. %s", reader or "unavailable", note)
            self._save_document(folder, path, stat, pieces, (
                lectures.course_name(folder, path), lectures.file_number(path), reader, note, signature))

    def lecture(self, course, number, question):
        from . import lectures

        folder = self.lecture_root
        arabic = bool(re.search(r"[\u0621-\u064a]", question))
        if not folder:
            text = "اختَر مجلد المحاضرات من الإعدادات أولًا." if arabic else lectures.MISSING_FOLDER
            return {"text": text, "preview": "lectures folder not set"}
        candidates = dict(self._document_paths(folder, DOC_EXT))
        path, nearby = lectures.choose(folder, candidates, course, number)
        if not path:
            labels = [f"- {os.path.basename(p)} ({lectures.course_name(folder, p)})" for p in nearby]
            text = ("لم أجد محاضرة واحدة تطابق طلبك." if arabic else
                    "I couldn’t identify a single matching lecture.")
            if labels:
                text += ("\nأقرب الملفات:\n" if arabic else "\nClosest matches:\n") + "\n".join(labels)
            return {"text": text, "preview": "lecture not identified"}
        settings = lectures.profile(self.docling_artifacts, self.lecture_magika)
        self._index_lecture(folder, path, candidates[path], settings, json.dumps(settings, sort_keys=True))
        with self._db() as db:
            info = db.execute("SELECT reader, note FROM lecture_files WHERE path=?", (path,)).fetchone()
            rows = db.execute("SELECT loc, text FROM chunks WHERE path=? ORDER BY rowid", (path,)).fetchall()
        if not rows:
            unavailable = "لم أجد نصًا يمكن قراءته." if arabic else "No readable text was found."
            detail = (info["note"] or unavailable) if info and not info["reader"] else unavailable
            return {"text": f"{os.path.basename(path)}: {detail}", "preview": "lecture unreadable"}
        return {"text": lectures.source_text(folder, path, rows, question), "lecture_read": True,
                "reader_note": info["note"] if info else "", "preview": f"read {os.path.basename(path)}"}

    # ---- indexing --------------------------------------------------------------
    _job_lock = threading.Condition()
    _generation = 0                          # finished passes, so wait=True can wait for ITS pass (Codex #256)

    def reindex(self, wait=False):
        with self._job_lock:                 # reserve the flag before the worker starts (Codex #249)
            target = self._generation + (2 if self.job["running"] else 1)
            if self.job["running"]:
                self._again = True           # a file changed mid-scan: scan once more when this one ends
            else:
                self.job["running"] = True
                try:
                    threading.Thread(target=self._worker, daemon=True).start()
                except Exception:            # noqa: BLE001 - never leave "running" stuck on
                    self.job["running"] = False
                    raise
            if wait:
                while self._generation < target:
                    self._job_lock.wait(timeout=600)
                    if not self.job["running"] and not getattr(self, "_again", False):
                        break
            return {"ok": True, "running": bool(self.job["running"]), "generation": self._generation}

    def _worker(self):
        """One thread runs every queued pass, so a coalesced rerun never needs a second thread start (#260)."""
        while True:
            try:
                self._reindex()
            finally:
                with self._job_lock:
                    again, self._again = getattr(self, "_again", False), False
                    self._generation += 1
                    if not again:
                        self.job.update(running=False, current="", finished=time.time(), phase="done", enriching=0)
                    self._job_lock.notify_all()
            if not again:
                return

    def _reindex(self):
        job = self.job
        job.update(running=True, done=0, total=0, current="", errors=[], finished=None,
                   phase="keyword", enriching=0)
        try:
            from . import lectures

            lecture_root = self.lecture_root
            settings = lectures.profile(self.docling_artifacts, self.lecture_magika) if lecture_root else {}
            signature = json.dumps(settings, sort_keys=True)
            with self._db() as db:
                folders = [r["path"] for r in db.execute("SELECT path FROM folders")]
                known = {r["path"]: (r["mtime"], r["size"], r["folder"]) for r in db.execute("SELECT * FROM files")}
                tagged = {r["path"]: r["profile"] for r in db.execute("SELECT path, profile FROM lecture_files")}
            # The lecture folder is a separate opt-in source with the same files and FTS tables.
            sources = [(f, TEXT_EXT | DOC_EXT, False) for f in folders]
            if lecture_root:
                sources.insert(0, (lecture_root, DOC_EXT, True))
            todo, seen = [], set()
            for folder, extensions, is_lecture in sources:
                if not root_ok(folder):
                    job["errors"].append(f"skipped linked folder: {folder}")
                    continue
                for path, st in self._document_paths(folder, extensions):
                    if path in seen:
                        continue
                    seen.add(path)
                    old = known.get(path)
                    wanted_profile = signature if is_lecture else None
                    if old != (st.st_mtime, st.st_size, folder) or tagged.get(path) != wanted_profile:
                        todo.append((folder, path, st, is_lecture))
            job["total"] = len(todo)
            with self._db() as db:
                for path in set(known) - seen:
                    db.execute("DELETE FROM chunks WHERE path=?", (path,))
                    db.execute("DELETE FROM vecs WHERE path=?", (path,))
                    db.execute("DELETE FROM files WHERE path=?", (path,))
                    db.execute("DELETE FROM lecture_files WHERE path=?", (path,))
            # Populate FTS with readable blocks before background meaning search.
            for folder, path, st, is_lecture in todo:
                job["current"] = os.path.basename(path)
                try:
                    if is_lecture:
                        self._index_lecture(folder, path, st, settings, signature)
                    else:
                        self._save_document(folder, path, st, extract(path))
                except Exception as exc:  # one corrupt file must not stop the index
                    job["errors"].append(f"{os.path.basename(path)}: {type(exc).__name__}")
                    if not is_lecture:
                        self._save_document(folder, path, st, [])
                job["done"] += 1
            # PHASE 2 — meaning search (slower): embed chunks in the background. The folder already
            # works by keyword while this fills in.
            self._embed_pending(job)
        except Exception as exc:  # noqa: BLE001
            job["errors"].append(f"{type(exc).__name__}: {exc}")
        finally:
            job.update(current="", phase="keyword")      # _worker decides whether this was the last pass

    def _embed_pending(self, job=None):
        """Build meaning-search vectors for any indexed chunks that don't have them yet. Safe to run
        any time; if the embed model isn't available it simply leaves the index keyword-only."""
        if not self.embed_model or self._embed_ok is False:
            return
        with self._db() as db:
            paths = [r["path"] for r in db.execute(
                "SELECT path FROM files WHERE chunks > 0 AND "
                "path NOT IN (SELECT DISTINCT path FROM vecs) ORDER BY path")]
        if job is not None:
            job.update(phase="meaning", enriching=len(paths))
        for p in paths:
            with self._db() as db:
                chunks = db.execute("SELECT text, loc FROM chunks WHERE path=?", (p,)).fetchall()
            vrows = []
            for i, c in enumerate(chunks):
                vec = self._embed(c["text"])
                if vec is None:                       # embedder unavailable: stop, leave the rest keyword-only
                    if job is not None:
                        job["enriching"] = 0
                    return
                vrows.append((p, i, c["loc"], c["text"], json.dumps(vec)))
            if vrows:
                with self.lock, self._db() as db:
                    db.execute("DELETE FROM vecs WHERE path=?", (p,))
                    db.executemany("INSERT INTO vecs(path, ord, loc, text, vec) VALUES(?,?,?,?,?)", vrows)
            if job is not None and job["enriching"]:
                job["enriching"] -= 1

    # ---- searching -------------------------------------------------------------
    def search(self, query, k=6):
        """Hybrid retrieval: keyword (BM25) candidates plus, when the embed model is present,
        meaning-based (cosine) candidates. Falls back to pure keyword if embeddings aren't available,
        so behaviour is unchanged until `ollama pull nomic-embed-text` is done."""
        words = [w for w in re.findall(r"\w+", query or "", flags=re.U) if len(w) > 1]
        if not words:
            return []
        lowered = [w.lower() for w in words]
        cand = {}                          # (path, text) -> {text, path, loc, bm25, cos}
        with self._db() as db:
            if self.fts:
                match = " OR ".join('"' + w + '"' for w in words[:16])
                rows = db.execute("""SELECT text, path, loc, bm25(chunks) AS score FROM chunks
                                     WHERE chunks MATCH ? ORDER BY score LIMIT ?""",
                                  (match, k * 4)).fetchall()
            else:
                rows = db.execute("SELECT text, path, loc, 0 AS score FROM chunks WHERE text LIKE ? LIMIT ?",
                                  (f"%{words[0]}%", k * 4)).fetchall()
            for r in rows:
                cand[(r["path"], r["text"])] = {"text": r["text"], "path": r["path"], "loc": r["loc"],
                                                "bm25": r["score"], "cos": None}
        from .arabic_skills import normalize_query

        qvec = self._embed(normalize_query(query))          # by MEANING, not just words — "stop SSH brute-force" ~ "fail2ban"
        if qvec and not self.job["running"] and not self._enriching:
            # files indexed while the embed model was down have no vectors yet: fill them in now
            self._enriching = True

            def fill():
                try:
                    self._embed_pending()
                finally:
                    self._enriching = False
            threading.Thread(target=fill, daemon=True).start()
        if qvec:
            with self._db() as db:
                vrows = db.execute("SELECT path, loc, text, vec FROM vecs").fetchall()
            scored = sorted(((self._cosine(qvec, json.loads(r["vec"])), r) for r in vrows),
                            key=lambda x: -x[0])
            for c, r in scored[:k * 4]:
                key = (r["path"], r["text"])
                if key in cand:
                    cand[key]["cos"] = c
                else:
                    cand[key] = {"text": r["text"], "path": r["path"], "loc": r["loc"], "bm25": 0.0, "cos": c}
        items = list(cand.values())
        for x in items:
            x["hits"] = sum(1 for w in lowered if w in x["text"].lower())
        use_sem = bool(qvec) and any(x["cos"] is not None for x in items)
        if use_sem:                        # meaning first, with a small nudge for exact-word overlap
            items.sort(key=lambda x: -((x["cos"] or 0.0) + 0.05 * x["hits"]))
        else:                              # original keyword behaviour: most query words, then BM25
            items.sort(key=lambda x: (-x["hits"], x["bm25"]))
        results, per_file = [], {}
        fresh, lecture_paths = {}, set()
        with self._db() as db:
            for path in {x["path"] for x in items}:
                indexed = db.execute("""SELECT f.mtime, f.size, l.path AS lecture_path FROM files f
                                        LEFT JOIN lecture_files l ON l.path=f.path WHERE f.path=?""",
                                     (path,)).fetchone()
                try:
                    st = os.stat(path)
                except OSError:
                    fresh[path] = False
                    continue
                fresh[path] = indexed is not None and (st.st_mtime, st.st_size) == (indexed["mtime"], indexed["size"])
                if indexed and indexed["lecture_path"]:
                    fresh[path] = fresh[path] and self.is_lecture(path)
                    lecture_paths.add(path)
        for x in items:                    # max 2 chunks per file
            if not fresh[x["path"]] or per_file.get(x["path"], 0) >= 2:
                continue
            per_file[x["path"]] = per_file.get(x["path"], 0) + 1
            results.append({"file": os.path.basename(x["path"]), "path": x["path"], "loc": x["loc"],
                            "text": x["text"], "hits": x["hits"], "score": x["bm25"],
                            "words": len(set(lowered)), "cos": x["cos"], "lecture": x["path"] in lecture_paths})
            if len(results) >= k:
                break
        return results[:k]

    # ---- finding a file by its name: "lecture 6", "blockchain lec 6", "محاضرة ٦" -------------
    def files(self):
        with self._db() as db:
            return [r["path"] for r in db.execute("SELECT path FROM files")]

    def find(self, query, limit=5, paths=None):
        """Files whose names match the request, best first: [{"path", "name", "score"}].
        A number in the request ("lecture 6") must appear as a number in the file name.
        paths: look at these files instead of the indexed ones."""
        q = (query or "").translate(ARABIC_DIGITS).lower()
        for word, num in NUMBER_WORDS.items():
            q = re.sub(rf"\b{word}\b", str(num), q)
        nums = {int(n) for n in re.findall(r"(?<![\d.])(\d{1,3})(?![\d.])", q)}
        words = {w for w in re.findall(r"[a-z\u0600-\u06ff]{3,}", q) if w not in FIND_SKIP}
        out = []
        for path in (paths if paths is not None else self.files()):
            name = os.path.basename(path)
            stem = os.path.splitext(name)[0].lower().translate(ARABIC_DIGITS)
            stem_nums = {int(n) for n in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", re.sub(r"[a-z]{2,4}\d{3,4}", " ", stem))}
            if nums and not nums & stem_nums:
                continue
            tokens = set(re.findall(r"[a-z\u0600-\u06ff]{3,}", stem + " " + os.path.basename(os.path.dirname(path)).lower()))
            score = 3 * len(nums & stem_nums) + sum(1 for w in words if any(t.startswith(w[:5]) for t in tokens))
            if re.search(r"\b(lec|lecture|slides?|ch|chapter|week|session)\b|محاضر", stem):
                score += 1
            if score > 0 and os.path.splitext(name)[1].lower() in DOC_EXT | {".txt", ".md"}:
                out.append({"path": path, "name": name, "score": score})
        out.sort(key=lambda x: (-x["score"], x["name"]))
        return out[:limit]

    def status(self):
        job = dict(self.job)
        job["errors"] = job["errors"][-5:]
        return {"folders": self.folders(), "job": job}


def folder_files(folder, depth=3):
    """Document files in a folder and its subfolders (a few levels), for a folder he just typed."""
    out, base = [], os.path.abspath(folder).rstrip("\\/")
    for root, dirs, files in os.walk(base):
        if root[len(base):].count(os.sep) >= depth:
            dirs[:] = []
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        out += [os.path.join(root, f) for f in files if os.path.splitext(f)[1].lower() in DOC_EXT | {".txt", ".md"}]
    return out

