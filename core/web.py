"""
Web search and page reading, so the local model can answer about current things and cite
its sources. No API key, no account.

Idea from Perplexica and Open WebUI (search, read the pages, answer with citations).
Search uses DuckDuckGo's plain HTML page. If you run your own SearXNG, put its address in
config.json ("searxng": "http://127.0.0.1:8888") and that is used instead.
"""

import html
import io
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
MAX_DOWNLOAD = 3 * 1024 * 1024


PROBES = [("1.1.1.1", 443), ("8.8.8.8", 443), ("lite.duckduckgo.com", 443), ("www.bing.com", 443), ("1.1.1.1", 53)]


def _reach(host, port, timeout):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except OSError:
        return False


_ONLINE_CACHE = [0.0, False]           # [expiry timestamp, last result]


def online_cached(ttl=15, **kw):
    """online(), but the answer is reused for a few seconds. A probe can take up to 9s when the
    laptop is offline, so caching it keeps repeated checks in one turn (and back-to-back turns)
    from stalling again and again."""
    import time
    now = time.time()
    if now < _ONLINE_CACHE[0]:
        return _ONLINE_CACHE[1]
    res = online(**kw)
    _ONLINE_CACHE[0] = now + ttl
    _ONLINE_CACHE[1] = res
    return res


def known_offline():
    """True only when a recent check already found no connection. Never probes, so it's safe to
    call on hot paths (like trimming the tool list): if we don't know, it returns False."""
    import time
    return time.time() < _ONLINE_CACHE[0] and not _ONLINE_CACHE[1]


def online(timeout=3, second_chance=6):
    """True if any of a few well-known places answers. One blocked address (some networks block
    1.1.1.1) mustn't make Jarvis think the laptop is offline. All are tried at once, and a slow or
    hiccuping connection gets a second, longer try before Jarvis calls it offline."""
    import concurrent.futures as cf
    for wait in (timeout, second_chance):
        if not wait:
            continue
        with cf.ThreadPoolExecutor(len(PROBES)) as pool:
            jobs = [pool.submit(_reach, h, p, wait) for h, p in PROBES]
            for job in cf.as_completed(jobs):
                if job.result():
                    return True
    return False


class _PublicOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """A public page can answer "go to http://127.0.0.1:8765/" (or your router). urllib would follow
    that silently, past the private-address check, and hand the model Jarvis's own page (with its key)
    or a home-network page. Every redirect is checked like the first address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme not in ("http", "https"):
            raise urllib.error.URLError(f"redirect to a {u.scheme or 'non-web'} address refused")
        if is_private_host(u.hostname):
            raise urllib.error.URLError("redirect to this laptop or your home network refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_PublicOnlyRedirects)


def _open(req, timeout):
    return _OPENER.open(req, timeout=timeout)


def _get(url, data=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Accept-Language": "en-US,en;q=0.8,ar;q=0.6"})
    with _open(req, timeout) as r:
        return r.read(MAX_DOWNLOAD), r.headers.get_content_type(), r.geturl()


# ---- search ---------------------------------------------------------------------
class _DDG(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results, self.cur, self.field = [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "a" and "result__a" in cls:
            self.cur = {"title": "", "url": _ddg_url(a.get("href", "")), "snippet": ""}
            self.results.append(self.cur)
            self.field = "title"
        elif tag in ("a", "div", "td") and "result__snippet" in cls and self.cur is not None:
            self.field = "snippet"

    def handle_endtag(self, tag):
        if tag in ("a", "div", "td"):
            self.field = None

    def handle_data(self, data):
        if self.cur is not None and self.field:
            self.cur[self.field] += data


def _ddg_url(href):
    if href.startswith("//"):
        href = "https:" + href
    q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
    return q.get("uddg", [href])[0]


def parse_ddg(page):
    p = _DDG()
    p.feed(page)
    out = []
    for r in p.results:
        url = r["url"]
        if not url.startswith("http") or "duckduckgo.com/y.js" in url:   # skip ads
            continue
        out.append({"title": " ".join(r["title"].split()), "url": url,
                    "snippet": " ".join(r["snippet"].split())})
    return out


_TAG = re.compile(r"<[^>]+>")


def _clean(fragment):
    return " ".join(html.unescape(_TAG.sub(" ", fragment or "")).split())


def parse_ddg_lite(page):
    links = re.findall(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*class=[\"']result-link[\"'][^>]*>(.*?)</a>", page, re.S | re.I)
    snippets = re.findall(r"<td[^>]*class=[\"']result-snippet[\"'][^>]*>(.*?)</td>", page, re.S | re.I)
    out = []
    for i, (href, title) in enumerate(links):
        url = _ddg_url(html.unescape(href))
        if url.startswith("http") and "duckduckgo.com/y.js" not in url:
            out.append({"title": _clean(title), "url": url, "snippet": _clean(snippets[i]) if i < len(snippets) else ""})
    return out


def parse_mojeek(page):
    out = []
    for block in re.split(r"<li[^>]*>", page)[1:]:
        m = re.search(r"<a[^>]+class=[\"'][^\"']*\btitle\b[^\"']*[\"'][^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", block, re.S | re.I) or \
            re.search(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*class=[\"'][^\"']*\btitle\b[^\"']*[\"'][^>]*>(.*?)</a>", block, re.S | re.I)
        if not m:
            continue
        snip = re.search(r"<p[^>]*class=[\"']s[\"'][^>]*>(.*?)</p>", block, re.S | re.I)
        if m.group(1).startswith("http"):
            out.append({"title": _clean(m.group(2)), "url": html.unescape(m.group(1)), "snippet": _clean(snip.group(1)) if snip else ""})
    return out


def _bing_url(href):
    href = html.unescape(href)
    if "bing.com/ck/a" in href:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
        u = (q.get("u") or [""])[0]
        if u.startswith("a1"):
            import base64
            try:
                b = u[2:]
                return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8", "replace")
            except ValueError:
                return href
    return href


def parse_bing(page):
    out = []
    for block in re.split(r"<li[^>]*class=[\"'][^\"']*\bb_algo\b[^\"']*[\"'][^>]*>", page)[1:]:
        m = re.search(r"<h2[^>]*>.*?<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", block, re.S | re.I)
        if not m:
            continue
        snip = re.search(r"<p[^>]*>(.*?)</p>", block, re.S | re.I)
        url = _bing_url(m.group(1))
        if url.startswith("http"):
            out.append({"title": _clean(m.group(2)), "url": url, "snippet": _clean(snip.group(1)) if snip else ""})
    return out


# Order from Ahmed's self-test (Nov 2026): Lite and Bing answer; the main DuckDuckGo page shows a
# robot check and Mojeek returns its home page, so those are only last resorts.
ENGINES = [
    ("duckduckgo-lite", lambda q: _get("https://lite.duckduckgo.com/lite/",
                                       data=urllib.parse.urlencode({"q": q}).encode()), parse_ddg_lite),
    ("bing", lambda q: _get("https://www.bing.com/search?" + urllib.parse.urlencode({"q": q, "setlang": "en"})),
     parse_bing),
    ("duckduckgo", lambda q: _get("https://html.duckduckgo.com/html/",
                                  data=urllib.parse.urlencode({"q": q, "kl": "wt-wt"}).encode()), parse_ddg),
    ("mojeek", lambda q: _get("https://www.mojeek.com/search?" + urllib.parse.urlencode({"q": q})), parse_mojeek),
]
LAST = []          # what each engine did on the last search, for the self-test and the log


def search(query, n=6, searxng=None):
    """Tries each search engine in turn and returns the first one's results."""
    LAST.clear()
    if searxng:
        raw, _, _ = _get(searxng.rstrip("/") + "/search?" +
                         urllib.parse.urlencode({"q": query, "format": "json"}))
        items = json.loads(raw.decode("utf-8")).get("results", [])
        return [{"title": i.get("title", ""), "url": i.get("url", ""),
                 "snippet": i.get("content", "")} for i in items[:n]]
    for name, fetch_page, parse in ENGINES:
        try:
            raw, _, _ = fetch_page(query)
            page = raw.decode("utf-8", "replace")
            results = parse(page)
            LAST.append({"engine": name, "count": len(results), "bytes": len(raw),
                         "sample": "" if results else re.sub(r"\s+", " ", page[:1500])})
            if results:
                return results[:n]
        except Exception as exc:  # noqa: BLE001 - try the next engine
            LAST.append({"engine": name, "count": 0, "error": f"{type(exc).__name__}: {exc}"})
    return []


# ---- reading pages ------------------------------------------------------------------
class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "aside",
            "iframe", "template", "button", "select"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "section",
             "article", "table", "ul", "ol", "blockquote", "dt", "dd"}

    def __init__(self, base=""):
        super().__init__(convert_charrefs=True)
        self.base, self.href = base, ""
        self.parts, self.skip, self.title, self.in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag == "a" and not self.skip and self.base:
            self.href = ""
            raw = (dict(attrs).get("href") or "").strip()
            if raw and not raw.startswith("#") and len(raw) <= 500:
                try:
                    link = urllib.parse.urlsplit(urllib.parse.urljoin(self.base, raw))
                    if (link.scheme in ("http", "https") and link.hostname and link.username is None
                            and not link.query and not link.fragment):
                        self.href = link.geturl()
                except ValueError:
                    pass
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.parts.append("## ")

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            if not self.skip:
                self.parts.append(" (" + self.href + ")")
            self.href = ""
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def html_to_text(page, base=""):
    p = _Text(base)
    p.feed(page)
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n\s*", "\n\n", text)
    lines = [ln.strip() for ln in text.split("\n")]
    text = "\n".join(ln for ln in lines if len(ln) > 1 or not ln)
    return html.unescape(p.title.strip()), text.strip()


def is_private_host(host):
    """True for this laptop and home-network addresses. The model may only read public pages."""
    host = (host or "").strip("[]").lower()
    if host in ("localhost", "") or host.endswith(".local") or host.endswith(".localhost"):
        return True
    try:
        infos = socket.getaddrinfo(host, None)
        addrs = {i[4][0] for i in infos}
    except OSError:
        return False
    for a in addrs:
        ip = ipaddress.ip_address(a.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return True
    return False


def script_anchors(page, base):
    """Look for literal anchors in one same-origin asset. Never evaluate script."""
    match = re.search(r"""<script\s+src=["']?(/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.js)(?=["'\s>])""",
                      page, re.I)
    if not match or ".." in match[1] or not base.startswith("https://"):
        return ""
    try:
        src = urllib.parse.urljoin(base, match[1])
        raw, kind, final = _get(src, timeout=5)
        if final != src or kind not in ("application/javascript", "text/javascript"):
            return ""
        anchors = re.findall(r"<a\s+href=[^>]{1,500}>[^<]{1,100}</a>", raw[:128000].decode("utf8", "replace"), re.I)
        return "\n".join(html_to_text(a, base)[1] for a in anchors[:10])
    except (OSError, ValueError):
        return ""


def fetch(url, max_chars=12000, include_links=False):
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https"):
        raise ValueError("Only http and https pages can be read.")
    if is_private_host(u.hostname):
        raise ValueError("Jarvis doesn't read pages on this laptop or your home network.")
    raw, ctype, final = _get(url)
    if ctype == "application/pdf" or final.lower().endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        text = "\n".join((p.extract_text() or "") for p in reader.pages[:40])
        title = final.rsplit("/", 1)[-1]
    elif ctype.startswith("text/html") or ctype == "application/xhtml+xml":
        page = raw.decode("utf-8", "replace")
        title, text = html_to_text(page, final)
        if include_links and not re.search(r"<a\s", page, re.I):
            extra = script_anchors(page, final)
            if extra:
                text += "\nLink text found in the page script (not executed):\n" + extra
    elif ctype.startswith("text/") or ctype in ("application/json", "application/xml"):
        title, text = final.rsplit("/", 1)[-1], raw.decode("utf-8", "replace")
    else:
        raise ValueError(f"That page is a {ctype} file, not text.")
    if len(text) > max_chars:
        text = text[:max_chars] + "\n[... page cut here ...]"
    return {"title": title or final, "url": final, "text": text}


# ---- research (search, then read the top pages, in one step) -------------------------
def research(query, pages=3, per_page=4500, n=6, searxng=None):
    """Search, then read the top few result pages at once, so the local model gets real source
    text (not just snippets) in a single tool call. Returns {"sources": [...], "read": k, "bytes": b}.
    Each source has title/url/snippet and, for the pages actually read, text. Pages that fail to
    load keep their snippet so nothing is lost. Reads are capped to respect a limited connection."""
    import concurrent.futures as cf
    results = search(query, n=n, searxng=searxng)
    if not results:
        return {"sources": [], "read": 0, "bytes": 0}
    pages = max(0, min(pages, len(results)))
    sources = [dict(r) for r in results]

    def _read(idx):
        try:
            got = fetch(sources[idx]["url"], max_chars=per_page)
            return idx, got["text"], len(got["text"])
        except Exception as exc:  # noqa: BLE001 - a dead link just keeps its snippet
            return idx, None, 0

    read, total = 0, 0
    if pages:
        with cf.ThreadPoolExecutor(pages) as pool:
            for idx, text, nbytes in pool.map(_read, range(pages)):
                if text:
                    sources[idx]["text"] = text
                    read += 1
                    total += nbytes
    return {"sources": sources, "read": read, "bytes": total}


# ---- downloading files and GitHub repos (for use offline afterwards) -----------------
def _human(nbytes):
    n = float(nbytes)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def head_size(url, timeout=15):
    """Best-effort Content-Length (bytes) for a URL, or None. Used to show the size before
    committing to a download on a limited connection."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA}, method="HEAD")
        with _open(req, timeout) as r:
            cl = r.headers.get("Content-Length")
            return int(cl) if cl and cl.isdigit() else None
    except Exception:  # noqa: BLE001 - many hosts refuse HEAD; the download still works
        return None


def download(url, dest, max_bytes=80 * 1024 * 1024, timeout=60):
    """Stream a public URL to a file on disk, stopping if it exceeds max_bytes. Returns
    {"path", "bytes"}. Raises ValueError for a non-public or oversized target."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https"):
        raise ValueError("Only http and https downloads are allowed.")
    if is_private_host(u.hostname):
        raise ValueError("Jarvis doesn't download from this laptop or your home network.")
    import os as _os
    _os.makedirs(_os.path.dirname(_os.path.abspath(dest)), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    got = 0
    with _open(req, timeout) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(64 * 1024)
            if not chunk:
                break
            got += len(chunk)
            if got > max_bytes:
                f.close()
                _os.remove(dest)
                raise ValueError(f"The file is larger than the {_human(max_bytes)} limit; stopped to save your data.")
            f.write(chunk)
    return {"path": dest, "bytes": got}


_REPO_RE = re.compile(r"(?:github\.com[/:])?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def normalize_repo(repo):
    """'owner/name', a full https URL or an ssh URL -> ('owner', 'name'). Raises ValueError."""
    repo = (repo or "").strip()
    repo = re.sub(r"^https?://", "", repo).rstrip("/")
    m = _REPO_RE.search(repo)
    if not m:
        raise ValueError("Give the repo as owner/name or a github.com link.")
    return m.group(1), m.group(2)


def repo_info(owner, name, timeout=15):
    """GitHub API metadata: {"default_branch", "size_kb", "private", "description"}."""
    raw, _, _ = _get(f"https://api.github.com/repos/{owner}/{name}", timeout=timeout)
    d = json.loads(raw.decode("utf-8"))
    if "full_name" not in d:
        raise ValueError(d.get("message") or "Repo not found.")
    return {"default_branch": d.get("default_branch", "main"), "size_kb": d.get("size", 0),
            "private": bool(d.get("private")), "description": d.get("description") or ""}


def get_repo(owner, name, dest_dir, branch=None, max_bytes=80 * 1024 * 1024, timeout=120):
    """Download a public repo's zip and extract it into dest_dir/<name>. Returns
    {"path", "bytes", "files"} where files is a short sample of what landed."""
    import os as _os
    import tempfile
    import zipfile
    branch = branch or repo_info(owner, name)["default_branch"]
    url = f"https://codeload.github.com/{owner}/{name}/zip/refs/heads/{branch}"
    tmp = _os.path.join(tempfile.mkdtemp(), f"{name}.zip")
    got = download(url, tmp, max_bytes=max_bytes, timeout=timeout)
    # Never delete or overwrite an existing folder (it may hold Ahmed's edits): extract into a fresh
    # temp folder, then move it to <name>, or <name>-2, <name>-3... if that name is taken.
    target = _os.path.join(dest_dir, name)
    n = 2
    while _os.path.exists(target):
        target = _os.path.join(dest_dir, f"{name}-{n}")
        n += 1
    _os.makedirs(dest_dir, exist_ok=True)
    stage = tempfile.mkdtemp(dir=dest_dir)
    with zipfile.ZipFile(tmp) as z:
        names = z.namelist()
        top = names[0].split("/")[0] if names else ""
        z.extractall(stage)
    extracted = _os.path.join(stage, top) if top and _os.path.isdir(_os.path.join(stage, top)) else stage
    _os.replace(extracted, target)
    if extracted != stage:
        try:
            _os.rmdir(stage)
        except OSError:
            pass
    try:
        _os.remove(tmp)
    except OSError:
        pass
    files = []
    for root, _dirs, fs in _os.walk(target):
        for fn in fs:
            rel = _os.path.relpath(_os.path.join(root, fn), target)
            files.append(rel)
            if len(files) >= 40:
                break
        if len(files) >= 40:
            break
    return {"path": target, "bytes": got["bytes"], "files": files}
