"""Finds secrets in text: passwords, PINs, API keys, private keys, card numbers, national ID numbers.

Used in two places:
  - memory.py refuses to store a fact that holds one (memory goes into every prompt, online ones too);
  - online.py removes them before anything is sent to a free online AI.

The old patterns had real holes (found in the Dec 13 2026 review): "my password is Hunter2024!" was sent
online as "my password [removed] Hunter2024!" (the word "is" was removed, the password stayed), Arabic
"كلمة السر بتاعتي 556677" kept the number, and Groq keys, card numbers with spaces, Wi-Fi keys and PINs
weren't recognised at all. One shared list now covers both places.
"""

import re

# Keys whose shape gives them away, whatever words are around them.
KEY_SHAPES = re.compile(
    r"(?<![\w-])("
    r"sk-or-v1-[0-9a-f]{20,}|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{30,}|"
    r"xox[abprs]-[A-Za-z0-9-]{10,}|nvapi-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{20,}|"
    r"glpat-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|ntn_[A-Za-z0-9]{20,}|secret_[A-Za-z0-9]{30,}|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|"
    r"[a-f0-9]{32,}"
    r")(?![\w-])")

PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)")

# "<label> [is|=|:] <value>": the label stays, the value goes.
LABEL = (r"(?:password|passwd|pwd|pass ?code|passphrase|pin(?: ?code)?|wi-?fi (?:key|password|pass)|"
         r"api[ _-]?key|secret(?: key)?|access token|auth token|token|otp|cvv|cvc|"
         r"كلمة (?:ال)?سر|كلمة المرور|الباسورد|باسورد|الرقم السري|رقم سري|الرمز السري|الكود السري)")
FILLER = (r"(?:\s+(?:of|for|to)\s+[\w.@-]+)?(?:\s+(?:is|was|=|:|->|هو|هي|بتاعتي|بتاعي|بتاع\S*|"
          r"الخاص(?:ة)? بي|عندي))*\s*[:=]?\s*")
LABELLED = re.compile(r"(?i)(?<![\w])(" + LABEL + r")(" + FILLER + r")([^\s,;]+)")

# 13-19 digits, maybe split by spaces or dashes; checked with the Luhn sum so phone numbers pass.
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
# Egyptian national ID: 14 digits, century 2 or 3, then a valid-looking birth date.
NATIONAL_ID = re.compile(r"(?<!\d)[23]\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{7}(?!\d)")


STOPWORDS = {"[removed]", "[removed key]", "manager", "managers", "reset", "here", "below", "above", "is",
             "was", "for", "to", "and", "or", "the", "a", "an", "it", "this", "that", "my", "your", "on", "in",
             "at", "of", "with", "field", "box", "screen", "prompt", "change", "changed", "expired", "wrong",
             "strength", "protected", "required", "again", "please", "window", "tab", "file", "message",
             "limit", "usage", "count", "window."}
DIGIT_LABELS = re.compile(r"(?i)^(pin|pin ?code|otp|cvv|cvc|الرقم السري|رقم سري)$")


def _real_value(label, value):
    """False for "password manager", "pin the window", "token limit": words, not secrets."""
    v = value.lower().strip(".!?,;:'\"()")
    if not v or v in STOPWORDS or v.startswith("[removed"):
        return False
    if DIGIT_LABELS.match(label.strip()) and not re.search(r"\d", v):
        return False
    return True


def _luhn(digits):
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def _cards(text):
    out = []
    for m in CARD.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits) and len(set(digits)) > 1:
            out.append(m)
    return out


PASSWORDISH = re.compile(r"(?i)api|pass|pwd|pin|wi-?fi|cvv|cvc|كلمة|باسورد|سري|السري")


def find(text, lessons=False):
    """A list of (kind, matched text) for every secret found.

    lessons=True is for the lessons file, which quotes error messages ("The token '&&' is not valid",
    a git hash): there only real key shapes, cards, IDs and password/PIN values count."""
    text = text or ""
    found = [("private key", m.group(0)) for m in PRIVATE_KEY.finditer(text)]
    found += [("key", m.group(0)) for m in KEY_SHAPES.finditer(text)
              if not (lessons and re.fullmatch(r"[a-f0-9]+", m.group(0)))]
    found += [("card number", m.group(0)) for m in _cards(text)]
    found += [("ID number", m.group(0)) for m in NATIONAL_ID.finditer(text)]
    for m in LABELLED.finditer(text):
        value = m.group(3)
        if not _real_value(m.group(1), value):
            continue
        if lessons and not PASSWORDISH.search(m.group(1)):
            continue
        # Lesson text talks about passwords ("password storage", "passwords if..."): there a plain word after the
        # label counts only after "is", "=" or ":"; a value with digits always counts. Teacher Mode lost a hashing
        # lesson to "password storage" (23 Dec).
        if (lessons and not re.search(r"\d", value)
                and not re.search(r"(?i)\b(?:is|was)\b|[:=]|->|\u0647\u0648|\u0647\u064a", m.group(2))):
            continue
        found.append((m.group(1).lower(), value))
    return found


def redact(text):
    """(clean text, how many secrets were removed). Labels are kept so the sentence still reads."""
    text = text or ""
    n = 0

    def sub(pattern, repl, s):
        nonlocal n
        s2, k = pattern.subn(repl, s)
        n += k
        return s2

    text = sub(PRIVATE_KEY, "[removed private key]", text)
    text = sub(KEY_SHAPES, "[removed key]", text)
    for m in reversed(_cards(text)):
        text = text[:m.start()] + "[removed card number]" + text[m.end():]
        n += 1
    text = sub(NATIONAL_ID, "[removed ID number]", text)

    def labelled(m):
        nonlocal n
        if not _real_value(m.group(1), m.group(3)):
            return m.group(0)
        n += 1
        return m.group(1) + m.group(2) + "[removed]"

    text = LABELLED.sub(labelled, text)
    return text, n
