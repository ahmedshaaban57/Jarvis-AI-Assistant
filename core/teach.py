"""
Teach mode: explains a whole lecture part by part, like a tutor, instead of summarising it.

A summary squeezes a lecture into a few paragraphs; that loses the details you need to learn it.
Teach mode splits the slides into parts of a few pages, keeps an outline of the whole lecture in
view, and explains every part in full: what each idea is, how it works, an example, why it
matters, then two quick questions to check yourself. Works fully offline with the local model.
"""

import hashlib
import json
import os
import re
import time

# "explain / teach me this lecture" (and Arabic: اشرح، فهمني، علمني، ذاكر معايا) -> teach.
# "summarise / لخص" stays a summary.
TEACH_ASK = re.compile(r"\b(explain|teach|walk me through|go through|help me (understand|study)|study with me|"
                       r"break (it|this) down)\b|اشرح|شرح|فهمني|فهّمني|علمني|ذاكر", re.I)
SUMMARY_ASK = re.compile(r"summar|sammer|summer?ize|\btl;?dr\b|لخص|ملخص|تلخيص", re.I)
REFERS_TO_DOC = re.compile(r"lecture|slides?|pdf|chapter|document|file|notes|section|المحاضر|الملف|السلايد|الشابتر",
                           re.I)

PART_CHARS = 6000          # about 1,500 tokens of slides per part: room for a full explanation
MIN_CHARS = 400            # shorter than this isn't worth teaching in parts

SYSTEM = """You are Jarvis, teaching Ahmed, a cybersecurity student, one lecture part by part, like a
great tutor sitting next to him. You get the outline of the whole lecture and the slides of one part.

Teach this part:
- Explain every idea on these slides, in order. Don't skip slides and don't just repeat headings.
- For each idea: what it is, how it works (step by step for a process or protocol), a concrete
  example or analogy, and why it matters (the security angle when there is one).
- Define each technical term the first time it appears. Work through any formula, algorithm,
  table or diagram the slides describe.
- If a slide is unclear, incomplete or seems wrong, say so in one line and give the correct idea.
- Use a short ### heading per topic and short paragraphs. Bullets only for steps or lists.
- End with "**Check yourself:**" and 2 short questions about this part, then "**Answers:**" with
  one line each.
No greeting, no summary of the whole lecture, don't repeat earlier parts, write in English."""

QUIZ = """Write 2 short questions that check whether a student understood these slides, numbered 1 and 2,
then a line "**Answers:**" and one short answer line for each. Nothing else, no greeting, English."""

WRAP_SYSTEM = """You are Jarvis, finishing a lecture you just taught Ahmed part by part. From the outline,
give the big picture in at most 6 bullets: the main ideas and how they connect. Then one line:
"Most likely exam focus:" with the 2 or 3 topics that matter most. English, no greeting."""


# Not a lecture: questions about Jarvis's own window, and requests to MAKE a file.
NOT_A_LECTURE = re.compile(r"side ?bar|سايد ?بار|السايد|\bjarvis'?s? (own )?(window|app|buttons?|panels?|settings|features|tools)\b|"
                           r"your (window|buttons|settings|panels?|features)|"
                           r"\b(make|create|build|write|generate|prepare)\b.{0,40}\b(word|docx|document|powerpoint|"
                           r"pptx|excel|xlsx|sheet|deck|presentation|file)\b|"
                           r"(اعمل|اكتب|جهز|اعملي|اعمللي).{0,30}(وورد|ورد|دوكيمنت|ملف|باوربوينت|بوربوينت|اكسل|شيت|بريزنتيشن)",
                           re.I)


def wants_teach(text, has_doc):
    """True when he asks to be taught a lecture (not summarised) and there is a document."""
    text = text or ""
    if not has_doc or SUMMARY_ASK.search(text) or NOT_A_LECTURE.search(text):
        return False
    return bool(TEACH_ASK.search(text)) or text.strip().lower().startswith("/teach")


def mentions_doc(text):
    return bool(REFERS_TO_DOC.search(text or ""))


def pages_of(text):
    """[(page number, text)] from read_document's "[page N]" markers, or None for non-PDF text."""
    bits = re.split(r"\[page (\d+)\]\n?", text or "")
    if len(bits) < 3:
        return None
    return [(int(bits[i]), bits[i + 1].strip()) for i in range(1, len(bits) - 1, 2)]


def split_parts(text, size=PART_CHARS):
    """Groups slides into parts of about `size` characters. Each part: {"label", "text"}."""
    pages = pages_of(text)
    if pages:
        parts, cur, first = [], [], None
        for num, body in pages:
            if not body:
                continue
            if cur and sum(len(b) for _, b in cur) + len(body) > size:
                parts.append(cur)
                cur = []
            cur.append((num, body))
        if cur:
            parts.append(cur)
        out = []
        for group in parts:
            a, b = group[0][0], group[-1][0]
            out.append({"label": f"slide {a}" if a == b else f"slides {a}–{b}",
                        "text": "\n\n".join(f"[slide {n}]\n{body}" for n, body in group)})
        return out
    paras = [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]
    out, cur = [], []
    for p in paras:
        if cur and sum(len(x) for x in cur) + len(p) > size:
            out.append(cur)
            cur = []
        cur.append(p[:size * 2])
    if cur:
        out.append(cur)
    return [{"label": f"section {i}", "text": "\n\n".join(c)} for i, c in enumerate(out, 1)]


def outline(text, limit=60):
    """The first line of each slide: usually its title. Costs no model time."""
    pages = pages_of(text)
    if not pages:
        heads = [ln.strip() for ln in (text or "").splitlines() if ln.strip().startswith("#")]
        return "\n".join(heads[:limit]) or "(no slide titles found)"
    lines = []
    for num, body in pages:
        first = next((ln.strip() for ln in body.splitlines() if len(ln.strip()) > 2), "")
        if first:
            lines.append(f"{num}. {first[:90]}")
    return "\n".join(lines[:limit])


def teach(stream_fn, emit, name, text, request="", cancelled=lambda: False, part_chars=PART_CHARS):
    """Teaches `text` part by part. stream_fn(messages) returns the answer text after streaming
    it (the caller shows it); emit(event) sends status and headings. Returns the whole lesson."""
    parts = split_parts(text, part_chars)
    if not parts:
        return ""
    plan = outline(text)
    focus = re.sub(r"^\s*/teach\s*", "", request or "", flags=re.I).strip()
    lesson = []

    def say(s):
        lesson.append(s)
        emit({"t": "text", "v": s})

    say(f"Teaching **{name}** in {len(parts)} part{'s' if len(parts) > 1 else ''}. "
        "Press Stop any time; what you've read so far is kept.\n\n")
    for i, part in enumerate(parts, 1):
        if cancelled():
            break
        emit({"t": "status", "v": f"Teaching {name}: part {i} of {len(parts)} ({part['label']})"})
        say(f"## Part {i} of {len(parts)}: {part['label']}\n\n")
        user = (f"Lecture: {name}\n\nOutline of the whole lecture:\n{plan}\n\n"
                + (f"What Ahmed asked: {focus}\n\n" if focus else "")
                + f"Part {i} of {len(parts)} ({part['label']}). Teach this part now:\n\n{part['text']}")
        part_text = stream_fn([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]) or ""
        lesson.append(part_text)
        if not re.search(r"check yourself", part_text, re.I) and not cancelled():   # the model sometimes skips them
            say("\n\n**Check yourself:**\n\n")
            lesson.append(stream_fn([{"role": "system", "content": QUIZ},
                                     {"role": "user", "content": f"The slides:\n{part['text']}"}]) or "")
        say("\n\n")
    if len(parts) > 1 and not cancelled():
        emit({"t": "status", "v": f"Teaching {name}: the big picture"})
        say("## The big picture\n\n")
        lesson.append(stream_fn([{"role": "system", "content": WRAP_SYSTEM},
                                 {"role": "user", "content": f"Lecture: {name}\n\nOutline:\n{plan}"}]))
    return "".join(lesson).strip()


# ---- saved lessons: teaching the same lecture again costs nothing -----------------------------
VERSION = "1"                       # bump when SYSTEM changes, so old lessons are made again
FRESH = re.compile(r"from scratch|fresh|new (lesson|explanation)|re-?explain|regenerate|من الأول|من الاول|من جديد",
                   re.I)
GENERIC = set("explain teach lecture lec slides slide this that the and for with please number pdf file me my "
              "from about part again simply simple easy walk through help understand study go break down "
              "اشرح المحاضرة محاضرة المحاضره محاضره رقم الملف دي ده تاني لي بسهولة ببساطة".split())


def cache_key(text, request, model, name=""):
    """Same lecture + same model + same focus = same lesson. Words of the file name don't count as focus."""
    skip = GENERIC | set(re.findall(r"[a-z\u0600-\u06ff]{3,}", (name or "").lower()))
    focus = sorted({w for w in re.findall(r"[a-z\u0600-\u06ff]{3,}", (request or "").lower())
                    if w not in skip and not FRESH.search(w)})
    raw = f"{VERSION}|{model}|{PART_CHARS}|{' '.join(focus)}|".encode() + (text or "").encode("utf-8", "replace")
    return hashlib.sha1(raw, usedforsecurity=False).hexdigest()[:20]


def load_saved(folder, key):
    try:
        with open(os.path.join(folder, key + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(folder, key, name, lesson):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, key + ".json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "made": time.time(), "lesson": lesson}, f)


def replay(saved, emit):
    """Shows a saved lesson at once, in pieces, so the window renders it like a normal answer."""
    when = time.strftime("%d %b %Y", time.localtime(saved.get("made", time.time())))
    note = (f"*Your saved lesson from {when}: shown instantly, no GPU work. "
            "Say \"explain it again from scratch\" for a new one.*\n\n")
    text = note + saved["lesson"]
    for i in range(0, len(text), 400):
        emit({"t": "text", "v": text[i:i + 400]})
    return text
