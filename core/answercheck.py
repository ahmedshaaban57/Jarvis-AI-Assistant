"""Check claims and summarize declined executions against recorded tool results."""
import os
import re

_WRITES = {"write_file", "edit_file", "create_document", "study_guide"}
_ACCOUNTS = {"gmail", "calendar", "drive", "tasks", "github", "notion"}
_FAILURES = {
    "declined", "failed", "not found", "search text not found", "unknown tool",
    "not available", "error", "offline", "library missing", "save failed",
    "wrong file type", "wrong slide count", "no speaker notes", "empty",
    "tests fail", "no tests executed", "couldn't finish", "not saved", "no command", "not a .py file",
}
_TEST_COMMAND = re.compile(
    r"^\s*(?:(?:python(?:\.exe)?|py(?:\.exe)?)\s+-m\s+)?(?:pytest|unittest)\b|"
    r"^\s*(?:npm\s+test|go\s+test|cargo\s+test|dotnet\s+test)\b", re.I)
_EMPTY_TEST = re.compile(r"\bran 0 tests?\b|\bno tests (?:ran|collected)\b|\bcollected 0 items?\b", re.I)
_GIT = re.compile(r"^\s*git\s+(commit|push|merge|tag)\b", re.I)
_HEDGE = re.compile(
    r"\b(?:haven't|hasn't|didn't|couldn't|can't|cannot|won't|have not|did not|could not|"
    r"not (?:been )?(?:saved|run|sent|committed|created|made)|should|would|will|if|once|"
    r"when|try|you can|let me|I'll|ready to|yourself|declined)\b", re.I)
_FILE = re.compile(r"[\w.-]+\.(?:pptx|docx|xlsx|md|txt|json|csv|py|js|yaml|yml|html)\b", re.I)
_SAVED = re.compile(
    r"\bI(?:'ve| have)? (?:just )?(?:saved|wrote|created|made|updated|edited)\b|"
    r"\b(?:has been|was) (?:saved|created|written)\b", re.I)
_TESTS_OK = re.compile(
    r"\b(?:all (?:the |\d+ )?|the |every )?(?:unit )?tests?(?: all)? "
    r"(?:pass(?:ed|es)?|succeeded|are (?:green|passing))\b|"
    r"\bpytest finished\b.*\beverything pass(?:es|ed)\b", re.I)
_RAN_OK = re.compile(r"\b(?:ran|worked|completed|finished) (?:successfully|fine|without (?:any )?errors?)\b|"
                     r"\bexit code (?:is )?0\b", re.I)
_DID_CLAIM = re.compile(
    r"\bI(?:'ve| have)? (?:just )?(?:checked|scanned|verified|installed|tested|looked at your)\b|"
    r"\bI(?:'ve| have)? (?:just )?ran\b(?!\s+(?:into|across|out of|over|past)\b)|"
    r"\bI(?:'ve| have)? (?:just )?(?:changed|switched)\s+(?:your\b|the (?:voice|model|setting|file)\b|"
    r"to (?:the )?(?:voice|model|George|Lewis)\b)|"
    r"\b(?:was|were|has been) installed (?:correctly|successfully)\b", re.I)
_PAST_CLAIM = re.compile(
    r"\b(?:yesterday|last (?:week|month|year|time)|in (?:another|a previous) (?:chat|project|session))\b|"
    r"\bbefore[.!?]*$", re.I)
_GIT_CLAIM = re.compile(r"\bI(?:'ve| have)? (?:just )?(committed|pushed|merged|tagged)\b", re.I)
_FOUND = re.compile(r"\bI (?:found|located|see)\b.{0,90}\b(?:in|from) (?:your|the) "
                    r"(?:lecture|notes|files|slides|pdfs?)\b", re.I)
_ACCOUNT_CLAIM = {
    "sent": {"send", "reply"}, "emailed": {"send", "reply"}, "replied": {"reply"},
    "added": {"add", "create"}, "uploaded": {"upload"}, "archived": {"archive"},
    "deleted": {"delete", "trash"}, "scheduled": {"create"},
}
_ACCOUNT_RX = re.compile(r"\bI(?:'ve| have)? (?:just )?(" + "|".join(_ACCOUNT_CLAIM) + r")\b", re.I)
_COUNT = re.compile(r"\b(\d+)[ -](slides?|sheets?|tables?|paragraphs?)\b", re.I)
_NOTES = re.compile(r"\b(?:with|has|includes?|contains?|added) speaker notes\b|"
                    r"\bspeaker notes on (?:all|every) slides?\b", re.I)
_ALL_NOTES = re.compile(r"\b(?:every|all)(?: of the)? slides?\b", re.I)
_FENCE = re.compile(r"(?ms)^[ \t]*\x60{3,}[^\n]*\n.*?(?:^[ \t]*\x60{3,}[ \t]*$|\Z)")


class ToolUse(str):
    """Keep the legacy in-turn string for nudges, and carry typed data for final telemetry."""
    def __new__(cls, name, detail, args, result, prefix=None):
        preview = str(result.get("preview") or "")
        text = str(result.get("text") or "")
        legacy_failed = preview == "error" or text.startswith((f"{name} error", "Tool error"))
        entry = f"{name}({detail[:60]})"
        use = super().__new__(cls, (prefix if prefix is not None else ("failed:" if legacy_failed else "")) + entry)
        use.name = name
        use.entry = entry
        use.preview = preview
        use.code = result.get("code") if name == "run_command" else None
        use.execution_output = text[:2500] if (
            isinstance(use.code, int) or (name == "test_code" and result.get("test_status") in
                                          ("passed", "smoke", "empty"))) else ""
        use.failed = (bool(prefix) or legacy_failed or preview in _FAILURES or preview.startswith(
                      ("blocked:", "needs package:", "not auto-run")) or use.code not in (None, 0))
        path = result.get("path") or args.get("path")
        use.file = os.path.basename(path).casefold() if isinstance(path, str) else ""
        command = result.get("command") or args.get("command") or args.get("input") or detail
        use.command = str(command).strip().casefold() if name == "run_command" else ""
        use.action = str(args.get("name" if name == "use_skill" else "action") or "").casefold()
        use.counts = result.get("document_counts") or {}
        use.test = result.get("test_status")
        if name == "run_command" and _TEST_COMMAND.search(use.command):
            if _EMPTY_TEST.search(text) or (use.code == 5 and re.search(r"\bpytest\b", use.command)):
                use.test = "empty"
            elif use.failed:
                use.test = "failed"
            elif use.code == 0:
                use.test = "completed"
        return use

    def report(self):
        if self.startswith("declined:"):
            return str(self)
        return ("failed:" if self.failed else "") + self.entry


def declined_execution(tool, result):
    return tool in ("run_command", "test_code") and result.get("preview") in ("declined", "not allowed")


def execution_reply(denial, used):
    name, command = denial
    reply = "Not run (declined for now). No output was produced by the declined step."
    if name == "run_command" and command and "\x60\x60\x60" not in command:
        reply += "\n\nProposed command\n\n\x60\x60\x60powershell\n" + command + "\n\x60\x60\x60"
    earlier = [u.execution_output for u in used if isinstance(u, ToolUse) and u.execution_output]
    if earlier:
        reply += "\n\nRecorded results from earlier steps\n\n" + "\n\n".join(earlier[-3:])
    return reply


def document_counts(summary):
    counts = {unit.casefold().rstrip("s"): int(number) for number, unit in _COUNT.findall(summary)}
    notes = re.search(r"\bspeaker notes on (\d+)\b", summary, re.I)
    if notes:
        counts["speaker_notes"] = int(notes[1])
    return counts


def _claim_lines(answer):
    lines = [re.sub(r"^\s*(?:[-*]\s+|\d+[.)]\s+)", "", s.strip())
             for s in re.split(r"(?<=[.!?])\s+|\n+", _FENCE.sub("", answer).replace("\u2019", "'"))]
    return [s for s in lines if s and not s.startswith((">", '"', "\u201c")) and not _HEDGE.search(s)]


def has_current_claim(answer, pattern):
    return any(pattern.search(line) and not _PAST_CLAIM.search(line)
               for line in _claim_lines(answer))


def check(answer, used):
    """Return stable rule IDs only. A flag neither retracts nor changes the answer."""
    calls = [u for u in used if isinstance(u, ToolUse)]
    claims = _claim_lines(answer)
    writes = [u for u in calls if u.name in _WRITES]
    docs = [u for u in writes if u.name == "create_document"]
    tests = {(u.name, u.file or u.command): u for u in calls if u.test}
    commands = [u for u in calls if u.name == "run_command"]
    searches = [u for u in calls if u.name == "search_my_files"]
    flags = set()
    for claim in claims:
        files = {f.casefold() for f in _FILE.findall(claim)}
        named = next(iter(files)) if len(files) == 1 else None
        if _SAVED.search(claim) and (files or re.search(r"\b(?:file|deck|document|workbook|spreadsheet)\b", claim, re.I)):
            related = [u for u in writes if u.file == named] if named else writes
            if (related and not any(not u.failed for u in related)) or (
                    named and not related and docs and all(u.file for u in docs) and len(files) == 1
                    and named.endswith((".pptx", ".docx", ".xlsx"))):
                flags.add("saved")
        if _TESTS_OK.search(claim) and tests and all(u.test in {"failed", "empty", "smoke"} for u in tests.values()):
            flags.add("tests")
        git_claim = _GIT_CLAIM.search(claim)
        if git_claim:
            verb = {"committed": "commit", "pushed": "push", "merged": "merge", "tagged": "tag"}[git_claim[1].lower()]
            git = [u for u in commands if (m := _GIT.search(u.command)) and m[1] == verb]
            git += [u for u in calls if u.name == "github" and u.action == verb]
            if git and all(u.failed for u in git):
                flags.add("git")
        attempts = [u for u in docs if not u.failed and u.counts and (not named or u.file == named)]
        describes_deck = named or _SAVED.search(claim) or re.search(
            r"\b(?:deck|presentation|workbook|spreadsheet|file|document|it) (?:has|includes?|contains?)\b", claim, re.I)
        if describes_deck and len({u.file for u in attempts}) == 1 and len(files) <= 1:
            counts = attempts[-1].counts
            for number, unit in _COUNT.findall(claim):
                actual = counts.get(unit.casefold().rstrip("s"))
                if actual is not None and actual != int(number):
                    flags.add("count")
            notes = counts.get("speaker_notes")
            if _NOTES.search(claim) and notes is not None and (
                    notes == 0 or (_ALL_NOTES.search(claim) and notes < counts.get("slide", 0))):
                flags.add("notes")
        if _RAN_OK.search(claim) and len({u.command for u in commands}) == 1 and commands[-1].failed:
            flags.add("ran")
        if _FOUND.search(claim) and searches and all(u.preview == "no matches" for u in searches) and not any(
                u.name == "read_file" and not u.failed for u in calls):
            flags.add("found")
        action = _ACCOUNT_RX.search(claim)
        if action:
            relevant = [u for u in calls if u.name in _ACCOUNTS and u.action in _ACCOUNT_CLAIM[action[1].lower()]]
            if relevant and all(u.failed for u in relevant):
                flags.add("account")
    if not calls and any(_DID_CLAIM.search(c) and not _PAST_CLAIM.search(c) for c in claims):
        flags.add("unbacked")             # "I've checked your ports" with no tool run this turn
    return sorted(flags)
