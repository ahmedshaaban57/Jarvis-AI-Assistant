"""Opt-in public paper metadata and read-only local Zotero search."""

from collections import Counter, OrderedDict
from importlib import import_module
import json
import os
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree

from . import secretscan, web
from .security_lookup import request_json


OPENALEX = "https://api.openalex.org/works"
MCP_TOOL = "mcp__openalex__search"
SEMANTIC = "https://api.semanticscholar.org/graph/v1/paper/search"
CACHE_SECONDS = 7 * 24 * 60 * 60
ZOTERO = re.compile(r"\bzotero\b|زوتيرو|\b(?:find|search|show|look up)\b.{0,24}\bmy (?:papers|library)\b", re.I)
SEMANTIC_INTENT = re.compile(r"\bsemantic scholar\b|سيمانتيك سكولار", re.I)
ZOTERO_OFF = "Local Zotero search is off. Turn on Search my Zotero library in Settings."
ZOTERO_UNAVAILABLE = ("Open Zotero 7+ and turn on Settings > Advanced > "
                      "Allow other applications on this computer to communicate with Zotero.")
CATALOG_OFF = "Public catalog search is off. Turn on Search OpenAlex and Semantic Scholar in Settings."
ARXIV = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
WORDS = re.compile(r"[^\W_]+(?:[-'][^\W_]+)*")
INTENT = re.compile(
    r"\b(?:openalex|arxiv)\b|\bresearch papers (?:about|on)\b"
    r"|\b(?:find|list|search(?: for)?|look up|show me)\b.{0,50}"
    r"\b(?:papers?|academic studies|scientific studies|peer-reviewed articles)\b"
    r"|(?:ابحث|دور|هات|اعرض).{0,40}(?:أوراق علمية|أبحاث|ابحاث|دراسات علمية)", re.I)
OFF = "Paper search is off. Turn on Search for research papers in Settings."


def requested(text):
    return bool(INTENT.search(text or "") or ZOTERO.search(text or "") or SEMANTIC_INTENT.search(text or ""))


def route(text, catalog_enabled=False):
    """Keep a personal-library request off the public paper route."""
    text = text or ""
    if ZOTERO.search(text):
        return "my_papers"
    if SEMANTIC_INTENT.search(text):
        return "find_papers"
    if catalog_enabled and not re.search(r"\barxiv\b", text, re.I):
        return "find_papers"
    return "research_papers"


def named_query(text):
    """When the user enters a source and a colon, use the topic they typed verbatim."""
    label, sep, subject = text.partition(":")
    if sep and requested(label):
        try:
            return search_words(subject.strip(), text)
        except ValueError:
            pass
    return None


def search_words(query, request=None):
    if not isinstance(query, str) or len(query) > 180:
        raise ValueError("Give a short paper search query.")
    if re.search(r"https?://|[\\/@=]|[\r\n]", query, re.I):
        raise ValueError("Use search words without links, file paths or account details.")
    if secretscan.find(query):
        raise ValueError("Give paper search words without passwords or keys.")
    words = WORDS.findall(query)
    if not 1 <= len(words) <= 16:
        raise ValueError("Give one to sixteen paper search words.")
    if request is not None:
        allowed = Counter(word.casefold() for word in WORDS.findall(request))
        selected = Counter(word.casefold() for word in words)
        if selected - allowed:
            raise ValueError("Use only search words from the current request.")
    return " ".join(words)


def _one_line(value, limit=300):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _link(value):
    url = _one_line(value, 600)
    if not url or re.search(r'[\s<>()"\\]', url):
        return ""
    try:
        parts = urlsplit(url)
        if parts.scheme in ("http", "https") and parts.hostname and not parts.username:
            return url
    except ValueError:
        pass
    return ""


def _openalex(raw):
    return _openalex_rows(json.loads(raw)["results"])


def _openalex_rows(rows):
    for row in rows[:5]:
        if not isinstance(row, dict):
            continue
        primary = row.get("primary_location") or {}
        access = row.get("best_oa_location") or {}
        yield {
            "title": row.get("display_name") or row.get("title"),
            "year": row.get("publication_year"),
            "authors": [(a.get("author") or {}).get("display_name") for a in row.get("authorships", [])[:12]
                        if isinstance(a, dict)],
            "citations": row.get("cited_by_count"),
            "url": _link(row.get("doi")) or _link(primary.get("landing_page_url")) or _link(row.get("id")),
            "venue": (primary.get("source") or {}).get("display_name"),
            "pdf": _link(access.get("pdf_url")),
        }


def _arxiv(raw):
    # Atom needs neither a DTD nor entities. The common web reader already bounds the response.
    xml = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.I):
        raise ValueError("unexpected XML declaration")
    for entry in ElementTree.fromstring(xml).findall(ATOM + "entry")[:5]:
        yield {
            "title": entry.findtext(ATOM + "title"),
            "year": (entry.findtext(ATOM + "published") or "")[:4],
            "authors": [a.findtext(ATOM + "name") for a in entry.findall(ATOM + "author")[:12]],
            "citations": None,
            "url": _link(entry.findtext(ATOM + "id")),
        }


def fetch(query, sources=("OpenAlex", "arXiv")):
    if not web.online_cached():
        return {"text": "Offline. Paper search needs an internet connection.", "preview": "offline"}
    endpoints = {
        "OpenAlex": (OPENALEX, {"search": query, "per-page": 5,
                              "select": "id,doi,display_name,publication_year,authorships,cited_by_count"}, _openalex),
        "arXiv": (ARXIV, {"search_query": "all:" + '"' + query + '"', "max_results": 5}, _arxiv),
    }
    rows, links, unavailable = [], [], []
    for source in sources:
        endpoint, params, parse = endpoints[source]
        try:
            raw, _, _ = web._get(endpoint + "?" + urlencode(params))
            papers = list(parse(raw))
        except (OSError, ValueError, TypeError, AttributeError, ElementTree.ParseError):
            unavailable.append(source)
            continue
        for paper in papers:
            title, url = _one_line(paper["title"]), paper["url"]
            if not title or not url:
                continue
            authors = ", ".join(filter(None, (_one_line(a, 100) for a in paper["authors"])))
            year = str(paper["year"] or "")
            citations = paper["citations"]
            rows.append(f"{source} | {title}\n"
                        f"Year {year if re.fullmatch('[0-9]{4}', year) else 'unavailable'} | "
                        f"Authors {authors or 'unavailable'} | "
                        f"Citations {citations if type(citations) is int and citations >= 0 else 'unavailable'}\n{url}")
            links.append({"title": title, "url": url})
    note = f"\n\nUnavailable sources: {', '.join(unavailable)}." if unavailable else ""
    return {"text": ("\n\n".join(rows) or "No papers were returned.") + note,
            "preview": f"{len(rows)} paper results", "links": links}


def _semantic_rows(data):
    for row in data[:5]:
        if isinstance(row, dict):
            authors = [a.get("name") for a in (row.get("authors") or [])[:12] if isinstance(a, dict)]
            yield {"title": row.get("title"), "year": row.get("year"), "authors": authors,
                   "venue": row.get("venue"), "url": _link(row.get("url")),
                   "pdf": _link((row.get("openAccessPdf") or {}).get("url"))}


class Catalog:
    """Bounded seven-day metadata cache. Provider errors remain retryable."""

    def __init__(self, request=None, clock=monotonic):
        self.request = request or request_json
        self.clock = clock
        self.cache = OrderedDict()
        self.lock = Lock()

    def _provider(self, source, query, url, params, headers, rows_key, parse):
        key = (source, query)
        with self.lock:
            if key in self.cache and self.cache[key][0] > self.clock():
                self.cache.move_to_end(key)
                return self.cache[key][1]
        raw = self.request(url + "?" + urlencode(params), None, None, headers, timeout=7)
        if not isinstance(raw, dict) or not isinstance(raw.get(rows_key), list):
            raise ValueError("Unexpected paper metadata")
        rows = tuple(parse(raw[rows_key]))
        with self.lock:
            self.cache[key] = (self.clock() + CACHE_SECONDS, rows)
            self.cache.move_to_end(key)
            if len(self.cache) > 128:
                self.cache.popitem(last=False)
        return rows

    def fetch(self, query):
        params = {"search": query, "per-page": 5,
                  "select": "id,doi,display_name,publication_year,authorships,primary_location,best_oa_location"}
        mail = os.environ.get("OPENALEX_MAILTO", "").strip()
        if mail:
            params["mailto"] = mail
        key = os.environ.get("S2_API_KEY", "").strip()
        s2params = {"query": query, "limit": 5, "fields": "title,year,authors,venue,url,openAccessPdf"}
        providers = [
            ("OpenAlex", OPENALEX, params, {}, "results", _openalex_rows),
            ("Semantic Scholar", SEMANTIC, s2params, {"x-api-key": key} if key else {}, "data", _semantic_rows),
        ]
        rows, links, unavailable = [], [], []
        for source, *request in providers:
            try:
                papers = self._provider(source, query, *request)
            except (OSError, ValueError, TypeError, AttributeError):
                unavailable.append(source)
                continue
            for paper in papers:
                title, url = _one_line(paper["title"]), paper["url"]
                if not title or not url:
                    continue
                authors = ", ".join(filter(None, (_one_line(a, 100) for a in paper["authors"])))
                year = str(paper["year"] or "")
                entry = (f"{source} | {title}\n"
                         f"Year {year if re.fullmatch('[0-9]{4}', year) else 'unavailable'} | "
                         f"Authors {authors or 'unavailable'} | Venue {_one_line(paper['venue']) or 'unavailable'}\n{url}")
                links.append({"title": title, "url": url})
                if paper["pdf"]:
                    entry += f"\nOpen-access PDF: {paper['pdf']}"
                    links.append({"title": f"PDF: {title}", "url": paper["pdf"]})
                rows.append(entry)
        note = f"\n\nUnavailable sources: {', '.join(unavailable)}." if unavailable else ""
        return {"text": ("\n\n".join(rows) or "No papers were returned.") + note,
                "preview": f"{len(rows)} catalog results", "links": links}


def _check_local_request(request):
    if (request.method != "GET" or request.url.scheme != "http" or request.url.host != "127.0.0.1"
            or request.url.port != 23119 or request.url.path != "/api/users/0/items"):
        raise ValueError("Zotero requests must be local item reads")


def zotero_items(query):
    from pyzotero import zotero

    implementation = import_module(zotero.Zotero.__module__)
    transport = getattr(implementation, "httpx2", None) or getattr(implementation, "httpx", None)
    if transport is None:
        raise ImportError("Pyzotero needs an HTTP client with local-only request controls")
    with transport.Client(timeout=4, trust_env=False, follow_redirects=False,
                          event_hooks={"request": [_check_local_request]}) as client:
        try:
            library = zotero.Zotero("0", "user", local=True, client=client)
            return library.items(q=query, qmode="everything", limit=8)
        except (transport.HTTPError, implementation.ze.PyZoteroError, TypeError, ValueError) as exc:
            raise OSError("Local Zotero is unavailable") from exc


def my_papers(query):
    try:
        data = zotero_items(query)
    except ImportError:
        return {"text": "Pyzotero isn't installed in this Jarvis Python environment.",
                "preview": "Pyzotero unavailable"}
    except OSError:
        return {"text": ZOTERO_UNAVAILABLE, "preview": "Zotero unavailable"}
    if not isinstance(data, list):
        return {"text": ZOTERO_UNAVAILABLE, "preview": "Zotero unavailable"}
    rows = []
    for row in data[:8]:
        info = row.get("data") if isinstance(row, dict) else None
        if not isinstance(info, dict):
            continue
        kind = info.get("itemType")
        if kind in ("attachment", "annotation", "deleted"):
            continue
        title = _one_line(info.get("title")) or ("Zotero note" if kind == "note" else "")
        if not title:
            continue
        creators = [_one_line(c.get("name") or " ".join(str(c.get(n) or "") for n in ("firstName", "lastName")), 100)
                    for c in (info.get("creators") or [])[:12] if isinstance(c, dict)]
        tags = [_one_line(t.get("tag"), 80) for t in (info.get("tags") or [])[:12] if isinstance(t, dict)]
        date = _one_line(info.get("date"), 40)
        note = web.html_to_text(str(info["note"])[:12000])[1] if info.get("note") else ""
        row_text = f"Local Zotero | {title}\nDate {date or 'unavailable'} | Authors {', '.join(filter(None, creators)) or 'unavailable'}"
        if tags:
            row_text += "\nTags: " + ", ".join(filter(None, tags))
        if note:
            row_text += "\nNote: " + _one_line(note, 850)
        rows.append(secretscan.redact(row_text)[0])
    return {"text": "\n\n".join(rows) or "No matching Zotero items were returned.",
            "preview": f"{len(rows)} local library results"}
