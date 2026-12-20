"""Decide whether a request needs the fast, strong, or online model."""

import re


# ── Stronger-brain auto-router ──────────────────────────────────────────────────────────────
# A hard, self-contained, non-private question is answered by the stronger online AI (Gemini...)
# instead of the small local model. Anything that needs the laptop's files/project/screen, or that
# looks private, stays local. "Auto, but show me": it runs without asking, and shows what it sent.
AUTO_CODE = re.compile(r"\b(write|create|build|make|generate|implement|refactor|optimi[sz]e|convert|"
                       r"debug|fix)\b.{0,40}\b(code|script|program|programme|function|class|app|application|"
                       r"module|api|regex|query|algorithm|website|page|component|game|bot|parser|scraper)\b|"
                       r"\b(python|javascript|typescript|java|c\+\+|rust|golang|bash|powershell|sql|html|css|react)\b"
                       r".{0,30}\b(code|script|function|program|example|snippet)\b", re.I)
AUTO_LEARN = re.compile(r"\b(explain|how (does|do|can|to)|what(?:'s| is| are)|why (does|is|are)|study guide|"
                        r"cheat ?sheet|notes on|teach me|summar(?:y|ise|ize)|compare|difference between|"
                        r"walk me through|deep dive|give me (an )?overview)\b", re.I)
AUTO_ERROR = re.compile(r"traceback|exception|stack ?trace|\berror\b|\bfailed\b|not recognized|undefined|"
                        r"segmentation fault|cannot find|modulenotfound|syntaxerror", re.I)
AUTO_SKIP = re.compile(r"^\s*(hi|hey|hello|yo|thanks|thank you|ok|okay|cool|nice|good (morning|evening|night)|"
                       r"how are you|what time|what'?s the date|who are you)\b", re.I)
LOCAL_REF = re.compile(r"\bmy (file|folder|project|repo|screen|laptop|desktop|downloads|drive|notes?)\b|"
                       r"\bthe attached\b|\bopen (the )?file\b|\brun (this|it|the )\b|\bedit (this|the|my)\b|"
                       r"\bin my (project|folder|repo)\b|[A-Za-z]:\\\\|\bthis (repo|project|folder)\b", re.I)
NO_ONLINE = re.compile(r"\b(stay local|offline only|don'?t ask online|no online|do it locally|keep (it|this) local|"
                       r"without online|local only)\b", re.I)
# Things the local model genuinely can't know — these are what actually need the internet.
CURRENT = re.compile(r"\b(latest|newest|current(ly)?|right now|now in|today'?s|this (week|month|year)|20(2[6-9]|3\d)|"
                     r"weather|temperature|forecast|how (hot|cold|warm)|exchange rate|stock price|"
                     r"who won|score of|open (now|today)|"
                     r"recent(ly)?|up[ -]?to[ -]?date|released?|release date|version|changelog|"
                     r"price|pricing|cost of|news|who (is|are) the( current)?|as of|still (work|support|maintain))\b", re.I)
# The same idea in Arabic / Egyptian Arabic, and bare currency pairs ("USD to EGP", "سعر الدولار").
CURRENT_AR = re.compile(r"(طقس|الجو|درجة الحرار|سعر|أسعار|اسعار|النهارده|النهاردة|اليوم|دلوقتي|الآن|الان|"
                        r"حاليا|حالياً|أخبار|اخبار|نتيج|آخر إصدار|اخر اصدار|أحدث|احدث)")
CURRENCY = re.compile(r"\b(usd|egp|eur|gbp|sar|aed|kwd|qar|jpy|cny|btc|eth)\b|دولار|يورو|جنيه|ريال|درهم|"
                      r"استرليني|بيتكوين", re.I)


def is_current(text):
    """True for questions whose answer changes over time. The learning notebook only reuses an answer
    to such a question for the very same question (recall.same_question)."""
    t = text or ""
    return bool(CURRENT.search(t) or CURRENT_AR.search(t) or CURRENCY.search(t))


REFRESH_AFTER_DAYS = 2    # a remembered current-fact older than this is served now AND re-checked in the background
# An explicit request to go wide / use the stronger brain. Deliberately does NOT match a bare "online"
# or "ask online" — that routes to the compare-multiple-AIs tool (with approval), not this auto-router.
GO_ONLINE = re.compile(r"\b(research|search (the )?(web|internet|online)|look (it|that|this) up|"
                       r"on the (web|internet)|find (me )?(the )?(latest|current|newest|best)|"
                       r"in depth|in detail|deep dive|comprehensive|thorough(ly)?|full breakdown)\b", re.I)


# Which online AIs to prefer for which kind of question, strongest-for-the-job first. The list is a
# preference order, not a hard rule — only the ready ones are used, and the answers are compared.
SPECIALTY = {
    "code":    ["groq", "openrouter", "nvidia", "gemini", "mistral"],      # Groq is fast and strong at code
    "search":  ["gemini", "openrouter", "nvidia", "groq", "mistral"],      # Gemini is strong at web/search facts
    "general": ["gemini", "groq", "openrouter", "nvidia", "mistral"],
}
CODE_KIND = re.compile(r"\b(code|coding|script|function|class|regex|bug|debug|refactor|compile|"
                       r"python|javascript|typescript|java|c\+\+|rust|golang|bash|powershell|sql|html|css)\b", re.I)


# --- fast vs strong local model -----------------------------------------------------------------
# Quick, simple questions go to the small fast model; anything needing tools, code, files or real
# thinking stays on the strong model. Conservative: when unsure, use the strong model (full power).
FORCE_STRONG = re.compile(r"\b(think (hard|deeply|carefully)|use the (big|strong|smart|large|main|slow|9b|"
                          r"nine) (model|one)|big model|be thorough|take your time)\b", re.I)
FORCE_FAST = re.compile(r"\b(be quick|quick(ly)?|use the (fast|small|quick|little) (model|one)|just answer|"
                        r"fast model|short answer)\b", re.I)
_SIMPLE_START = re.compile(r"(?i)^(hi|hey|hello|yo|salam|سلام|thanks|thank you|شكرا|good (morning|afternoon|"
                           r"evening|night)|what|what's|whats|who|whos|who's|why|how|when|where|which|"
                           r"define|explain|tell me about|describe|is |are |was |were |does |do you|"
                           r"can you (explain|tell|describe)|should )")
# Words that mean "this needs the agent" (tools, files, the user's own stuff, actions) -> strong model.
_AGENTY = re.compile(r"\b(run|open|launch|start|stop|install|update|upgrade|download|clone|repo|repositor|"
                     r"file|files|folder|directory|save|write|create|make|build|edit|change|rename|delete|"
                     r"fix|debug|error|traceback|exception|script|code|program|command|powershell|terminal|"
                     r"screenshot|screen|search|research|look up|study guide|primer|revis|lecture|email|"
                     r"calendar|notion|github|drive|youtube|wellness|vitamin|lab|\bvm\b|نزّل|شغّل|افتح|my |our )",
                     re.I)


def use_fast_model(content):
    """True when this message is a quick question the small fast model can handle on its own."""
    c = (content or "").strip()
    if FORCE_STRONG.search(c):
        return False
    if FORCE_FAST.search(c):
        return True
    if len(c) > 160 or CURRENT.search(c) or GO_ONLINE.search(c) or _AGENTY.search(c):
        return False                                 # long, current-info, deep-dive, or tool-ish -> strong
    return bool(_SIMPLE_START.match(c))


VISION_FIX_INTENT = re.compile(
    r"(?i)\b(fix|solve|error|errors|not working|won'?t|doesn'?t work|isn'?t working|wrong|issue|"
    r"problem|failed|failing|help|why|what'?s wrong)\b|حل|مشكل|ليه|اصلح|مش شغال|مش بيشتغل|خطأ|ايرور")

CENTRAL_WORDS = ("learn", "know about me", "about me", "my data", "my info", "my stuff",
                 "pull", "sync", "import", "save to memory", "remember", "اعرف", "عرف", "بياناتي")


CENTRAL_PHRASES = ("pull my data", "learn about me", "learn more about me", "know about me",
                   "what do you know about me", "عرف عني", "اعرف عني", "اعرف عليا", "بياناتي")


def wants_central_learn(content):
    """True when the user is asking Jarvis to pull what Central knows about him and learn from it.
    Catches the 'Pull my data & learn' button label and natural phrasings directly, and otherwise
    a mention of Central plus a learn-ish verb — so ordinary Wellness questions
    ('did I take my vitamins') don't trigger it."""
    c = (content or "").lower()
    if any(p in c for p in CENTRAL_PHRASES):
        return True
    if "central" in c and any(w in c for w in CENTRAL_WORDS):
        return True
    return False


def _join_names(names):
    """['A','B','C'] -> 'A, B and C'."""
    names = list(names)
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " and " + names[-1]


def classify_online(content):
    """Rough kind of question, to pick which AIs are best suited."""
    c = content or ""
    if CODE_KIND.search(c):
        return "code"
    if CURRENT.search(c) or GO_ONLINE.search(c):
        return "search"
    return "general"


def pick_providers(kind, ids, n):
    """The up-to-n best-suited ready providers for this kind of question, best first."""
    order = SPECIALTY.get(kind, SPECIALTY["general"])
    picked = [p for p in order if p in ids][:n]
    return picked or ids[:n]


def auto_online_wanted(content, preset):
    """Conservative: only send a question to the stronger online AI when it genuinely needs the internet
    (current facts), when the user explicitly asks to go online/deep, on the 'fix' preset, or for a big
    pasted traceback. Ordinary questions, coding, file work and study guides stay on local Jarvis — being
    strong offline is the whole point, and this stops trivial questions getting shipped to the cloud."""
    c = content or ""
    if preset == "fix":                            # the user explicitly chose the stronger brain
        return True
    if len(c.strip()) < 15 or AUTO_SKIP.search(c) or NO_ONLINE.search(c) or LOCAL_REF.search(c):
        return False
    if CURRENT.search(c) or GO_ONLINE.search(c):
        return True
    if AUTO_ERROR.search(c) and len(c) > 200:      # a real traceback pasted in, not just the word "error"
        return True
    return False


# Coding and security requests go to their own model (Settings: coding_model, security_model). Both default to
# qwen3.5:4b, which beat shosho on coding and security in two benchmark runs (FINAL_REVIEW.md, 18 Dec).
CODING_WORDS = re.compile(
    r"\b(?:(?:source|my|this|python|following) code|code (?:review|snippet|file)|coding|programming|script|"
    r"function|debug|bug|traceback|exception|syntax(?: error)?|refactor|compile|stack trace|python|javascript|"
    r"typescript|powershell|bash|regex|\w+\.(?:py|js|ts|ps1|sh|bat|java|cpp|cs|go|rs))\b"
    r"|\b[a-z_]\w*\([^()\n]*\)|\bPS(?=\s*(?:\d|command|script))|كود|البرمجة|برمجة|سكريبت|اسكريبت", re.I)
SECURITY_WORDS = re.compile(
    r"\b(?:malware|ransomware|virus ?total|malwarebazaar|phishing|vulnerab\w*|exploit\w*|cve-\d{4}-\d+|"
    r"mitre|att&ck|ttp|ioc|indicators? of compromise|hash(?:es)?|sha-?256|md5|reputation|threat|"
    r"incident response|forensic\w*|t\d{4}(?:\.\d{3})?)\b"
    r"|برمجية خبيثة|برمجيات خبيثة|فيروس|ثغر|اختراق|سمعة|الهاش|هاش|تهديد", re.I)


def specialist_role(text, coding=False):
    """Which specialist setting fits this request: a fix-and-run job, coding, security, Arabic, or none.

    coding=True means a Debug or repair job (edit the file, run it, explain). Those use debug_model, which stays
    on shosho: in the self-test, qwen3.5:4b failed "fix a hard bug and explain it" 3 of 3 times where shosho
    passed 2 of 3 (18 Dec)."""
    text = text or ""
    if coding:
        return "debug_model"
    if CODING_WORDS.search(text):
        return "coding_model"
    if SECURITY_WORDS.search(text):
        return "security_model"
    if re.search(r"[\u0600-\u06ff]", text):
        return "arabic_model"
    return ""


def specialist_model(text, config, installed, default, coding=False):
    """Choose an installed local specialist for a non-quick request."""
    role = specialist_role(text, coding)
    model = config.get(role) if role else None
    if not model or not isinstance(model, str):
        return default
    return model if any(name == model or name == model + ":latest" for name in installed) else default
