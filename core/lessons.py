"""Store short, local task lessons in the existing editable notebook."""
import re

from . import secretscan


KINDS = {
    "powershell": r"powershell|cmdlet|get-childitem|terminal|shell|ويندوز|باورشيل",
    "web": r"https?://|web|page|browser|link|صفحة|رابط",
    "coding": r"\.(?:py|js|ts|rs|go)\b|code|script|tests?|pytest|debug|كود",
    "study": r"lecture|study|flashcard|quiz|محاضرة|مذاكرة",
    "office": r"\.(?:docx|xlsx|pptx)\b|excel|powerpoint|spreadsheet",
    "files": r"file|folder|report|\.(?:md|txt|log|csv)\b|ملف|مجلد|تقرير",
}
TOOLS = {"run_command": "powershell", "test_code": "coding", "read_webpage": "web",
         "web_search": "web", "research": "web", "edit_file": "coding",
         "create_document": "office", "study_guide": "study"}
FAILURES = {
    "not found": "Confirm the exact file or folder name with a directory listing before reading again.",
    "error": "Check the actual tool error and choose a different approach before retrying.",
    "failed": "Check the actual tool error and choose a different approach before retrying.",
    "tests fail": "Read the failing test output and repair the implementation before rerunning.",
    "no tests executed": "Confirm that tests actually ran before reporting success.",
    "couldn't finish": "Report the last check as incomplete until a new run succeeds.",
}
CORRECTION = re.compile(r"^\s*(?:correction|next time|for next time|تصحيح|المرة الجاية)\s*[:,،]?\s+(.+?)\s*$", re.I)


def kind(text):
    text = re.sub(r"\b(?:reference|confirmation|tracking|course|status) code\b", "reference", text, flags=re.I)
    return next((key for key, pattern in KINDS.items() if re.search(pattern, text, re.I)), "general")


def add(memory, category, text):
    if memory is None or secretscan.find(text) or memory.check(text, strict=True):
        return ""
    text = " ".join(text.split())
    if not text or len(text) > 220:
        return ""
    return memory.apply("add", "lessons", f"[{category}] {text}")


def correction(memory, text, previous=""):
    match = CORRECTION.fullmatch(text)
    if not match:
        return None
    category = kind(match[1])
    if category == "general":
        category = kind(previous)
    result = add(memory, category, match[1])
    if result.startswith("Saved"):
        return "Saved that correction under " + category + " lessons."
    if result.startswith("Already"):
        return "That correction is already in my lessons."
    return "I couldn’t save that correction. Use a short instruction without sensitive details."


def relevant(memory, question):
    if memory is None:
        return []
    category = kind(question)
    terms = set(re.findall(r"\w{4,}", question.casefold()))
    items = []
    for text in memory.entries("lessons"):
        match = re.match(r"^\[([a-z]+)\] (.+)$", text)
        label, advice = match.groups() if match else (kind(text), text)
        if label != category or secretscan.find(advice) or memory.check(advice, strict=True):
            continue
        overlap = terms.intersection(re.findall(r"\w{4,}", advice.casefold()))
        items.append((len(overlap), len(items), advice))
    return [advice for _, _, advice in sorted(items, reverse=True)[:3]]


def from_failure(memory, question, tool, preview, code=None):
    advice = FAILURES.get(preview)
    if tool == "run_command" and isinstance(code, int) and code != 0:
        advice = "Read the command’s exit code and error before retrying or reporting success."
    if advice:
        add(memory, TOOLS.get(tool, kind(question)), advice)


def from_claim(memory, question):
    add(memory, kind(question), "Check successful tool results before claiming that an action happened.")


def preferred_file(question, items):
    """Resolve a direct read request using an explicit, matching user correction."""
    if not re.match(r"\s*(?:please\s+)?(?:read|اقرا|اقرالي)\s+", question, re.I):
        return None
    if re.search(r"\.[a-z]{1,6}\b|don't|without|except|متقرا|من غير", question, re.I):
        return None
    for item in items:
        match = re.fullmatch(r"For ([\w -]+?) lookups?, read ([\w-]+\.(?:txt|md|log|csv|pdf|docx|xlsx|pptx)) first\.?",
                             item, re.I)
        if match and len(match[1].split()) >= 2 and re.search(
                r"\b" + re.escape(match[1]) + r"\b", question, re.I):
            return match[2]
    return None
