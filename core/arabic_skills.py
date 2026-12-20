"""Arabic and Egyptian-Arabic keywords for the skill picker (written by the Sonnet member, task 13).
Letters only, normalised alef/hamza, ta marbuta, alef maqsura; prefixes like al-, wa-, bi- are stripped."""
from functools import lru_cache
import json
import logging
import os
import re

DIACRITICS = re.compile("[\u064b-\u065f\u0670\u0640]")      # harakat, dagger alef, tatweel
TABLE = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ؤ": "و", "ئ": "ي", "ى": "ي", "ة": "ه",
                       "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9"})
PREFIXES = ("وبال", "وال", "بال", "فال", "كال", "لل", "ال", "و", "ف", "ب", "ل", "ك")


def norm(text):
    return DIACRITICS.sub("", (text or "")).translate(TABLE)


def tokens(text):
    # letters only: the Arabic question mark, comma and semicolon sit inside U+0600-06FF and must not stick to a word
    return re.findall("[\u0621-\u064a\u0671-\u06d3]+", norm(text))


def variants(tok):
    """The token, and the token without one attached prefix (و ف ب ل ك ال بال ...), so 'بالكالي' matches 'كالي'."""
    out = {tok}
    for p in PREFIXES:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            out.add(tok[len(p):])
    return out


def strip_al(tok):
    return tok[2:] if tok.startswith("ال") and len(tok) > 4 else tok


def _same(kw, tok):
    kws = {kw, strip_al(kw)}
    return any(strip_al(v) in kws or v in kws for v in variants(tok))


def ar_hits_python(question, keywords):
    """Number of keywords found. A phrase of 2+ words counts 2 (it is more specific than one word)."""
    toks = tokens(question)
    latin = set(re.findall(r"[a-z0-9]+", (question or "").lower()))
    score, found = 0, []
    for kw in keywords:
        strong = kw.startswith("!")          # "!word": a name only this skill uses (اوبونتو, اكسيل): counts 2
        kw = kw.lstrip("!")
        if re.fullmatch(r"[a-z0-9]+", kw):   # a Latin keyword (pip, typeerror) inside an Arabic message
            if kw in latin:
                score += 2 if strong else 1
                found.append(kw)
            continue
        k = tokens(kw)
        if not k:
            continue
        for i in range(len(toks) - len(k) + 1):
            if all(_same(k[j], toks[i + j]) for j in range(len(k))):
                score += 2 if (len(k) > 1 or strong) else 1
                found.append(kw)
                break
    return score, found


_FAST = None
_FAST_CHECKED = False


def choose_fast(candidate):
    examples = [("", []), ("أنا عايز بالكالي pip", ["كالي", "!pip", "غلط"]),
                ("صِيَانَةُ الشَّبَكَة ١٢", ["!صيانه الشبكه", "12", "شبكة"]),
                ("والمراجعة، اكسيل", ["!مراجعه", "إكسيل"])]
    try:
        if all(candidate(question, keys) == ar_hits_python(question, keys) for question, keys in examples):
            return candidate
    except (ValueError, TypeError, RuntimeError):
        pass
    return None


def configure_fast():
    """Load the optional accelerator once. Keep Python when an import or check fails."""
    global _FAST, _FAST_CHECKED
    if _FAST_CHECKED:
        return
    _FAST_CHECKED = True
    import logging
    log = logging.getLogger(__name__)
    if os.environ.get("JARVIS_DISABLE_FAST") == "1":
        log.info("Arabic skill scoring uses Python by request.")
        return
    try:
        from pathlib import Path
        from .improvement_rust import load_candidate
        root = Path(__file__).resolve().parents[1]
        candidate = load_candidate(root / "data/improvements")
        if candidate is None:
            from jarvis_fast import ar_hits as candidate
    except (ImportError, OSError, ValueError):
        log.info("Arabic skill scoring uses Python because jarvis_fast is unavailable.")
        return
    _FAST = choose_fast(candidate)
    if _FAST is None:
        log.warning("Arabic skill scoring uses Python because the accelerator self-check failed.")


_CAMEL_ENABLED = False


@lru_cache(maxsize=1)
def _camel():
    try:
        from camel_tools.utils.dediac import dediac_ar
        from camel_tools.utils.normalize import normalize_alef_ar, normalize_alef_maksura_ar, normalize_teh_marbuta_ar
    except (ImportError, OSError):
        logging.getLogger(__name__).info("CAMeL Tools unavailable; using the existing Arabic text handling.")
        return None

    def apply(text):
        stripped = dediac_ar(text.replace("\u0640", ""))
        return normalize_teh_marbuta_ar(normalize_alef_maksura_ar(normalize_alef_ar(stripped)))

    return apply


def configure_camel(enabled):
    global _CAMEL_ENABLED
    _CAMEL_ENABLED = enabled is True


def normalize_query(text):
    if _CAMEL_ENABLED and isinstance(text, str) and re.search(r"[\u0600-\u06ff]", text):
        normalize = _camel()
        if normalize:
            return normalize(text)
    return text


def ar_hits(question, keywords):
    configure_fast()
    question = normalize_query(question)
    if _FAST is not None and isinstance(question, str) and isinstance(keywords, (list, tuple)):
        return _FAST(question, list(keywords))
    return ar_hits_python(question, keywords)


_KW = None


def keywords():
    global _KW
    if _KW is None:
        try:
            with open(os.path.join(os.path.dirname(__file__), "skill_ar_keywords.json"), encoding="utf-8") as f:
                _KW = json.load(f)
        except (OSError, ValueError):
            _KW = {}
    return _KW


def score(question, skill_name):
    if not re.search("[؀-ۿ]", question or ""):
        return 0
    return ar_hits(question, keywords().get(skill_name, []))[0]
