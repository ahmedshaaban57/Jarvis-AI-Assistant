"""
Offline manuals: every doc page Jarvis reads online is kept as a small Markdown file in data/manuals, a folder
that Knowledge indexes, so the same page can be searched later with no internet (search_my_files).
Idea from Open Ultron ("search saved docs offline"); Ahmed approved 11 Dec 2026. Uses the existing Knowledge
SQLite full-text index: no new model, no download, no extra RAM. Capped at MAX_BYTES (oldest pages go first).
Turn off with "save_pages_offline": false in config.json.
"""

import hashlib
import os
import re
import threading
import time
import urllib.parse

MAX_BYTES = 200 * 1024 * 1024
MAX_PAGE = 2 * 1024 * 1024          # one page never pushes others out
MIN_TEXT = 400
PUBLIC_KEYS = {"page", "lang", "hl", "v", "version", "tab", "view", "section", "chapter"}
CRED_QUERY = re.compile(r"(?i)(?:^|[&;])[^=&]*(?:token|key|secret|sig|signature|auth|pass|pwd|session|sid|code|"
                        r"credential|access)[^=&]*=")
SKIP_HOSTS = re.compile(r"(^|\.)(google\.|bing\.com|duckduckgo\.com|facebook\.com|instagram\.com|x\.com|"
                        r"twitter\.com|tiktok\.com|youtube\.com|accounts\.|login\.)", re.I)


def _slug(text, n=70):
    s = re.sub(r"[^\w\-]+", "-", text.lower()).strip("-")
    return (s or "page")[:n]


class Manuals:
    def __init__(self, folder):
        self.folder = os.path.abspath(folder)
        self._lock = threading.Lock()

    @staticmethod
    def canonical(url):
        """Public page address only: no login part, no query or fragment (they can carry tokens)."""
        u = urllib.parse.urlsplit(url or "")
        if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
            return ""
        if u.fragment and not re.fullmatch(r"[\w.-]{1,80}", urllib.parse.unquote(u.fragment)):
            return ""                         # "#login=..." style fragments are never kept (Codex #256)
        if u.query:
            return ""                         # pages with parameters are never kept: page=1 vs 2, "a=1;token=x" (#260)
        try:
            port = u.port
        except ValueError:
            return ""
        host = u.hostname.lower()
        if ":" in host:
            host = f"[{host}]"                # IPv6 literal
        if port and port != {"http": 80, "https": 443}[u.scheme]:
            host += f":{port}"
        return urllib.parse.urlunsplit((u.scheme, host, u.path or "/", "", ""))

    @staticmethod
    def _linkish(p):
        return os.path.islink(p) or (hasattr(os.path, "isjunction") and os.path.isjunction(p))

    def root_ok(self):
        """The manuals folder itself and its parents up to data/ are real folders, not links or junctions."""
        p = self.folder
        for _ in range(3):
            if self._linkish(p):
                return False
            p = os.path.dirname(p)
        return True

    def _inside(self, path):
        """Resolved PATH is in the manuals folder, and no folder on the way is a link or junction."""
        if not self.root_ok():
            return False
        root = os.path.realpath(self.folder)
        if os.path.commonpath([root, os.path.realpath(path)]) != root:
            return False
        p = os.path.dirname(os.path.abspath(path))
        while len(p) >= len(self.folder):
            if os.path.islink(p) or (hasattr(os.path, "isjunction") and os.path.isjunction(p)):
                return False
            if p == self.folder:
                break
            p = os.path.dirname(p)
        return True

    def path_for(self, url, title):
        canon = self.canonical(url)
        u = urllib.parse.urlsplit(canon)
        label = _slug((u.path or "/").strip("/").replace("/", "-") or "index", 50)
        digest = hashlib.sha1(canon.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]   # distinct URLs never share a file
        path = os.path.join(self.folder, _slug(u.netloc or "site", 60), f"{label}-{digest}.md")
        if os.path.commonpath([self.folder, os.path.abspath(path)]) != self.folder:
            raise ValueError("manual path outside the manuals folder")
        return path

    def save(self, url, title, text):
        """Keep one fetched page. Returns the saved path, or "" when the page isn't worth keeping."""
        canon = self.canonical(url)
        if not canon or SKIP_HOSTS.search(urllib.parse.urlsplit(canon).hostname):
            return ""
        text = (text or "").strip()
        if len(text) < MIN_TEXT:
            return ""
        if not title or "://" in title or "?" in title or "@" in title:
            title = canon                       # a title made from the raw URL could carry its query
        body = (f"# {title}\n\nSource: {canon}\nSaved: {time.strftime('%Y-%m-%d')} "
                "(offline copy kept by Jarvis; check the source for updates)\n\n" + text + "\n")
        if len(body.encode("utf-8")) > min(MAX_PAGE, MAX_BYTES):
            return ""
        path = self.path_for(canon, title)
        with self._lock:
            if not self._inside(path):        # checked before any folder is created (Codex #256)
                return ""
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if self._linkish(path) or not self._inside(path):
                return ""
            tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(body)
            os.replace(tmp, path)
            self._trim(keep=path)
            return path if os.path.isfile(path) else ""

    def _files(self):
        out = []
        if not os.path.isdir(self.folder) or not self.root_ok():
            return out
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = [d for d in dirs if self._inside(os.path.join(root, d, "x"))]   # never follow links out
            for f in files:
                if f.endswith(".md") and not os.path.islink(os.path.join(root, f)):
                    p = os.path.join(root, f)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    out.append((st.st_mtime, st.st_size, p))
        return out

    def _trim(self, keep=""):
        files = sorted(f for f in self._files() if f[2] != keep)
        total = sum(size for _, size, _ in self._files())
        while files and total > MAX_BYTES:
            _, size, p = files.pop(0)
            try:
                os.remove(p)
                total -= size
            except OSError:
                pass

    def stats(self):
        files = self._files()
        return {"pages": len(files), "bytes": sum(s for _, s, _ in files)}
