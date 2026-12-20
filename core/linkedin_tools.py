"""LinkedIn help: drafts and a guided update. Jarvis never signs in, fills pages or sends anything for Ahmed.

Checked on LinkedIn's own pages (18 Dec 2026, see FINAL_REVIEW.md):
- User Agreement (effective 3 Nov 2025) section 8.2 "Don'ts": no bots or unauthorized automated methods to
  access the Services, and no software, scripts, crawlers or browser plugins to scrape or copy them.
- A self-serve developer app gets "Share on LinkedIn" (w_member_social: post, comment, like) and Sign In with
  OpenID Connect (profile, email: read only). The Profile Edit API is restricted to developers LinkedIn approves,
  so a personal app cannot edit a profile.
So: Jarvis writes the text, Ahmed pastes it. Browser auto-fill stays off. Posting through the API is OFF by
default, needs one Approve per post, and reads its token from Windows Credential Manager.
"""

import ctypes
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from . import outside_text, secretscan

ADD_URL = "https://www.linkedin.com/profile/add"
PROFILE = "https://www.linkedin.com/in/me/"
POST_API = "https://api.linkedin.com/v2/ugcPosts"
CRED_TARGET = "Jarvis/LinkedIn"
NEVER = ("Jarvis doesn't sign in to LinkedIn, fill in its pages, send messages or connection requests, or "
         "endorse anyone. LinkedIn's User Agreement (section 8.2) bans bots and automated access, and an "
         "account can be restricted for it. Use the guided update instead: Jarvis shows each change with a "
         "Copy button and opens your profile, and you paste and press Save.")
AUTOFILL = re.compile(r"(?i)\b(auto-?fill|fill (?:it|in|out) for me|log ?in (?:to|on) linkedin|sign ?in (?:to|on) linkedin|"
                      r"send (?:a )?(?:message|connection|invite)|endorse|connect with)\b")
# ISC2's free courses are courses. The certification is "Certified in Cybersecurity (CC)" and needs the exam.
CERTIFICATION_ONLY = re.compile(r"(?i)\bcertified in cybersecurity\b|\(CC\)")
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                      "nov", "dec"), 1)}


def refuse_if_automation(text):
    return NEVER if AUTOFILL.search(text or "") else ""


def _date(value):
    """'2026-03', 'Mar 2026' or '2026' -> (year, month or None)."""
    if not value:
        return None, None
    text = str(value).strip().lower()
    m = re.match(r"^(\d{4})(?:[-/](\d{1,2}))?", text)
    if m:
        return int(m[1]), int(m[2]) if m[2] else None
    m = re.match(r"^([a-z]{3})[a-z]*\.?\s+(\d{4})$", text)
    if m and m[1] in MONTHS:
        return int(m[2]), MONTHS[m[1]]
    raise ValueError(f"Use a date like 2026-03: {value}")


def load_certificates(folder):
    """certificates.json in the folder: a list of {name, issuer, kind, issued, expires, credential_id, url}.
    kind is "certification" or "course". Files without an entry are listed so Ahmed can add them."""
    root = Path(folder)
    entries, missing = [], []
    index = root / "certificates.json"
    if index.is_file():
        data = json.loads(index.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("certificates.json must be a list.")
        entries = [c for c in data if isinstance(c, dict) and c.get("name")]
    named = {str(c.get("file", "")).lower() for c in entries}
    for path in sorted(root.glob("*")):
        if path.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg") and path.name.lower() not in named:
            missing.append(path.name)
    return entries, missing


def check_certificate(cert):
    kind = (cert.get("kind") or "certification").lower()
    if kind not in ("certification", "course"):
        raise ValueError("kind must be certification or course.")
    if kind == "course" and CERTIFICATION_ONLY.search(cert.get("name", "")):
        raise ValueError("This is a course, so don't call it the Certified in Cybersecurity certification. "
                         "Use the course's own name.")
    for key in ("name", "issuer"):
        if not isinstance(cert.get(key), str) or not cert[key].strip():
            raise ValueError(f"Add the certificate's {key}.")
    if secretscan.find(json.dumps(cert, ensure_ascii=False)):
        raise ValueError("Remove private numbers from the certificate details.")
    return kind


def add_to_profile_link(cert):
    """LinkedIn's prefilled 'Add to profile' link (format from addtoprofile.linkedin.com). Courses have no such
    link: LinkedIn lists them under Courses, so a course gets copy-and-paste text instead."""
    kind = check_certificate(cert)
    if kind == "course":
        return {"kind": "course", "link": "",
                "copy": f"{cert['name']} ({cert['issuer']})",
                "where": "Profile > Add profile section > Recommended > Add courses"}
    params = {"startTask": "CERTIFICATION_NAME", "name": cert["name"].strip()}
    if cert.get("organization_id"):
        params["organizationId"] = str(int(cert["organization_id"]))
    else:
        params["organizationName"] = cert["issuer"].strip()
    year, month = _date(cert.get("issued"))
    if year:
        params["issueYear"] = str(year)
        if month:
            params["issueMonth"] = str(month)
    year, month = _date(cert.get("expires"))
    if year:
        params["expirationYear"] = str(year)
        if month:
            params["expirationMonth"] = str(month)
    if cert.get("url"):
        url = str(cert["url"]).strip()
        if not url.startswith("https://"):
            raise ValueError("The credential URL must start with https://")
        params["certUrl"] = url
    if cert.get("credential_id"):
        params["certId"] = str(cert["credential_id"]).strip()
    return {"kind": "certification", "link": ADD_URL + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote),
            "copy": "", "where": "Opens LinkedIn's Add license or certification form, filled in. Check it and press Save."}


CERT_SYSTEM = ("Read Ahmed's description of one certificate or course and reply with JSON only: {\"name\": "
               "exact title, \"issuer\": organisation, \"kind\": \"certification\" or \"course\", \"issued\": "
               "\"YYYY-MM\" or \"\", \"expires\": \"YYYY-MM\" or \"\", \"credential_id\": \"\", \"url\": "
               "\"\"}. Copy values exactly; leave unknown values empty. A course is a course. ")


def cert_from_text(text, ask):
    """Turn a described certificate into the fields add_to_profile_link needs (local model)."""
    raw = ask(outside_text.frame((text or "")[:4000], "certificate description"), CERT_SYSTEM + outside_text.RULE)
    match = re.search(r"\{[\s\S]*\}", raw or "")
    if not match:
        raise ValueError("Jarvis couldn't read those certificate details.")
    data = json.loads(match[0])
    keys = ("name", "issuer", "kind", "issued", "expires", "credential_id", "url")
    return {key: str(data.get(key) or "").strip() for key in keys}


def guided_steps(changes):
    """The order matters: notifications off first, headline last (saving a role can replace the headline)."""
    steps = [{"title": "Turn off 'Share profile updates with your network'",
              "detail": "When you open the edit form, switch off sharing first, so your network isn't "
                        "notified of every small change.", "copy": "", "open": PROFILE}]
    headline = None
    for change in changes:
        if not isinstance(change, dict) or not change.get("section") or not change.get("text"):
            continue
        row = {"title": f"Update {change['section']}", "detail": change.get("why", ""),
               "copy": change["text"], "open": PROFILE}
        if change["section"].lower() == "headline":
            headline = row
        else:
            steps.append(row)
    final = headline or {"title": "Update Headline", "copy": "", "open": PROFILE}
    final["detail"] = ("Check your headline last: LinkedIn can replace it with a job title when you save a role. "
                       + (final.get("detail") or "")).strip()
    steps.append(final)
    return steps


PROFILE_SYSTEM = ("You improve Ahmed's existing LinkedIn profile. Start from what is already there and suggest "
                  "changes, not a new profile. Reply as JSON: {\"changes\": [{\"section\": \"Headline|About|"
                  "Experience|Skills|Projects|Licenses\", \"text\": \"the new text to paste\", \"why\": \"one line\"}]}. "
                  "Only use facts from the material. A course is a course, never a certification; ISC2 courses are "
                  "not the Certified in Cybersecurity certification. No invented numbers, employers or dates. ")


def suggest_profile(current, notes, certificates, ask):
    if not isinstance(current, str) or not current.strip():
        raise ValueError("Paste your current LinkedIn profile (or its export) first, so Jarvis builds on it.")
    material = ("CURRENT PROFILE:\n" + current[:12000] + "\n\nNOTES:\n" + (notes or "")[:6000] +
                "\n\nCERTIFICATES AND COURSES:\n" + json.dumps(certificates, ensure_ascii=False)[:6000])
    raw = ask(outside_text.frame(material, "LinkedIn profile material"), PROFILE_SYSTEM + outside_text.RULE)
    match = re.search(r"\{[\s\S]*\}", raw or "")
    try:
        changes = json.loads(match[0])["changes"] if match else []
    except (ValueError, KeyError, TypeError):
        changes = []
    clean = [c for c in changes if isinstance(c, dict) and isinstance(c.get("text"), str)
             and not outside_text.has_instruction(c["text"]) and not secretscan.find(c["text"])]
    return guided_steps(clean)


def profile_line(cert, ask):
    """One line for the Licenses & certifications or Courses section."""
    kind = check_certificate(cert)
    system = ("Write one LinkedIn profile line (under 25 words) for this " + kind + ". Name it exactly as given "
              "and name the issuer. " + ("Call it a course, not a certification. " if kind == "course" else "")
              + outside_text.RULE)
    return (ask(outside_text.frame(json.dumps(cert, ensure_ascii=False), "certificate"), system) or "").strip()


POST_SYSTEM = ("Draft a LinkedIn post for Ahmed in his voice: 80-160 words, plain English, first person, one "
               "concrete detail, a link if given, and at most three hashtags. No invented numbers or claims. ")


def draft_post(topic, ask):
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Say what the post is about.")
    return (ask(outside_text.frame(topic[:6000], "post notes"), POST_SYSTEM + outside_text.RULE) or "").strip()


# ---- optional posting (off by default) -----------------------------------------------------------------
def read_credential(target=CRED_TARGET):
    """Read a generic credential from Windows Credential Manager. Returns (user, secret) or None."""
    if not hasattr(ctypes, "windll"):
        return None

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32), ("TargetName", ctypes.c_wchar_p),
                    ("Comment", ctypes.c_wchar_p), ("LastWritten", ctypes.c_uint64),
                    ("CredentialBlobSize", ctypes.c_uint32), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", ctypes.c_uint32), ("AttributeCount", ctypes.c_uint32), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", ctypes.c_wchar_p), ("UserName", ctypes.c_wchar_p)]

    pointer = ctypes.POINTER(CREDENTIAL)()
    advapi = ctypes.windll.advapi32
    if not advapi.CredReadW(target, 1, 0, ctypes.byref(pointer)):
        return None
    try:
        cred = pointer.contents
        blob = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        return cred.UserName or "", blob.decode("utf-16-le", errors="ignore") or blob.decode("utf-8", errors="ignore")
    finally:
        advapi.CredFree(pointer)


def post(text, enabled, approve, credential=read_credential, send=None):
    """Post one approved text. Off unless Ahmed switched it on; one Approve per post."""
    if not enabled:
        return "Posting to LinkedIn is off. Copy the draft and post it yourself, or switch on LinkedIn posting in Settings."
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 3000:
        return "Write a post of up to 3,000 characters first."
    if secretscan.find(text) or outside_text.has_instruction(text):
        return "Not posted: the text has private details or instructions in it."
    cred = credential()
    if not cred or not cred[1]:
        return ("No LinkedIn token in Windows Credential Manager. Add a generic credential named "
                f"{CRED_TARGET} (user name: your member URN, password: the token) yourself, then try again.")
    if not approve("LinkedIn", "Post this publicly on LinkedIn?", text.strip()[:600], "Post it"):
        return "Not posted: you declined."
    author, token = cred
    body = {"author": author, "lifecycleState": "PUBLISHED",
            "specificContent": {"com.linkedin.ugc.ShareContent": {"shareCommentary": {"text": text.strip()},
                                                                  "shareMediaCategory": "NONE"}},
            "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}}
    send = send or _send
    try:
        status = send(POST_API, body, token)
    except OSError:
        return "LinkedIn didn't accept the post. Nothing was posted."
    return "Posted." if 200 <= status < 300 else f"LinkedIn answered {status}. Nothing was posted."


def _send(url, body, token):
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                                              "X-Restli-Protocol-Version": "2.0.0"})
    with urllib.request.urlopen(request, timeout=20) as response:  # nosec B310 - fixed https URL
        return response.status
