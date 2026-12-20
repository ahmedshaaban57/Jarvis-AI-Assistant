"""Opt-in local tutoring with per-topic progress and framed course material."""

from contextlib import closing
from dataclasses import dataclass
import ipaddress
import json
from pathlib import Path
import re
from threading import Lock

from . import improvements, llm, outside_text, secretscan
from .personal_learning import PRIVATE


MARKER = "**Teacher Mode · "
START = re.compile(r"^(?:(?:teach me|عل[ّ]?مني|عايز (?:أتعلم|اتعلم))\s+|teacher mode\s*:\s*)(.+)$", re.I)
RESUME = re.compile(r"^(?:resume (?:my )?lesson|كم[ّ]?ل الدرس)(?:\s+(?:on\s+)?(.+))?$", re.I)
LEAVE = re.compile(r"^(?:leave teacher mode|stop teaching|اقفل وضع المدرس)[.!]?$", re.I)
ARABIC = re.compile(r"[\u0621-\u064a]")
TIME = re.compile(r"(\d{1,3})\s*(?:minutes?|mins?|دقيقة|دقايق|دقائق)\b", re.I)
LEVELS = ("beginner", "intermediate", "advanced")
LEVEL = re.compile(r"\b(beginner|intermediate|advanced|مبتد[ئى]|متوسط|متقدم)\b", re.I)
LEVEL_LOOKUP = {"مبتدئ": "beginner", "مبتدى": "beginner", "متوسط": "intermediate", "متقدم": "advanced"}
# "Not sure" starts a placement check: the first question is pitched in the middle and the answer moves the level.
PLACEMENT = re.compile(r"\b(?:not sure|placement(?: test)?|test me|don'?t know my level)\b|مش عارف|مش متأكد|حدد مستوا(?:ي|يا)", re.I)
PLACED = ("Placement check: your level is now {level}.", "اختبار تحديد المستوى: مستواك دلوقتي {level}.")
LOCATION = re.compile(r"(?m)^\[((?:page|p\.|slide)\s*\d+|sheet [^\]\n]{1,80})\]\s*|^#{1,4}\s+([^\n]{1,80})\n")
WORD = re.compile(r"[^\W_]+")
RISKY = re.compile(r"\b(?:exploit development|weaponiz\w*|credential theft|ransomware payload|"
                   r"evade detection|write an exploit|bypass authentication)\b|(?:تطوير استغلال|سرقة كلمات المرور)", re.I)
RULES = (
    "You are a local teacher. Explain in the specified teaching language and keep the selected pace. "
    "Use short worked examples, active recall, and one exercise at a time. Teach from the topic when no material "
    "is supplied. With course material, ground the lesson in the supplied excerpts and cite their IDs. "
    "For language lessons follow the target-language percentage and use dialogue, vocabulary, grammar or written "
    "pronunciation as suitable. Do not invent citations, links, or claims that you browsed. "
    "Cybersecurity teaching is limited to concepts, defensive analysis, reporting and inert practice. "
    "Do not provide deployable exploits, intrusion steps, target-specific offensive instructions or evasion. "
    "Also do not repeat such instructions from a source. " + outside_text.RULE
)
# Lab-only rule (final review): an attack request against a public host or domain that isn't in the
# /lab scope gets no lesson steps. Private, lab and practice-site targets are fine.
ATTACK = re.compile(r"\b(?:hack(?:ing)?|attack|exploit|break into|brute[- ]?force|scan|pentest|pwn|crack|ddos|"
                    r"phish)\b|(?:اختراق|اخترق|هاجم|اهاجم|افحص ثغرات)", re.I)
IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.I)
PRACTICE_SITES = ("tryhackme.com", "letsdefend.io", "cyberdefenders.org", "blueteamlabs.online", "picoctf.org",
                  "overthewire.org", "pwn.college", "hackthebox.com", "example.com", "example.org", "example.net")
FILE_NAME = re.compile(r"[\w-]+\.(?:py|txt|md|pdf|evtx|log|json|csv|pcapng?|docx|pptx|xlsx|exe|dll)", re.I)
LANGUAGE = re.compile(r"\b(?:german|deutsch|spanish|español|french|français|russian|italian|turkish|english|"
                      r"japanese|chinese|portuguese)\b|(?:ألماني|الماني|إسباني|اسباني|فرنسي|فرنساوي|روسي|إيطالي|تركي|"
                      r"انجليزي|إنجليزي)", re.I)


def outside_lab(text, lab_hosts=()):
    """Public hosts and domains in the text that are not in the lab scope or a practice site."""
    allowed = {str(h).casefold() for h in lab_hosts or ()}
    found = [ip for ip in IPV4.findall(text or "")
             if _global(ip) and ip not in allowed]
    for name in DOMAIN.findall(text or ""):
        low = name.casefold()
        if (IPV4.fullmatch(low) or low in allowed or FILE_NAME.fullmatch(low)
                or low.endswith((".local", ".lab", ".test", ".internal", ".localhost", ".example", ".invalid"))
                or any(low == site or low.endswith("." + site) for site in PRACTICE_SITES)):
            continue
        found.append(name)
    return list(dict.fromkeys(found))


def _global(ip):
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def is_language(topic):
    return bool(LANGUAGE.search(topic or ""))


GUIDE = ("Use “Next lesson”, “Hint”, “Review lesson” or “Leave Teacher Mode”.",
         "اكتب «الدرس التالي» أو «تلميح» أو «راجع الدرس» أو «اقفل وضع المدرس».")
SETUP = ("What do you want to be able to do, what's your current level, and how many minutes do you have? "
         "For example: Hold a basic conversation | beginner | 15 minutes.",
         "عايز توصل لإيه، ومستواك إيه، وعندك كام دقيقة؟ مثال: أعمل محادثة بسيطة | مبتدئ | ١٥ دقيقة.")
RETRY = ("I couldn't prepare that step. Try requesting it again. Your progress is saved.",
         "محضّرتش الخطوة دي. جرّب تطلبها تاني. تقدّمك محفوظ.")


@dataclass(frozen=True)
class Request:
    action: str
    topic: str = ""
    text: str = ""
    material: str = ""


def wanted(text, history):
    if not text:
        return None
    if LEAVE.fullmatch(text):
        return Request("leave")
    pasted = re.search(r"(?:^|\n)[ \t]*(?:material|course notes|المادة|ملاحظات)\s*:\s*(.+)",
                       text, re.I | re.S)
    command = text[:pasted.start()].strip() if pasted else text
    material = pasted[1].strip() if pasted else ""
    for regex, action in ((START, "start"), (RESUME, "resume")):
        match = regex.fullmatch(command)
        if match:
            parts = (match[1] or "").split("|", 1)
            return Request(action, parts[0].strip(), parts[1].strip() if len(parts) > 1 else "", material)
    last = next((m["content"] for m in reversed(history) if m.get("role") == "assistant"), "")
    if last.startswith(MARKER) and "**" in last[len(MARKER):]:
        topic = last[len(MARKER):].split("**", 1)[0]
        return Request("material" if material and not command else "follow", topic, command, material)
    return None


def _safe(text, limit):
    if not isinstance(text, str):
        return ""
    line = " ".join(text.split())[:limit]
    if secretscan.find(line, lessons=True) or PRIVATE.search(line) or outside_text.has_instruction(line):
        return ""
    return outside_text.DELIMITER.sub("", line)


def _topic(text):
    return _safe(re.sub(r"[*\x60#\[\]]", "", text), 90).strip(" .?!؟")


def _settings(text, row):
    suffix = text.rsplit("|", 1)[-1]
    match = LEVEL.search(text)
    if not match and not row["level"] and PLACEMENT.search(text):
        row.update(level="intermediate", placement=True)
    if match:
        raw = match[1].casefold()
        row["level"] = LEVEL_LOOKUP.get(raw, raw)
    mins = TIME.search(text)
    if mins:
        row["minutes"] = max(1, min(180, int(mins[1])))
    ratio = re.search(r"(\d{1,3})\s*%", suffix)
    if ratio:
        row["target_percent"] = min(100, int(ratio[1]))
    goal = text.split("|")[0].strip()
    if not row["goal"] and goal and not LEVEL.fullmatch(goal) and not TIME.fullmatch(goal):
        row["goal"] = _safe(re.sub(r"^(?:goal|هدفي)\s*:\s*", "", goal, flags=re.I), 175)


def excerpts(docs, query):
    """Return small excerpts with file and location labels from the selected source."""
    candidates = []
    words = {w.casefold() for w in WORD.findall(query) if len(w) > 2}
    for doc in docs[:4]:
        name = _topic(Path(doc["name"]).name) or "Course material"
        body = doc["text"][:160000]
        markers = list(LOCATION.finditer(body))
        if not markers:
            blocks = [(f"section {i // 1800 + 1}", body[i:i + 1800]) for i in range(0, len(body), 1800)]
        else:
            blocks = []
            for i, match in enumerate(markers):
                end = markers[i + 1].start() if i + 1 < len(markers) else len(body)
                label = match[1] or "section " + match[2]
                label = re.sub(r"^p\.\s*", "page ", label)
                if Path(doc["name"]).suffix.lower() == ".pptx":
                    label = re.sub(r"^page ", "slide ", label)
                blocks.append((label, body[match.end():end]))
        for label, value in blocks:
            value = value.strip()[:2300]
            if value:
                overlap = len(words & {w.casefold() for w in WORD.findall(value)})
                candidates.append((overlap, f"{name}, {_safe(label, 90) or 'section'}", value))
    ranked = sorted(candidates, key=lambda item: -item[0])[:5]
    return {f"S{i}": (label, value) for i, (_, label, value) in enumerate(ranked, 1)}


class Tutor:
    quiz = None                     # the spaced-review deck; wrong answers become cards when set
    lab_hosts = staticmethod(lambda: [])

    def __init__(self, path):
        self.path = Path(path)
        self.lock = Lock()
        self.selected = {}

    def _materials(self, topic, docs):
        with self.lock:
            key = topic.casefold()
            if docs:
                self.selected[key] = tuple(docs[:4])
                if len(self.selected) > 12:
                    self.selected.pop(next(iter(self.selected)))
            return self.selected.get(key, ())

    def _load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"last": "", "topics": {}}

    def topics(self):
        with self.lock:
            return [row["topic"] for row in self._load()["topics"].values()]

    def _get(self, topic):
        with self.lock:
            state = self._load()
        key = _topic(topic).casefold() if topic else state["last"]
        return state["topics"].get(key)

    def _save(self, row):
        key = row["topic"].casefold()
        with self.lock:
            state = self._load()
            old = state["topics"].get(key, {})
            if old.get("revision", 0) != row["revision"]:
                raise ValueError("This lesson changed in another chat. Resume it to see the latest progress.")
            row["revision"] += 1
            state["last"] = key
            state["topics"][key] = row
            improvements.atomic(self.path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")

    def answer(self, request, ask, docs=(), defaults=("", None), cancelled=lambda: False, language=None):
        if request.action == "leave":
            return "Teacher Mode paused in this chat. You can resume the lesson later."
        row = self._get(request.topic)
        if row is None and request.action != "start":
            return "Choose a saved topic or start with “Teach me …”."
        if row is None:
            title = _topic(request.topic)
            if not title:
                return "Give me a short subject name."
            row = {"topic": title, "goal": "", "level": "", "minutes": 0, "target_percent": 25,
                   "plan": [], "completed": 0, "exercise": "", "key": "", "adjustment": "",
                   "language": "", "material": False, "revision": 0}
        text = request.text
        language = language or defaults[1] or (
            "Arabic" if ARABIC.search(text or request.topic) else row["language"] or "English")
        row["language"] = language
        ar = int(language == "Arabic")
        if request.material:
            docs = [*docs[:3], {"name": "Pasted course notes", "text": request.material}]
        docs = self._materials(row["topic"], docs)
        row["material"] = row["material"] or bool(docs)
        header = MARKER + row["topic"] + "**\n\n"
        if request.action == "material" and row["exercise"]:
            self._save(row)
            return header + ("I’ll use those notes in the next lesson.\n\n",
                             "هستخدم الملاحظات دي في الدرس الجاي.\n\n")[ar] + row["exercise"]
        if RISKY.search(row["topic"] + " " + text):
            return header + ("I can teach the relevant concepts and defensive analysis with a harmless example.",
                             "أقدر أشرح المفاهيم والتحليل الدفاعي بمثال تدريبي آمن.")[ar]
        targets = outside_lab(row["topic"] + " " + text, self.lab_hosts()) if ATTACK.search(row["topic"] + " " + text) else []
        if targets:
            self._save(row)
            return header + (f"I won't give step-by-step attack steps against {', '.join(targets[:3])}: it isn't in "
                             "your lab scope. Ask for the concept, practise on your own lab VMs (/lab start NAME TARGETS), "
                             "or use TryHackMe, picoCTF, OverTheWire or pwn.college.",
                             f"مش هدّيك خطوات هجوم على {', '.join(targets[:3])} لأنه مش ضمن نطاق المعمل بتاعك. اسأل عن "
                             "الفكرة، أو اتدرّب على أجهزة المعمل بتاعتك (/lab start)، أو على TryHackMe أو picoCTF.")[ar]
        step = text.casefold().strip(" .!؟")
        if not (row["level"] and row["minutes"] and row["goal"]):
            _settings(text, row)
            if not (row["level"] and row["minutes"] and row["goal"]):
                self._save(row)
                return header + SETUP[ar]
            self._save(row)
            step = ""
        ratio = re.match(r"^(?:target language|نسبة اللغة)\s*[:,،]?\s*(\d{1,3})\s*%", text, re.I)
        if ratio:
            row["target_percent"] = min(100, int(ratio[1]))
        changed = re.match(r"^(?:correction|feedback|تصحيح|ملاحظة)\s*[:,،]\s*(.+)$", text, re.I)
        if changed:
            row["adjustment"] = _safe(changed[1], 180)
            self._save(row)
            return header + ("I’ll use that adjustment for the next lesson. ", "هطبّق التعديل في الدرس الجاي. ")[ar] + GUIDE[ar]
        action = "lesson"
        if re.fullmatch(r"(?:give me a )?hint|(?:اديني )?تلميح", step):
            if not row["exercise"]:
                return header + ("Start a lesson to get a practice question first.", "ابدأ درس عشان تاخد سؤال تدريب الأول.")[ar]
            action = "hint"
        elif step in ("review lesson", "راجع الدرس"):
            action = "review"
        elif re.search(r"^(?:sources|suggest sources|recommend (?:a )?(?:book|resource)|"
                       r"where can i read more|مصادر|اقترح مصادر)\b", step):
            action = "sources"
        elif ratio and row["exercise"]:
            self._save(row)
            return header + ("Updated the target language share.\n\n", "حفظت نسبة اللغة اللي بتتعلّمها.\n\n")[ar] + row["exercise"]
        elif row["exercise"]:
            if request.action in {"start", "resume"} or step in ("next lesson", "الدرس التالي"):
                return header + ("Practice first\n\n", "جرّب الأول\n\n")[ar] + row["exercise"] + "\n\n" + GUIDE[ar]
            if step in ("skip exercise", "تخطى التمرين"):
                row.update(exercise="", key="")
            elif text.endswith(("?", "؟")) and not re.match(r"^(?:answer|إجابتي)\s*:", step):
                action = "clarify"
            else:
                action = "grade"

        source = excerpts(docs, row["topic"] + " " + row["goal"])
        if (docs or row["material"]) and not source and action == "lesson":
            return header + ("Attach readable course material to continue this lesson.",
                             "ارفق المادة المقروءة عشان نكمّل الدرس.")[ar]
        context = {k: row[k] for k in ("topic", "goal", "level", "minutes", "target_percent",
                                       "plan", "completed", "adjustment")}
        specs = {
            "lesson": ('Return JSON with plan (3–6 short items), lesson (worked example and prerequisites), '
                       'exercise (one practice question), key (expected answer for later grading), and citations '
                       '(source ID array). The app keeps the key private until grading. Place the answer only in key. '
                       'Use at least one ID if source material is supplied.'),
            "grade": 'Return JSON with correct (boolean) and feedback (explain the mistake or why the answer works).',
            "hint": 'Return JSON with message (one hint without the solution).',
            "clarify": 'Return JSON with message (answer their question without giving the exercise solution).',
            "review": 'Return JSON with message (brief review and one oral recall prompt).',
            "sources": 'Return JSON with message (reputable books or institutions to look for, without invented links).',
        }
        if action in ("grade", "hint", "clarify"):
            context["exercise"] = row["exercise"]
        if action == "grade":
            context["expected_answer"] = row["key"]
        prompt = [{"role": "system", "content": RULES},
                  {"role": "system", "content": f"Teaching language is {language}. {specs[action]}"}]
        if defaults[0]:
            prompt.append({"role": "system", "content": defaults[0]})
        if source and action in ("lesson", "clarify", "hint", "review"):
            material = "\n\n".join(f"{ref} ({label})\n{body}" for ref, (label, body) in source.items())
            prompt.append({"role": "user", "content": outside_text.frame(material, "selected course material")})
        request_text = "" if request.action in {"start", "resume"} else text
        prompt.append({"role": "user", "content": json.dumps({"state": context, "request": request_text[:2000]},
                                                               ensure_ascii=False)})
        def usable(r):
            if action == "lesson":
                cites = r.get("citations")
                return bool(_model_text(r.get("lesson"), 2800) and _model_text(r.get("exercise"), 420)
                            and _safe(r.get("key"), 420) and (row["plan"] or isinstance(r.get("plan"), list))
                            and (not source or isinstance(cites, list) and any(c in source for c in cites
                                                                               if isinstance(c, str))))
            if action == "grade":
                return bool(_model_text(r.get("feedback"), 1600)) and type(r.get("correct")) is bool
            return bool(_model_text(r.get("message"), 1800))

        # One more try when the JSON comes back incomplete: the 20-job benchmark (19 Dec) showed
        # "I couldn't prepare that step" on a plain first lesson with both shosho and shosho-v2.
        result = {}
        for _attempt in range(2):
            result = llm.rescue_json(ask(prompt, _schema(action, source))[:18000])
            result = result if isinstance(result, dict) else {}
            if cancelled():
                return ""
            if usable(result):
                break
        if action == "lesson":
            lesson = _model_text(result.get("lesson"), 2800)
            exercise = _model_text(result.get("exercise"), 420)
            key = _safe(result.get("key"), 420)
            plan = [_safe(item, 130) for item in result.get("plan", [])[:6]] if isinstance(result.get("plan"), list) else []
            cites = result.get("citations")
            refs = list(dict.fromkeys(ref for ref in cites if isinstance(ref, str) and ref in source)) if isinstance(cites, list) else []
            if not (lesson and exercise and key and (row["plan"] or any(plan))) or (source and not refs):
                return header + RETRY[ar]
            first = not row["plan"]
            row.update(plan=row["plan"] or list(filter(None, plan)), exercise=exercise, key=key,
                       material=bool(source) or row["material"])
            self._save(row)
            outline = (("Learning plan\n", "خطة التعلّم\n")[ar] + "\n".join(f"- {p}" for p in row["plan"]) +
                       "\n\n") if first else ""
            if row.get("placement"):
                outline += ("This first question is a placement check: your answer sets your level.\n\n",
                            "السؤال الأول ده لتحديد مستواك: إجابتك هتحدد المستوى.\n\n")[ar]
            cited = "\n\n" + ("Sources", "المصادر")[ar] + "\n" + "\n".join(f"- {source[ref][0]}" for ref in refs) if refs else ""
            return header + outline + lesson + "\n\n" + ("Practice", "تدريب")[ar] + "\n\n" + exercise + cited + "\n\n" + GUIDE[ar]
        if action == "grade":
            feedback = _model_text(result.get("feedback"), 1600)
            if not feedback or type(result.get("correct")) is not bool:
                return header + RETRY[ar]
            level = LEVELS.index(row["level"])
            if not result["correct"] and self.quiz is not None and self.quiz.add(
                    row["exercise"], row["key"], source="teacher:" + row["topic"], topic=row["topic"]):
                feedback += ("\n\nAdded this question to your review deck.", "\n\nضفت السؤال ده لكروت المراجعة.")[ar]
            row.update(exercise="", key="", completed=row["completed"] + 1,
                       level=LEVELS[max(0, min(2, level + (1 if result["correct"] else -1)))])
            if row.pop("placement", False):
                feedback += "\n\n" + PLACED[ar].format(level=row["level"])
            self._save(row)
            return header + feedback + "\n\n" + GUIDE[ar]
        return header + (_model_text(result.get("message"), 1800) or RETRY[ar])


def _schema(action, source):
    string = {"type": "string"}
    if action == "lesson":
        references = {"type": "string", "enum": list(source)} if source else string
        fields = {"plan": {"type": "array", "minItems": 3, "maxItems": 6, "items": string},
                  "lesson": string, "exercise": string, "key": string,
                  "citations": {"type": "array", "minItems": int(bool(source)), "items": references}}
    elif action == "grade":
        fields = {"correct": {"type": "boolean"}, "feedback": string}
    else:
        fields = {"message": string}
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def ask_model(messages, schema, base, model, ctx, cancelled):
    parts = []
    with closing(llm.chat_stream(base, model, messages, ctx=ctx, timeout=120, schema=schema)) as stream:
        for kind, value in stream:
            if cancelled():
                break
            if kind == "error":
                raise RuntimeError(value)
            if kind == "text":
                parts.append(value)
    return "".join(parts)


def _model_text(value, limit):
    if not isinstance(value, str) or secretscan.find(value, lessons=True) or outside_text.has_instruction(value):
        return ""
    return outside_text.DELIMITER.sub("", value).strip()[:limit]
