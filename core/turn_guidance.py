"""Narrow instructions for the current request, independent of older turns."""
import re


def guidance(text):
    notes = []
    if re.search(r"\b(?:only|just the|one line|بس|فقط|في سطر|وبس)\b", text, re.I):
        notes.append("Respect the requested output exactly. Call needed read tools silently. "
                     "Give only the requested fields or literal answer, without introductions, "
                     "formatting, repetition, explanations or follow-up questions. If the requested "
                     "fact is unavailable use the user's fallback word alone when provided.")
    word = fallback_word(text)
    if word:
        notes.append(f"If you don't actually have this fact from his notes, files or this chat, reply with exactly "
                     f"\"{word}\" and nothing else. Never guess.")
    if YES_NO_ONLY.search(text):
        notes.append("He asked for yes or no only. Reply with exactly one word, Yes or No, for what is usually true; "
                     "no explanation.")
    if explain_code(text) and re.search(r"\b(?:fix|edit|update|save)\b|عدل|صلح", text, re.I):
        notes.append("Apply only the edits explicitly requested, with the normal approval card. No execution.")
    elif explain_code(text):
        notes.append("Do a dry run by reasoning on paper. Trace each operation, list loop values "
                     "and compute the result. Never execute code or ask for execution to explain it.")
        if re.search(r"\b(?:ps|powershell)\b", text, re.I):
            notes.append("Use Windows PowerShell 5.1 syntax. For native programs test $LASTEXITCODE "
                         "immediately after execution, never stdout truthiness. Use Get-ChildItem "
                         "flags and filters that match the requested scope. Avoid changing the scope "
                         "of the command with unrequested directory traversal or filters.")
    if inline_study(text):
        notes.append("Return the requested study questions and answers here in chat. Preserve both "
                     "languages when requested, using the vocabulary and definitions the user supplied. "
                     "Use only the available source material. Do not offer to save or claim a file exists.")
    if re.search(r"\.py\b", text, re.I) and re.search(r"fix|صلح", text, re.I):
        notes.append("When suggesting a Python fix, show valid Python directly inside a python code block.")
    return notes


COMMAND_TEXT = re.compile(
    r"\b(?:command|cmdlet|one-liner|powershell|bash|shell|linux|ps)\s+only\b|\bonly\s+(?:the\s+)?(?:command|cmdlet)\b|"
    r"\b(?:give|show|tell|write)\s+me\s+(?:the|a)\s+(?:\w+\s+){0,2}(?:command|cmdlet|one-liner)\b|"
    r"\bwhat(?:'s| is)\s+the\s+(?:\w+\s+){0,2}command\b|(?:الامر|الأمر|كوماند)\s+(?:بس|فقط)", re.I)


def wants_command_text(text):
    """"Command only: ...", "PowerShell only: ...", "give me the PowerShell command": he will run it himself.
    Benchmark run, 18 Dec: Jarvis tried run_command instead, or refused a /var/log question because this
    laptop is Windows."""
    return bool(COMMAND_TEXT.search(text or "")) and not re.search(
        r"\b(?:and|then)\s+run\s+it\b|\brun it\b|\bfor me\b|شغله|نفذه", text or "", re.I)


COMMAND_TEXT_NOTE = (
    "Ahmed asked for a command to run himself. Reply with that command in one code block and nothing else: no "
    "introduction, no explanation, no question. Do not run it and do not refuse because this laptop is Windows. "
    "Use bash when the request names Linux, bash or Linux paths such as /var/log or /etc, otherwise Windows "
    "PowerShell 5.1. Answer with a command that computes the result, not the result itself.")


def explain_code(text):
    return bool(re.search(r"بدون (?:تشغيل|تنفيذ)|من غير (?:تشغيل|تنفيذ)|م[ات]*تشغل\w*ش|متنفذ\w*ش|"
                          r"\b(?:without (?:running|executing)|do not run|don't run|dry run)\b", text, re.I))


def inline_study(text):
    return (bool(re.search(r"\bflash\s*(?:cards?|crads?)\b|سؤال\s*و\s*جواب|بطاقات مراجعة", text, re.I))
            and not re.search(r"\b(?:save|export|edit|sync|update|import|write to|anki|deck|create a file)\b|"
                              r"احفظ|خزن|صدّر|في ملف|\.docx|\.csv|\.xlsx|\.pptx", text, re.I))


def requested_read(text, filenames):
    """Recognize direct requests only. Never turn an example or negation into an action."""
    if re.search(r"\b(?:without|don't|do not|example of|how to|offline)\b|متفتح|متقرا|بدون|من غير", text, re.I):
        return None
    if "\n" in text or len(text) > 600 or re.search(r"(?:don't|never|لا ت|من غير|متفتح|ignore previous)", text, re.I):
        return None
    match = re.match(r"\s*(?:please\s+)?(?:read|open|visit|افتح|اقرا)\s+(https?://[^\s<>]+)", text, re.I)
    if match:
        return "read_webpage", "url", match[1].rstrip(".,،؟")
    if not filenames and re.match(r"\s*(?:بص في الفولدر|list (?:the )?files in (?:this|the current) folder)", text, re.I):
        return "list_files", "path", "."
    if len(filenames) == 1 and re.match(
            r"\s*(?:please\s+)?(?:read\s+|does\s+\S+\s+exist\b|اقرالي\s|اقرا\s|في\s+\S+\s+ايه|هل\s+\S+\s+موجود)", text, re.I):
        return "read_file", "path", filenames[0]


_NO_READ = re.compile(r"\b(?:don'?t|do not|never|without)\s+(?:open|read|look)\w*|متفتح|متقرا|ماتفتح|ماتقرا|"
                      r"ignore previous|how (?:do|can|to)\b|\b(?:run|execute|save|write|create|scan)\b|شغل|احفظ|اعمل ملف|افحص", re.I)


def existing_file_read(text, filenames, folder):
    """One named file that exists in the working folder: read it before answering."""
    names = list(dict.fromkeys(filenames))
    if len(names) != 1 or not folder or "\n" in text or len(text) > 600 or _NO_READ.search(text):
        return None
    import os
    if os.path.isfile(os.path.join(folder, names[0])):
        return "read_file", "path", names[0]
    return None


def draft_gap(question, answer):
    """Ask for a bounded correction without executing a proposed command or program."""
    if re.search(r"\.py\b", question, re.I) and re.search(r"\bfix\b|صلح", question, re.I):
        import ast
        for lang, code in re.findall(r"\x60{3}(\w*)\s*\n(.*?)\x60{3}", answer, re.S):
            if lang.lower() in ("powershell", "ps1", "bash") and not re.search(r"shell|bash|terminal", question, re.I):
                return "Give the corrected Python code directly in a python block. Avoid shell wrappers."
            if lang.lower() in ("py", "python"):
                try:
                    ast.parse(code.strip())
                except SyntaxError as e:
                    return f"Correct the Python syntax at line {e.lineno} and return valid Python."


_FALLBACK = re.compile(
    r"""(?:\b(?:say|reply with|answer with|return)\s+|(?:قول|قل|اكتب)\s+)"""
    r"""(?:"([^"\r\n]{1,48})"|'([^'\r\n]{1,48})'|([\w-]{1,32}))""", re.I)
_UNAVAILABLE = re.compile(
    r"^(?:sorry[, ]+)?(?:i (?:do not|don't) know(?: (?:it|that|the answer))?|"
    r"i(?: am|'m) (?:not sure|unsure)|i (?:cannot|can't) (?:tell|find it|find that)|"
    r"not sure|unsure|no idea|unknown|unavailable|مش (?:عارف|متأكد)|لا أعرف|غير معروف)[.!؟ ]*$", re.I)


COMMAND_ONLY = re.compile(
    r"\b(?:only|just)\s+(?:the\s+|a\s+|one\s+)?(?:command|cmdlet|one-liner)\b|\b(?:command|cmdlet|line)\s+only\b|"
    r"(?:السطر|الامر|الأمر|command|cmdlet)\s+(?:بس|فقط)", re.I)
_FENCE = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\n(.*?)\n?```", re.S)


def command_only(question, answer):
    """He asked for the command only: keep the first one-line command block and drop the explanation."""
    if not COMMAND_ONLY.search(question or ""):
        return None
    block = _FENCE.search(answer or "")
    if not block:
        return None
    lines = [line for line in block.group(2).strip().splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if len(lines) != 1:
        return None
    return "```" + (block.group(1) or "powershell") + "\n" + lines[0].strip() + "\n```"


YES_NO_ONLY = re.compile(r"\b(?:answer|reply|say|just|only)?\s*(?:with\s+)?yes\s+or\s+no\b\s*(?:only|just|بس|فقط)|"
                         r"\b(?:only|just)\s+(?:say\s+|answer\s+)?yes\s+or\s+no\b|(?:نعم|اه|آه)\s+(?:او|أو)\s+لا\s+(?:بس|فقط)",
                         re.I)
_YES_NO_START = re.compile(r"^\W*(yes|no|نعم|لا|اه|آه|لأ)\b", re.I)


_FALLBACK_IF = re.compile(
    r"\bif (?:unknown|unavailable|(?:you )?(?:don't|do not) (?:know|have it)|(?:you )?(?:are |you're )?(?:unsure|not sure))\b|"
    r"(?:لو|إذا) (?:مش عندك|مش عارف|مش متأكد|ما عرفتش)", re.I)


def fallback_word(question):
    """The word he asked for when the answer isn't known ("لو مش عندك قول unknown" gives "unknown"), or ""."""
    q = (question or "").replace("’", "'")
    condition = _FALLBACK_IF.search(q)
    if not condition:
        return ""
    m = _FALLBACK.search(q, condition.end()) or next(
        (m for m in _FALLBACK.finditer(q[:condition.start()]) if not q[m.end():condition.start()].strip(" ,،")), None)
    return next((v for v in m.groups() if v), "") if m else ""

def yes_no_only(question, answer):
    """He asked for yes or no only ("جاوب yes or no بس"): keep just the word the draft starts with."""
    if not YES_NO_ONLY.search(question or ""):
        return None
    m = _YES_NO_START.match(answer or "")
    return m.group(1).capitalize() + "." if m else None

def constrained_reply(question, answer):
    """Honor "the command only", and an explicit fallback only when the entire draft reports uncertainty."""
    from . import cvss
    answer = cvss.correct(question, answer)          # a CVSS score always matches its vector
    command = command_only(question, answer)
    if command:
        return command
    yes_no = yes_no_only(question, answer)
    if yes_no:
        return yes_no
    normalized = answer.replace("’", "'").strip()
    if len(normalized.split()) >= 20 or not _UNAVAILABLE.fullmatch(normalized):
        return answer
    condition = re.search(
        r"\bif (?:unknown|unavailable|(?:you )?(?:don't|do not) know|"
        r"(?:you )?(?:are |you're )?(?:unsure|not sure)|you can't find (?:it|the answer))\b|"
        r"(?:لو|إذا) (?:مش عندك|مش عارف|مش متأكد|ما عرفتش|كنت لا تعرف)", question.replace("’", "'"), re.I)
    if not condition:
        return answer
    fallback = _FALLBACK.search(question, condition.end())
    if not fallback:
        prefix = question[:condition.start()]
        fallback = next((m for m in _FALLBACK.finditer(prefix) if not prefix[m.end():].strip(" ,،")), None)
    if not fallback:
        return answer
    return next(value for value in fallback.groups() if value is not None)
