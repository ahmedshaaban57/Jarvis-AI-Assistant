"""
Watch a log or file and get told the moment something shows up in it.

Point Jarvis at a file and a thing to look for ("error", "Failed password", a regex) and it tails the
file in the background. When a new line matches, it fires a notice into the chat — handy in labs:
watch /var/log/auth.log for "Failed password", or a tool's output file for "error", and keep working.

Pure-Python and offline: it polls the file's size every few seconds and reads only what's new, so it's
cheap and needs nothing installed. File rotation/truncation is handled (if the file shrinks, it starts
over). Only lines added AFTER a watch is created are reported, not the existing contents.
"""

import json
import os
import re
import threading
import time
import uuid

POLL_SECONDS = 4
MAX_LINE = 400                 # a matched line is trimmed to this before it's reported


class _Job:
    def __init__(self, d):
        self.id = d["id"]
        self.path = d["path"]
        self.pattern = d["pattern"]
        self.created = d.get("created", time.time())
        self.pos = d.get("pos", 0)        # byte offset read up to (runtime; reset on load to file end)
        self.hits = 0
        try:
            self._rx = re.compile(self.pattern, re.I)
        except re.error:                  # not a valid regex: treat it as plain text to find
            self._rx = None

    def matches(self, line):
        return bool(self._rx.search(line)) if self._rx else (self.pattern.lower() in line.lower())

    def public(self):
        return {"id": self.id, "path": self.path, "pattern": self.pattern,
                "created": self.created, "hits": self.hits}


class Watcher:
    def __init__(self, store_path, on_match=None):
        """store_path: JSON file of saved watches. on_match(job_public, line): called for each match."""
        self.store = store_path
        self.on_match = on_match or (lambda job, line: None)
        self.lock = threading.Lock()
        self.jobs = {}
        self._stop = False
        self._load()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # ---- persistence -----------------------------------------------------------------
    def _load(self):
        try:
            with open(self.store, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, json.JSONDecodeError):
            saved = []
        for d in saved:
            job = _Job(d)
            job.pos = self._end_of(job.path)      # only report NEW lines after a restart
            self.jobs[job.id] = job

    def _save(self):
        with open(self.store, "w", encoding="utf-8") as f:
            json.dump([{"id": j.id, "path": j.path, "pattern": j.pattern, "created": j.created}
                       for j in self.jobs.values()], f, indent=1)

    @staticmethod
    def _end_of(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0

    # ---- the watch list --------------------------------------------------------------
    def add(self, path, pattern):
        path, pattern = (path or "").strip(), (pattern or "").strip()
        if not path or not pattern:
            return {"error": "Give a file to watch and something to look for."}
        job = _Job({"id": uuid.uuid4().hex[:12], "path": os.path.abspath(path), "pattern": pattern,
                    "created": time.time()})
        job.pos = self._end_of(job.path)          # start from the end: only new lines count
        with self.lock:
            self.jobs[job.id] = job
            self._save()
        return {"ok": True, "job": job.public(), "exists": os.path.exists(job.path)}

    def remove(self, job_id):
        with self.lock:
            self.jobs.pop(job_id, None)
            self._save()
        return {"ok": True}

    def list(self):
        with self.lock:
            return [dict(j.public(), exists=os.path.exists(j.path)) for j in self.jobs.values()]

    # ---- the actual tailing (pure; the loop just calls this) -------------------------
    def check_once(self):
        """Read what's new in each watched file and return [(job_public, line), ...] for matches.
        Advances each watch's read position by whole lines only."""
        out = []
        with self.lock:
            jobs = list(self.jobs.values())
        for job in jobs:
            try:
                size = os.path.getsize(job.path)
            except OSError:
                continue                          # file not there (yet): skip, try again next time
            if size < job.pos:                    # truncated or rotated: start over
                job.pos = 0
            if size <= job.pos:
                continue
            try:
                with open(job.path, "rb") as f:
                    f.seek(job.pos)
                    data = f.read(size - job.pos)
            except OSError:
                continue
            cut = data.rfind(b"\n")
            if cut == -1:                         # no complete new line yet; wait for more
                continue
            chunk = data[:cut + 1]
            job.pos += len(chunk)
            for line in chunk.decode("utf-8", "replace").splitlines():
                line = line.strip()
                if line and job.matches(line):
                    job.hits += 1
                    out.append((job.public(), line[:MAX_LINE]))
        return out

    def _loop(self):
        while not self._stop:
            try:
                for job, line in self.check_once():
                    self.on_match(job, line)
            except Exception:  # noqa: BLE001 - a watcher must never crash the server
                pass
            time.sleep(POLL_SECONDS)

    def stop(self):
        self._stop = True
