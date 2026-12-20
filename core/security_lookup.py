"""Read-only reputation reports for one public indicator at a time."""

import base64
from collections import OrderedDict
from datetime import datetime, timezone
import ipaddress
import json
import os
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import secretscan


SOURCES = {
    "threatfox": ("ThreatFox", "ABUSECH_AUTH_KEY", "Auth-Key", {"ip", "domain", "url", "hash"}),
    "urlhaus": ("URLhaus", "ABUSECH_AUTH_KEY", "Auth-Key", {"ip", "domain", "url", "hash"}),
    "malwarebazaar": ("MalwareBazaar", "ABUSECH_AUTH_KEY", "Auth-Key", {"hash"}),
    "otx": ("AlienVault OTX", "OTX_API_KEY", "X-OTX-API-KEY", {"ip", "domain", "url", "hash"}),
    "virustotal": ("VirusTotal", "VT_API_KEY", "x-apikey", {"ip", "domain", "url", "hash"}),
    "internetdb": ("Shodan InternetDB", "", "", {"ip"}),
}
TTL = 24 * 60 * 60
UNKNOWN = "No matching report. That does not establish safety."
SPECIFIC = re.compile(
    r"\b(?:threatfox|urlhaus|malwarebazaar|virustotal|internetdb|alienvault|osquery|"
    r"rya check|mitre att&ck|attack technique|T\d{4}(?:\.\d{3})?)\b"
    r"|\b(?:check|lookup|look up|reputation|(?:is|known).{0,35}bad)\b.{0,45}"
    r"\b(?:ip(?: address)?|domain|hash)\b|(?:سمعة|افحص|مشبوه).{0,30}(?:هاش|الاي بي|عنوان IP|دومين)", re.I)


def requested(text):
    return bool(SPECIFIC.search(text or ""))


def typed_indicator(request, value):
    if not isinstance(value, str) or not value:
        return False
    return bool(re.search(r"(?<![A-Za-z0-9_./:\-])" + re.escape(value.strip())
                          + r"(?![A-Za-z0-9_/:\-]|\.[A-Za-z0-9])", request, re.I))



def indicator(kind, value):
    value = value.strip() if isinstance(value, str) else ""
    if not value or len(value) > 1500 or re.search(r"[\s\x00-\x1f<>\x7f]", value):
        raise ValueError("Give one public IP, domain, URL or file hash.")
    if kind == "hash":
        if len(value) in (32, 40, 64) and re.fullmatch(r"[a-f0-9]+", value, re.I):
            return value.lower()
        raise ValueError("Give an MD5, SHA-1 or SHA-256 hash.")
    if kind == "url":
        parts = urlsplit(value)
        if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None
                or "\\" in value or secretscan.find(value)
                or re.search(r"[?&](?:token|key|password|secret|auth|signature|sig)=", value, re.I)):
            raise ValueError("Give a public web URL without credentials or secret parameters.")
        try:
            indicator("ip", parts.hostname)
        except ValueError:
            indicator("domain", parts.hostname)
        return parts._replace(fragment="").geturl()
    if kind == "ip":
        ip = ipaddress.ip_address(value)
        if ip.is_global and not ip.is_multicast:
            return str(ip)
        raise ValueError("Give a public IP address.")
    if kind == "domain":
        name = value.rstrip(".").encode("idna").decode("ascii").lower()
        if (len(name) <= 253 and re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}", name)
                and not name.endswith((".local", ".localhost", ".internal", ".home"))):
            return name
    raise ValueError("Give one public IP, domain, URL or file hash.")


def pick_indicator(request):
    """Recognize a single literal indicator without guessing from the surrounding text."""
    found = {}
    for word in re.findall(r'https?://[^\s<>"“”]+|[A-Za-z0-9][A-Za-z0-9.:%_-]*', request):
        value = word.rstrip(".,!?،؟)]")
        if value.startswith(("http://", "https://")):
            kinds = ("url",)
        elif re.fullmatch(r"[a-fA-F0-9]{32,64}", value):
            kinds = ("hash",)
        elif ":" in value or re.fullmatch(r"\d+(?:\.\d+){3}", value):
            kinds = ("ip",)
        elif "." in value:
            kinds = ("domain",)
        else:
            continue
        try:
            kind = kinds[0]
            canonical = indicator(kind, value)
        except ValueError:
            continue
        if typed_indicator(request, value):
            found[(kind, canonical)] = {"kind": kind, "value": value}
    return next(iter(found.values())) if len(found) == 1 else None


def chosen_sources(request, options):
    named = {source for source, row in SOURCES.items()
             if re.search(r"\b" + re.escape(source) + r"\b", request, re.I)
             or re.search(r"\b" + re.escape(row[0]) + r"\b", request, re.I)}
    return {name: options.get(name, False) for name in (named or SOURCES)}


def _params(source, kind, value):
    encoded = quote(value, safe="")
    if source == "threatfox":
        query = ({"query": "search_hash", "hash": value} if kind == "hash" else
                 {"query": "search_ioc", "search_term": value, "exact_match": kind != "ip"})
        return "https://threatfox-api.abuse.ch/api/v1/", query, "json"
    if source == "urlhaus":
        route, query = {"ip": ("host", "host"), "domain": ("host", "host"), "url": ("url", "url"),
                        "hash": ("payload", "sha256_hash" if len(value) == 64 else "md5_hash")}[kind]
        return f"https://urlhaus-api.abuse.ch/v1/{route}/", {query: value}, "form"
    if source == "malwarebazaar":
        return "https://mb-api.abuse.ch/api/v1/", {"query": "get_info", "hash": value}, "form"
    if source == "otx":
        route = {"ip": "IPv6" if ":" in value else "IPv4", "hash": "file", "url": "url", "domain": "domain"}[kind]
        return f"https://otx.alienvault.com/api/v1/indicators/{route}/{encoded}/general", None, ""
    if source == "virustotal":
        route = {"ip": "ip_addresses", "domain": "domains", "url": "urls", "hash": "files"}[kind]
        if kind == "url":
            encoded = base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
        return f"https://www.virustotal.com/api/v3/{route}/{encoded}", None, ""
    return f"https://internetdb.shodan.io/{encoded}", None, ""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirects)


def request_json(url, payload, encoding, headers, timeout=7):
    body = None
    headers = {"Accept": "application/json", "User-Agent": "JarvisStudio/3", **headers}
    if encoding == "json":
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    elif encoding == "form":
        body = urlencode(payload).encode()
    try:
        with _OPENER.open(Request(url, data=body, headers=headers), timeout=timeout) as response:
            return json.loads(response.read(1024 * 1024))
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def _label(value):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())[:120]
    return "" if secretscan.find(value) else value


def _summarize(source, data, kind, value):
    if data is None:
        return UNKNOWN
    if not isinstance(data, dict):
        raise ValueError("unexpected format")
    if source == "virustotal":
        attrs = data["data"]["attributes"]
        stats = attrs["last_analysis_stats"]
        stamp = attrs.get("last_analysis_date")
        when = datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%d") if isinstance(stamp, int) else "unavailable"
        return (f"Engines reporting malicious {int(stats.get('malicious', 0))}, "
                f"suspicious {int(stats.get('suspicious', 0))}. Analysis date {when}.")
    if source == "otx":
        info = data["pulse_info"]
        count = int(info.get("count", 0))
        return f"Listed in {count} threat reports." if count else UNKNOWN
    if source == "internetdb":
        if not data.get("ip"):
            raise ValueError("missing IP marker")
        # This reputation check reports record presence instead of a target's service or vulnerability map.
        return "Public observation record exists. InternetDB does not provide a maliciousness verdict."
    status = data["query_status"]
    if status in {"no_result", "no_results", "no_results_found", "hash_not_found", "url_not_found", "host_not_found"}:
        return UNKNOWN
    if status != "ok":
        raise ValueError("lookup was not accepted")
    records = data.get("data") or data.get("urls") or [data]
    if not isinstance(records, list):
        raise ValueError("unexpected records")
    if source == "threatfox" and kind == "ip":
        exact = re.compile(rf"^(?:{re.escape(value)}(?::\d+)?|\[{re.escape(value)}\]:\d+)$")
        records = [row for row in records if isinstance(row, dict) and exact.fullmatch(str(row.get("ioc", "")))]
        if not records:
            return UNKNOWN
    labels = [label for row in records[:4] if isinstance(row, dict)
              if (label := _label(row.get("malware_printable") or row.get("signature") or row.get("threat")))]
    return f"{len(records)} matching record(s)." + (" Reported labels: " + ", ".join(labels) + "." if labels else "")


class Lookup:
    def __init__(self, requester=request_json):
        self.requester = requester
        self.cache = OrderedDict()
        self.lock = threading.Lock()
        self.shodan_lock = threading.Lock()
        self.shodan_last = -1.0

    def _request(self, source, kind, value, headers):
        args = _params(source, kind, value)
        if source != "internetdb":
            return self.requester(*args, headers, timeout=7)
        with self.shodan_lock:
            time.sleep(max(0, 1 - (time.monotonic() - self.shodan_last)))
            self.shodan_last = time.monotonic()
            return self.requester(*args, headers, timeout=7)

    def lookup(self, kind, value, enabled):
        lines = []
        for source, (label, env, header, kinds) in SOURCES.items():
            if not enabled.get(source) or kind not in kinds:
                continue
            if kind == "hash" and ((source == "urlhaus" and len(value) not in (32, 64))
                                   or (source == "threatfox" and len(value) not in (32, 64))):
                continue
            token = os.environ.get(env, "").strip() if env else ""
            if env and not token:
                lines.append(f"{label} needs the {env} environment variable.")
                continue
            identity = source, kind, value
            with self.lock:
                cached = self.cache.get(identity)
            if cached and time.monotonic() - cached[0] < TTL:
                lines.append(cached[1])
                continue
            try:
                data = self._request(source, kind, value, {header: token} if token else {})
                content = _summarize(source, data, kind, value)
            except TimeoutError:
                lines.append(f"{label} timed out.")
                continue
            except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError):
                lines.append(f"{label} lookup could not be completed.")
                continue
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            line = f"{label} ({stamp}) — {content}"
            with self.lock:
                self.cache[identity] = (time.monotonic(), line)
                self.cache.move_to_end(identity)
                if len(self.cache) > 256:
                    self.cache.popitem(last=False)
            lines.append(line)
        return "\n".join(lines) or "Enable a reputation source that checks this kind of indicator."
