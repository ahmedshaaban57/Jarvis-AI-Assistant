"""Offline check of CWE numbers in an answer (22 Dec).

The local model knows the common weaknesses but often gets the number wrong ("SQL injection is CWE-486").
This list holds well-known weaknesses by their usual short names, from MITRE's CWE list. When an answer
puts one of these names next to a different CWE number, a one-line correction is added under it.
"""
import re

# (pattern for the usual short name, CWE number, MITRE's name)
KNOWN = [
    (r"sql[- ]?injection|\bsqli\b", 89, "Improper Neutralization of Special Elements used in an SQL Command"),
    (r"cross[- ]site scripting|\bxss\b", 79, "Improper Neutralization of Input During Web Page Generation"),
    (r"os command injection|shell command injection", 78,
     "Improper Neutralization of Special Elements used in an OS Command"),
    (r"path traversal|directory traversal", 22, "Improper Limitation of a Pathname to a Restricted Directory"),
    (r"cross[- ]site request forgery|\bcsrf\b|\bxsrf\b", 352, "Cross-Site Request Forgery"),
    (r"server[- ]side request forgery|\bssrf\b", 918, "Server-Side Request Forgery"),
    (r"deseriali[sz]ation of untrusted data|insecure deseriali[sz]ation", 502, "Deserialization of Untrusted Data"),
    (r"xml external entit(?:y|ies)|\bxxe\b", 611, "Improper Restriction of XML External Entity Reference"),
    (r"unrestricted (?:file )?upload", 434, "Unrestricted Upload of File with Dangerous Type"),
    (r"hard[- ]?coded (?:credentials?|passwords?)", 798, "Use of Hard-coded Credentials"),
    (r"use[- ]after[- ]free", 416, "Use After Free"),
    (r"out[- ]of[- ]bounds write", 787, "Out-of-bounds Write"),
    (r"out[- ]of[- ]bounds read", 125, "Out-of-bounds Read"),
    (r"null pointer dereference", 476, "NULL Pointer Dereference"),
    (r"integer overflow", 190, "Integer Overflow or Wraparound"),
    (r"open redirect", 601, "URL Redirection to Untrusted Site ('Open Redirect')"),
    (r"missing authentication for critical function", 306, "Missing Authentication for Critical Function"),
]
_CWE = re.compile(r"\bCWE[- ]?(\d{1,4})\b", re.I)
_NAMES = [(re.compile(p, re.I), n, name) for p, n, name in KNOWN]


def note(answer):
    """'' or a short correction when the answer pairs a well-known weakness with the wrong CWE number."""
    text = answer or ""
    cited = {int(m.group(1)) for m in _CWE.finditer(text)}
    fixes = []
    for m in _CWE.finditer(text):
        number = int(m.group(1))
        window = text[max(0, m.start() - 100): m.end() + 100]
        near = []
        for pat, right, name in _NAMES:
            hit = pat.search(window)
            if hit:
                near.append((abs(hit.start() - (m.start() - max(0, m.start() - 100))), right, name, hit.group(0)))
        if not near:
            continue
        _, right, name, said = min(near)
        if right != number and right not in cited:
            fixes.append(f"{said.strip()} is CWE-{right} ({name}), not CWE-{number}")
    fixes = list(dict.fromkeys(fixes))
    return ("Check: " + "; ".join(fixes) + ".") if fixes else ""
