"""Exact weekday arithmetic for "if today is Monday, what day is it in 10 days?" questions.

A small local model miscounts these (Monday + 10 days -> "Wednesday"), so the server works the answer out
here and hands it to the model as a fact. Only fires when the message sets up a pretend weekday AND asks
for an offset from it; anything else returns None.
"""
import re

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_AR_DAYS = {
    0: r"(?:ال)?[اإ]?[ثت]نين",
    1: r"(?:ال)?[ثت]لا[ثت]اء?|(?:ال)?[ثت]لات",
    2: r"(?:ال)?[أا]ربع(?:اء)?",
    3: r"(?:ال)?خميس",
    4: r"(?:ال)?جمع[ةه]",
    5: r"(?:ال)?سب[تت]",
    6: r"(?:ال)?[أا]?حد",
}
_EN_DAYS = {i: d.lower() for i, d in enumerate(DAYS)}
_EN_DAY_RE = "|".join(_EN_DAYS.values())
_AR_DAY_RE = "|".join(f"(?:{p})" for p in _AR_DAYS.values())

# "if today is Monday", "suppose it's Friday", "today is Tuesday in this puzzle", "لو النهارده الاتنين"
_PREMISE = re.compile(
    rf"(?:\b(?:if|suppose|assume|assuming|say|imagine|pretend)\b[^.?!\n]{{0,25}}?\b(?:today|it)(?:'s|\s+is|\s+was|\s+were)\s+"
    rf"(?P<en>{_EN_DAY_RE})\b(?!\s+(?:tomorrow|yesterday))|\btoday\s+is\s+(?P<en2>{_EN_DAY_RE})\s+in\s+(?:this|the|a)\s+(?:puzzle|example|question|scenario)"
    rf"|(?:لو|افرض|افترض|نفترض)\s+(?:[اإ]ن\s+)?(?:ال)?[نا]?(?:نهارده|نهاردة|يوم)\s+(?:هو\s+|يوم\s+)?(?P<ar>{_AR_DAY_RE}))",
    re.I)

# The question has to ask for a day, not just mention one ("if today is Monday, remind me...").
_ASKS_DAY = re.compile(r"\b(?:what|which)\b[^?.!\n]{0,20}\b(?:day|weekday)\b|\bwhat\s+(?:will|would|was|is)\s+it\s+be\b"
                       r"|يوم\s+[اإ]يه|[اإ]يه\s+(?:اليوم|يوم)|(?:يبقى|هيبقى|كان|يكون|هيكون)\s+(?:يوم\s+)?[اإ]يه", re.I)

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_WORDS = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
          "thirty": 30, "hundred": 100, "a hundred": 100}
_NUM = r"(\d+|" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")"


def _n(s):
    s = s.lower()
    return int(s) if s.isdigit() else _WORDS[s]


def _offset(text):
    """Total day offset the question asks for, or None if it asks for none."""
    t = text.translate(_AR_DIGITS).lower()
    total, seen = 0, False
    # English: "in 10 days", "10 days from now/later/after", "2 weeks", "3 days ago/before"
    # "3 more days", "2 extra weeks" count too: "in 2 days and then 3 more days" is 5 days (Ahmed, 8 Dec)
    for m in re.finditer(rf"\b{_NUM}\s+(?:(?:more|extra|additional|further)\s+)?(day|days|week|weeks)\b(\s+(?:ago|before|earlier|back))?", t):
        k = _n(m.group(1)) * (7 if m.group(2).startswith("week") else 1)
        total += -k if m.group(3) else k
        seen = True
    if re.search(r"\bday after tomorrow\b", t):
        total, seen = total + 2, True
    elif re.search(r"\btomorrow\b", t):
        total, seen = total + 1, True
    if re.search(r"\bday before yesterday\b", t):
        total, seen = total - 2, True
    elif re.search(r"\byesterday\b", t):
        total, seen = total - 1, True
    # Arabic: "بعد 10 أيام", "بعد أسبوعين ويوم", "قبل 3 أيام", "بكرة", "بعد بكرة", "امبارح"
    for m in re.finditer(r"(بعد|قبل)\s+(\d+)\s*(يوم|ايام|أيام|اسبوع|أسبوع|اسابيع|أسابيع)", t):
        k = int(m.group(2)) * (7 if re.search("سبوع|سابيع", m.group(3)) else 1)
        total += k if m.group(1) == "بعد" else -k
        seen = True
    for m in re.finditer(r"(بعد|قبل)\s+([اأ]سبوعين|[اأ]سبوع|يومين|يوم)(?!\s*\d)", t):
        k = {"اسبوعين": 14, "أسبوعين": 14, "اسبوع": 7, "أسبوع": 7, "يومين": 2, "يوم": 1}[m.group(2)]
        total += k if m.group(1) == "بعد" else -k
        seen = True
    # "وبعدين 3 أيام كمان", "ويومين كمان": more days added on, when no بعد/قبل in front already counted them
    for m in re.finditer(r"(?:(\d+)\s*(?:يوم|ايام|أيام)|(يومين)|(يوم))\s+كمان", t):
        if re.search(r"(?:بعد|قبل)\s*$", t[:m.start()]):
            continue
        k = int(m.group(1)) if m.group(1) else 2 if m.group(2) else 1
        total, seen = total + k, True    # "أسبوعين ويوم", "أسبوع ويومين", "أسبوع و3 أيام": the days added on after a week count
    m = seen and re.search(r"[اأ]سبوع\S*\s+و\s*(?:(يومين)|(يوم)|(\d+)\s*(?:يوم|ايام|أيام))", t)
    if m:
        k = 2 if m.group(1) else 1 if m.group(2) else int(m.group(3))
        total += k if total >= 0 else -k
    if re.search(r"بعد\s+بكر[ةه]", t):
        total, seen = total + 2, True
    elif re.search(r"\bبكر[ةه]\b", t):
        total, seen = total + 1, True
    if re.search(r"[اإ]مبارح|[اأ]مس\b", t):
        total, seen = total - 1, True
    return total if seen else None


def _premise_day(text):
    m = _PREMISE.search(text)
    if not m:
        return None
    if m.group("en") or m.group("en2"):
        return DAYS.index((m.group("en") or m.group("en2")).capitalize())
    word = m.group("ar")
    return next(i for i, p in _AR_DAYS.items() if re.fullmatch(p, word))


def solve(text):
    """(start day, offset, answer day) for a pretend-weekday offset question, or None."""
    if not text or len(text) > 200 or "\n" in text.strip():
        return None
    if not _ASKS_DAY.search(text):
        return None
    start = _premise_day(text)
    if start is None:
        return None
    off = _offset(text)
    if off is None or off == 0:
        return None
    return DAYS[start], off, DAYS[(start + off) % 7]


def _when(off):
    n = abs(off)
    unit = "day" if n == 1 else "days"
    return f"{n} {unit} later" if off > 0 else f"{n} {unit} earlier"


def hint(text):
    """A one-line fact for the model, or None."""
    s = solve(text)
    if not s:
        return None
    return (f"Date math, worked out exactly (use this, don't recount): if today is {s[0]}, "
            f"then {_when(s[1])} is {s[2]}.")


def answer(text):
    """The finished answer, shown without the model, or None."""
    s = solve(text)
    if not s:
        return None
    start, off, end = s
    if re.search(r"[\u0621-\u064a]", text):          # he asked in Arabic: answer in Arabic
        ar = dict(zip(DAYS, ["الاتنين", "التلات", "الأربع", "الخميس", "الجمعة", "السبت", "الحد"]))
        n = abs(off)
        span = "يوم" if n == 1 else "يومين" if n == 2 else f"{n} أيام" if n <= 10 else f"{n} يوم"
        return f"لو النهارده {ar[start]}، {'بعد' if off > 0 else 'من'} {span}{'' if off > 0 else ' فات'} يبقى **{ar[end]}**."
    weeks, days = divmod(abs(off), 7)
    why = ""
    if abs(off) >= 7:
        why = (f" ({abs(off)} days is {weeks} full week{'s' if weeks > 1 else ''}"
               f"{f' and {days} day' + ('s' if days > 1 else '') if days else ''}"
               f"{', so the weekday stays the same' if not days else ''}.)")
    return f"If today is {start}, then {_when(off)} it's **{end}**.{why}"
