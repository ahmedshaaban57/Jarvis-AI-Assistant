"""
Security lab helper.

1. Scope guard: before a scanning or attack tool runs, Jarvis checks every target in the command.
   Your own lab (192.168.x.x, 10.x.x.x, 172.16-31.x.x, this laptop) is always fine. Anything on
   the public internet must be in the engagement's scope list, otherwise you get a warning and
   must type "authorized". Scanning systems you don't have permission to test is illegal in
   Egypt (Law 175 of 2018) and almost everywhere else.
2. Nmap XML parser: turns `nmap -oX scan.xml` output into a clean table of hosts and services.
3. Engagement notebook: scope, hosts and findings for one lab or CTF box, saved as JSON, and a
   Markdown report draft.

The engagement-tracking idea comes from PentestGPT (GreyDGL, MIT; USENIX Security 2024); this
code is new.
"""

import ipaddress
import json
import os
import re
import time
import xml.etree.ElementTree as ET

SCAN_TOOLS = re.compile(
    r"(?:^|[;|&({`])\s*(?:sudo\s+|wsl\s+(?:--\s+)?)?(nmap|masscan|rustscan|naabu|nikto|gobuster|ffuf|feroxbuster|dirb|"
    r"dirsearch|wfuzz|sqlmap|hydra|medusa|ncrack|nuclei|wpscan|enum4linux(?:-ng)?|crackmapexec|netexec|nxc|"
    r"smbmap|msfconsole|responder|whatweb|sslscan|testssl(?:\.sh)?|zap-cli|amass|subfinder|dnsenum|fierce|"
    r"hping3|arp-scan|netdiscover|Test-NetConnection|tnc)(?:\.exe)?\b", re.I | re.M)

IP_TOKEN = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3})(?:/(\d{1,2})|-(\d{1,3}))?(?![\w.])")
URL_TOKEN = re.compile(r"https?://([^/\s:'\"]+)", re.I)
HOST_TOKEN = re.compile(r"(?<![\w@./-])((?:[a-z0-9-]+\.)+[a-z]{2,24})(?![\w.-])", re.I)
FILE_EXT = re.compile(r"\.(txt|xml|json|csv|lst|list|nse|py|sh|ps1|html|gnmap|nmap|log|conf|yaml|yml|pcap)$", re.I)


def _private(ip):
    try:
        net = ipaddress.ip_network(ip, strict=False)
    except ValueError:
        return False
    return net.is_private or net.is_loopback or net.is_link_local


def targets(command):
    found = []
    for m in IP_TOKEN.finditer(command):
        base, cidr = m.group(1), m.group(2)
        try:
            ipaddress.ip_address(base)
        except ValueError:
            continue
        found.append(f"{base}/{cidr}" if cidr else base)
    for m in URL_TOKEN.finditer(command):
        found.append(m.group(1).lower())
    for m in HOST_TOKEN.finditer(command):
        h = m.group(1).lower()
        if not FILE_EXT.search(h) and not re.fullmatch(r"[\d.]+", h):
            found.append(h)
    seen, out = set(), []
    for t in found:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def in_scope(target, scope):
    for s in scope:
        s = s.strip().lower()
        if not s:
            continue
        try:
            if ipaddress.ip_network(target, strict=False).subnet_of(ipaddress.ip_network(s, strict=False)):
                return True
        except (ValueError, TypeError):
            pass
        if target == s or target.endswith("." + s.lstrip("*.")):
            return True
    return False


NET_CLIENTS = re.compile(
    r"(?:^|[;|&({`]|\s)\s*(?:sudo\s+)?(curl|wget|Invoke-WebRequest|iwr|Invoke-RestMethod|irm|Start-BitsTransfer|ssh|scp|"
    r"sftp|ftp|tftp|telnet|nc|ncat|netcat|socat|ping|tracert|traceroute|Test-Connection|nslookup|dig|host|smbclient|"
    r"rpcclient|xfreerdp|rdesktop|mstsc|msfvenom|evil-winrm|impacket-\w+|psexec(?:\.py)?|ldapsearch|snmpwalk|"
    r"showmount|mount\.cifs|Enter-PSSession|New-PSSession)(?:\.exe)?\b", re.I | re.M)


def clean_targets(raw):
    """(valid targets, first error) for the Safety list: IPs, CIDRs no wider than /16, host names, *.domain.
    One validator for the window list AND the engagement scope merged into it (#265)."""
    if isinstance(raw, str):
        raw = re.split(r"[\s,]+", raw)
    out, err = [], None
    for t in raw if isinstance(raw, (list, tuple)) else []:
        t = str(t).strip().lower()
        if not t:
            continue
        if re.fullmatch(r"[\d.]+(?:/\d{1,2})?", t):
            try:
                net = ipaddress.ip_network(t, strict=False)
            except ValueError:
                err = err or f"Not a valid address: {t[:60]}"
                continue
            if net.prefixlen < 16:
                err = err or f"{t} is too wide for a lab list (use /16 or smaller)."
                continue
            out.append(str(net) if "/" in t else t)
        elif re.fullmatch(r"(?:\*\.)?[a-z0-9](?:[a-z0-9-]{0,62}\.)*[a-z0-9-]{1,63}", t):
            out.append(t)
        else:
            err = err or f"Not an IP, range or host name: {t[:60]}"
    return list(dict.fromkeys(out))[:64], err


def _listed(target, allowed):
    """Exact host names are exact; only "*.lab" covers sub-names; IPs must sit inside a listed range."""
    for a in allowed:
        if re.fullmatch(r"[\d.]+(?:/\d+)?", a):
            try:
                if ipaddress.ip_network(target, strict=False).subnet_of(ipaddress.ip_network(a, strict=False)):
                    return True
            except (ValueError, TypeError):
                pass
        elif a.startswith("*."):
            if target.endswith(a[1:]):
                return True
        elif target == a:
            return True
    return False


def safety_refusal(command, on, allowed=()):
    """The optional "Lab safety block" (Safety section, off unless Ahmed turns it on). While on (#265):
    - scanning/attack tools run only when every target they name is on his list (none named = refused);
    - network clients (curl, ssh, nc, ping...) may only reach listed targets;
    - any command naming a private address that isn't listed is refused, whatever the program.
    Package managers and ordinary local work are untouched. None = allowed."""
    if not on:
        return None
    cmd = command or ""
    allowed, _ = clean_targets(allowed)
    found = targets(cmd)
    scan, net = SCAN_TOOLS.search(cmd), NET_CLIENTS.search(cmd)
    tool = (scan or net).group(1) if (scan or net) else ""
    if (scan or net) and not allowed:
        return (f"Blocked by the Lab safety block: {tool} only runs against your lab targets, and the list "
                "is empty. Add them in Safety (bottom left), or turn the block off there.")
    if scan and not found:
        return f"Blocked by the Lab safety block: name the target of {tool} so it can be checked."
    if net and not found and not re.search(r"(?:^|\s)(?:-h|--help|-\?|/\?)(?:\s|$)", cmd):
        return f"Blocked by the Lab safety block: {tool} needs a target from your lab list."
    check = found if (scan or net) else [t for t in found if re.fullmatch(r"[\d.]+(?:/\d+)?", t) and _private(t)]
    outside = [t for t in check if not _listed(t, allowed)]
    if outside:
        return (f"Blocked by the Lab safety block: {', '.join(outside)} isn't on your lab target list. "
                "Add it in Safety (bottom left) if it's your lab machine.")
    return None


def check(command, scope=()):
    """{"scan": tool or None, "outside": [targets that are public and not in scope]}"""
    m = SCAN_TOOLS.search(command or "")
    if not m:
        return {"scan": None, "outside": []}
    outside = []
    for t in targets(command):
        if re.fullmatch(r"[\d.]+(/\d+)?", t):
            if _private(t) or in_scope(t, scope):
                continue
        elif t in ("localhost",) or t.endswith((".local", ".lan", ".htb", ".thm", ".lab", ".test", ".internal")) \
                or in_scope(t, scope):
            continue
        outside.append(t)
    return {"scan": m.group(1).lower(), "outside": outside}


# ---- nmap -------------------------------------------------------------------------
def parse_nmap_xml(text):
    if re.search(r"<!DOCTYPE\b(?!\s+nmaprun\s*>)|<!ENTITY\b", text, re.I):
        raise ValueError("Nmap reports can only contain a plain nmaprun document type.")
    root = ET.fromstring(text)
    hosts = []
    for h in root.findall("host"):
        status = h.find("status")
        if status is not None and status.get("state") != "up":
            continue
        addr = next((a.get("addr") for a in h.findall("address") if a.get("addrtype") in ("ipv4", "ipv6")), "?")
        mac = next((f"{a.get('addr')} {a.get('vendor', '')}".strip() for a in h.findall("address")
                    if a.get("addrtype") == "mac"), "")
        names = [n.get("name") for n in h.findall("hostnames/hostname") if n.get("name")]
        osm = h.find("os/osmatch")
        ports = []
        for p in h.findall("ports/port"):
            st = p.find("state")
            if st is None or st.get("state") not in ("open", "open|filtered"):
                continue
            svc = p.find("service")
            ver = " ".join(x for x in [svc.get("product", ""), svc.get("version", ""),
                                       svc.get("extrainfo", "")] if x) if svc is not None else ""
            scripts = [f"{s.get('id')}: {' '.join((s.get('output') or '').split())[:160]}"
                       for s in p.findall("script")]
            ports.append({"port": int(p.get("portid")), "proto": p.get("protocol"),
                          "state": st.get("state"), "service": svc.get("name", "") if svc is not None else "",
                          "version": ver, "scripts": scripts})
        hosts.append({"addr": addr, "names": names, "mac": mac,
                      "os": f"{osm.get('name')} ({osm.get('accuracy')}%)" if osm is not None else "",
                      "ports": ports})
    run = root.find("runstats/finished")
    return {"hosts": hosts, "args": root.get("args", ""),
            "summary": run.get("summary", "") if run is not None else ""}


def nmap_markdown(scan):
    if not scan["hosts"]:
        return "No hosts were up in that scan."
    out = []
    for h in scan["hosts"]:
        title = h["addr"] + (f" ({', '.join(h['names'])})" if h["names"] else "")
        extra = " · ".join(x for x in [h["os"], h["mac"]] if x)
        out.append(f"**{title}**" + (f"  \n{extra}" if extra else ""))
        if h["ports"]:
            out.append("| Port | Service | Version |\n|---|---|---|")
            for p in h["ports"]:
                out.append(f"| {p['port']}/{p['proto']} | {p['service']} | {p['version'] or '-'} |")
        else:
            out.append("No open ports found.")
        out.append("")
    if scan["summary"]:
        out.append(f"_{scan['summary']}_")
    return "\n".join(out)


# ---- engagements --------------------------------------------------------------------
class Lab:
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)

    def _path(self, name):
        return os.path.join(self.folder, re.sub(r"[^\w.-]+", "_", name) + ".json")

    def active_name(self):
        try:
            with open(os.path.join(self.folder, "active.txt"), encoding="utf-8") as f:
                return f.read().strip() or None
        except OSError:
            return None

    def load(self, name=None):
        name = name or self.active_name()
        if not name:
            return None
        try:
            with open(self._path(name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return None

    def save(self, eng):
        with open(self._path(eng["name"]), "w", encoding="utf-8") as f:
            json.dump(eng, f, indent=2)

    def start(self, name, scope):
        eng = self.load(name) or {"name": name, "created": time.strftime("%Y-%m-%d %H:%M"),
                                  "scope": [], "hosts": {}, "findings": []}
        for s in scope:
            if s and s not in eng["scope"]:
                eng["scope"].append(s)
        self.save(eng)
        with open(os.path.join(self.folder, "active.txt"), "w", encoding="utf-8") as f:
            f.write(name)
        return eng

    def stop(self):
        try:
            os.remove(os.path.join(self.folder, "active.txt"))
        except OSError:
            pass

    def scope(self):
        eng = self.load()
        return eng["scope"] if eng else []

    def add_finding(self, text, severity="info"):
        eng = self.load()
        if not eng:
            return "No engagement is active. Start one with /lab start NAME TARGETS."
        eng["findings"].append({"time": time.strftime("%Y-%m-%d %H:%M"), "severity": severity,
                                "text": " ".join(text.split())[:1000]})
        self.save(eng)
        return f"Finding saved to {eng['name']} ({len(eng['findings'])} so far)."

    def add_scan(self, scan):
        eng = self.load()
        if not eng:
            return None
        for h in scan["hosts"]:
            known = eng["hosts"].setdefault(h["addr"], {"names": [], "os": "", "ports": {}})
            known["names"] = sorted(set(known["names"]) | set(h["names"]))
            known["os"] = h["os"] or known["os"]
            for p in h["ports"]:
                known["ports"][f"{p['port']}/{p['proto']}"] = f"{p['service']} {p['version']}".strip()
        self.save(eng)
        return eng

    def prompt_block(self):
        eng = self.load()
        if not eng:
            return ""
        hosts = "; ".join(f"{a}: " + ", ".join(f"{k} {v}" for k, v in list(h["ports"].items())[:12])
                          for a, h in list(eng["hosts"].items())[:8])
        finds = "; ".join(f["text"][:120] for f in eng["findings"][-6:])
        return (f"Active lab engagement '{eng['name']}'. Authorized scope: {', '.join(eng['scope']) or 'private lab ranges only'}."
                + (f"\nKnown hosts: {hosts}" if hosts else "")
                + (f"\nRecent findings: {finds}" if finds else "")
                + "\nOnly suggest scans against the scope. Save confirmed findings with lab_add_finding.")

    def report(self):
        eng = self.load()
        if not eng:
            return None
        lines = [f"# Assessment notes: {eng['name']}", "",
                 f"Started {eng['created']}. Authorized scope: {', '.join(eng['scope']) or 'private lab'}.", "",
                 "## Hosts and services", ""]
        for addr, h in eng["hosts"].items():
            lines.append(f"### {addr}" + (f" ({', '.join(h['names'])})" if h["names"] else ""))
            if h["os"]:
                lines.append(f"OS guess: {h['os']}")
            lines += [f"- {k}: {v or 'unknown'}" for k, v in h["ports"].items()] or ["- no open ports"]
            lines.append("")
        lines += ["## Findings", ""]
        lines += [f"- [{f['severity']}] {f['time']}: {f['text']}" for f in eng["findings"]] or ["- none yet"]
        return "\n".join(lines) + "\n"
