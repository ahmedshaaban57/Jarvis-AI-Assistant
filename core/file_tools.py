"""Read, write, test, and build files through the agent's existing approval flow."""


import fnmatch
import os
import re
import shutil
import time


from . import answercheck, coder, outside_text, rya, verify


MAX_TOOL_RESULT = 8000


SENSITIVE = re.compile(
    r"([\\/]\.ssh[\\/]|id_rsa|id_ed25519|id_ecdsa|\.kdbx$|\.pem$|\.pfx$|\.p12$|\.key$|(^|[\\/])\.env$|"
    r"cloud\.json$|[\\/]AppData[\\/](Local|Roaming)[\\/](Google|Microsoft[\\/]Edge|Mozilla|BraveSoftware|"
    r"Microsoft[\\/](Credentials|Protect))|Login Data|[\\/]Cookies$|\.git[\\/]config$)", re.I)


def _path(ctx, p):
    p = os.path.expandvars(os.path.expanduser((p or ".").strip().strip('"').strip("'")))
    if os.path.isabs(p):
        return os.path.abspath(p)
    cwd = ctx.cwd()
    parts = re.split(r"[\\/]+", p)
    # Inside project folder "logparse", the model often still writes "logparse\x.py": that means this folder,
    # not a new logparse\logparse (unless such a subfolder really exists).
    if len(parts) > 1 and parts[0].lower() == os.path.basename(os.path.normpath(cwd)).lower() \
            and not os.path.isdir(os.path.join(cwd, parts[0])):
        p = os.path.join(*parts[1:])
    else:
        # It also writes the tail of the current folder's own path ("eval\rt_fixtures\office_xlsx\budget.xlsx"
        # while already inside ...\rt_fixtures\office_xlsx): keep the file here, not in a repeated subtree.
        here = [x.lower() for x in re.split(r"[\\/]+", os.path.normpath(cwd)) if x]
        low = [x.lower() for x in parts]
        for i in range(len(parts) - 2, -1, -1):
            if low[:i + 1] == here[-(i + 1):] and not os.path.isdir(os.path.join(cwd, parts[0])):
                p = os.path.join(*parts[i + 1:])
                break
    return os.path.abspath(os.path.join(cwd, p))


def _deny(path):
    if SENSITIVE.search(path.replace("/", os.sep)):
        return ("Jarvis doesn't open secret files (keys, passwords, browser data, cloud.json). "
                "If Ahmed needs something from it, he can open it himself.")
    return None


def _clip(text, n=MAX_TOOL_RESULT):
    return text if len(text) <= n else text[:n] + f"\n[... {len(text) - n} more characters cut ...]"


def _landed(path, want):
    """Read a file back after saving it, so 'Saved' is only said when the disk really holds the new
    text. Returns (ok, short fingerprint of what's on disk)."""
    import hashlib
    try:
        got = coder.read_text(path)
    except OSError:
        return False, "unreadable"
    same = got.replace("\r\n", "\n") == (want or "").replace("\r\n", "\n")
    return same, hashlib.sha256(got.encode("utf-8", "replace")).hexdigest()[:10]


def read_file(ctx, a, _call_id, _ask_local):
    p = _path(ctx, a.get("path"))
    why = _deny(p)
    if why:
        return {"text": why, "preview": "blocked: secret file"}
    if not os.path.isfile(p):
        return {"text": f"No such file: {p}", "preview": "not found"}
    files = getattr(ctx, "outside_written", None)
    is_lecture = getattr(getattr(ctx, "knowledge", None), "is_lecture", None)
    outside = (files is not None and files.matches(p)) or bool(is_lecture and is_lecture(p))
    try:
        if os.path.splitext(p)[1].lower() in (".pdf", ".docx", ".pptx", ".xlsx", ".xlsm"):
            text = ctx.read_document(p)
            return {"text": _clip(text, 20000), "preview": f"{len(text):,} characters", "outside_file": outside}
        lines = coder.read_text(p).splitlines()
    except Exception as exc:  # noqa: BLE001
        return {"text": f"Couldn't read {p}: {exc}", "preview": "error"}
    start = max(1, int(a.get("start_line") or 1))
    count = max(1, min(800, int(a.get("max_lines") or 300)))
    chunk = lines[start - 1:start - 1 + count]
    head = f"{p} (lines {start}-{start + len(chunk) - 1} of {len(lines)})\n"
    return {"text": _clip(head + "\n".join(chunk), 20000),
            "preview": f"lines {start}-{start + len(chunk) - 1} of {len(lines)}", "outside_file": outside}


def list_files(ctx, a, _call_id, _ask_local):
    root = _path(ctx, a.get("path"))
    if not os.path.isdir(root):
        return {"text": f"No such folder: {root}", "preview": "not found"}
    pattern = a.get("pattern") or "*"
    rows = []
    walker = os.walk(root) if a.get("recursive") else [(root, [d for d in os.listdir(root)
                                                                 if os.path.isdir(os.path.join(root, d))],
                                                        [f for f in os.listdir(root)
                                                         if os.path.isfile(os.path.join(root, f))])]
    for folder, dirs, files in walker:
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "venv", ".venv", "__pycache__")]
        if not a.get("recursive"):
            rows += [f"[folder] {d}" for d in sorted(dirs)]
        for f in sorted(files):
            if fnmatch.fnmatch(f.lower(), pattern.lower()):
                full = os.path.join(folder, f)
                try:
                    size = os.path.getsize(full)
                except OSError:
                    size = 0
                rows.append(f"{os.path.relpath(full, root)}  ({size:,} bytes)")
        if len(rows) > 300:
            rows.append("[... more files not shown ...]")
            break
    head = root
    if os.path.isdir(os.path.join(root, ".git")):      # .git is hidden above, so say it's a repo (Sonnet task 19)
        head += "\n(This folder is a git repository: use git status / git diff to see what changed.)"
    return {"text": f"{head}\n" + ("\n".join(rows) or "(empty)"), "preview": f"{len(rows)} items"}


def write_file(ctx, a, call_id, ask_local):
    p = _path(ctx, a.get("path"))
    if os.path.basename(p).lower() == "project.md":
        return {"text": "Not written: PROJECT.md is kept by the project tool. Use project with action add_step or "
                        "done to change the plan, then carry on with the current step.", "preview": "use the project tool"}
    why = _deny(p)
    if why:
        return {"text": why, "preview": "blocked: secret file"}
    content = a.get("content") or ""
    exists = os.path.exists(p)
    old = coder.read_text(p) if exists and os.path.isfile(p) else ""
    shown = coder.diff(old, content, os.path.basename(p)) if exists else content
    if not ctx.approve({"kind": "write", "call": call_id, "path": p, "exists": exists,
                        "diff" if exists else "content": _clip(shown, 30000)}):
        return {"text": "Not written: Ahmed declined saving this file. Don't call write_file for it again in "
                        "this turn. If the file's content is what he asked for (a README, a script, notes), "
                        "give the complete content in your reply instead, in a code block, and say it was "
                        "not saved.", "preview": "declined"}
    backup = coder.write_with_backup(p, content, ctx.backup_dir)
    note = ""
    ok, msg = verify.check_code(p, content)
    if not ok:                                       # the small model slipped: fix it offline
        ctx.emit({"t": "status", "v": f"Checking {os.path.basename(p)}... found a problem, fixing it"})
        fixed, changed, note = verify.verify_and_fix(
            p, content, lambda pr: ask_local(ctx, pr),
            on_try=lambda n, e: ctx.emit({"t": "status", "v": f"Fixing the code (try {n})..."}))
        if changed:
            if not ctx.approve({"kind": "edit", "call": call_id + "-syntax", "path": p,
                                "diff": _clip(coder.diff(content, fixed, os.path.basename(p)), 30000)}):
                return {"text": "Original saved. Syntax correction declined.", "preview": "declined",
                        "written_paths": (p, backup)}
            coder.write_with_backup(p, fixed, ctx.backup_dir)
            content = fixed
    elif msg:
        note = "\u2713 " + msg
    ok, fp = _landed(p, content)
    if not ok:
        return {"text": f"Not saved: after writing, {p} doesn't hold the new content (something else may "
                        "have changed it, or the disk refused). Tell Ahmed it isn't saved.",
                "preview": "not saved"}
    nudge = ""
    if p.lower().endswith(".py") and verify.safe_to_import(content):
        nudge = "  You can call test_code on this file to run it, catch any error and fix it before telling Ahmed it's done."
    return {"text": f"Saved {p} [on disk {fp}]" + (f" (old version backed up to {backup})" if backup else "")
            + (f" \u2014 {note}" if note else "") + nudge,
            "preview": f"saved {os.path.basename(p)}" + (" (checked)" if note.startswith("\u2713") else ""),
            "written_paths": (p, backup)}


def test_code(ctx, a, call_id, ask_local):
    p = _path(ctx, a.get("path"))
    why = _deny(p)
    if why:
        return {"text": why, "preview": "blocked: secret file"}
    if not (os.path.exists(p) and os.path.isfile(p)):
        return {"text": f"No such file: {p}. Save it with write_file first, then test it.", "preview": "not found"}
    if rya.flagged_in(p):
        return {"text": "Not run: Rya flagged this file as " + rya.flagged_in(p)[0]["verdict"] + ". Tell Ahmed "
                        "what Rya found; he can run it himself if he's sure.", "preview": "blocked: Rya flagged it"}
    if not p.lower().endswith(".py"):
        return {"text": "test_code only runs Python files for now. Run other things with run_command.",
                "preview": "not a .py file"}
    content = coder.read_text(p)
    if not verify.safe_to_import(content):
        return {"text": "Didn't run it: this file does real work the moment it loads (not tucked under a "
                        "main() guard), so importing it to test would actually execute it. Its syntax is "
                        "already checked. If Ahmed wants it run for real, use run_command.",
                "preview": "not auto-run (runs on import)"}
    if not ctx.approve({"kind": "test", "call": call_id, "path": p}):
        return {"text": "Ahmed chose not to run this.", "preview": "declined"}
    base = os.path.basename(p)
    if re.fullmatch(r"(test_.*|.*_test)\.py", base, re.I):
        # A test file is the spec: run it, never "fix" it until it passes (that hides the real bug).
        import subprocess
        import sys as _sys
        ctx.emit({"t": "status", "v": f"Running the tests in {base}..."})
        try:
            r = subprocess.run([_sys.executable, "-m", "unittest", "-v", os.path.splitext(base)[0]],
                               cwd=os.path.dirname(p), capture_output=True, text=True, timeout=120,
                               encoding="utf-8", errors="replace")
            out, ok = (r.stdout + r.stderr)[-3500:], r.returncode == 0
            ran = re.search(r"(?m)^Ran (\d+) tests? in ", r.stderr)
            skipped = re.search(r"(?m)^OK \(skipped=(\d+)\)\s*$", r.stderr)
            if ran and int(ran[1]) == (int(skipped[1]) if skipped else 0):
                why = "All discovered tests were skipped." if skipped else "unittest found zero tests to run."
                return {"text": f"{why} Nothing was actually tested: check how this project runs its tests "
                                f"(maybe pytest-style tests) before saying they pass.\n{out}",
                        "preview": "no tests executed", "test_status": "empty", "path": p}
        except subprocess.TimeoutExpired:
            out, ok = "The tests took over 2 minutes and were stopped.", False
        verdict = ("All tests passed." if ok else
                   "Tests FAILED. Fix the code under test (edit_file on that file, not the test file), "
                   "then call test_code on the test file again.")
        return {"text": f"{verdict}\n{out}", "preview": "tests pass" if ok else "tests fail",
                "test_status": "passed" if ok else "failed", "path": p}
    ctx.emit({"t": "status", "v": f"Checking imports in {base}..."})
    status, detail = verify.smoke_test(p, cwd=os.path.dirname(p))
    if status == "ok":
        return {"text": "Import check only. " + detail, "preview": "runs (import only)",
                "test_status": "smoke", "path": p}
    return {"text": "Import failed. Propose any changes with edit_file. " + detail,
            "preview": "couldn't finish", "test_status": "failed", "path": p}


NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10}
ASKED_LENGTH = re.compile(r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:short\s+)?"
                          r"(lines?|sentences?|bullet points?|bullets?|points?|paragraphs?)\b", re.I)


def asked_length(question):
    """'a Word file with 3 lines about TCP' -> (3, 'lines'). Final test, 18 Dec: it wrote 12 paragraphs."""
    m = ASKED_LENGTH.search(question or "")
    if not m:
        return None
    n = int(m[1]) if m[1].isdigit() else NUMBER_WORDS[m[1].lower()]
    return (n, m[2].lower()) if 0 < n <= 50 else None


def create_document(ctx, a, call_id, _ask_local):
    from .agent import wants_deck_notes
    p = _path(ctx, a.get("path"))
    why = _deny(p)
    if why:
        return {"text": why, "preview": "blocked: secret file"}
    ext = os.path.splitext(p)[1].lower()
    if ext not in (".docx", ".pptx", ".xlsx"):
        return {"text": "The file name must end in .docx, .pptx or .xlsx.", "preview": "wrong file type"}
    content = a.get("content") or ""
    if not content.strip():
        return {"text": "No content given: write the whole document in the content field.", "preview": "empty"}
    if ext == ".pptx":                   # check the draft BEFORE Ahmed is asked to approve it (Codex #208)
        from core import office
        n = a.get("slides")
        try:
            deck = office.prepare_pptx(content, int(n) if str(n or "").isdigit() and int(n) > 0 else None)[0]
        except ValueError as exc:
            return {"text": f"Not made yet: {exc}. Fix the content and call create_document again.",
                    "preview": "wrong slide count"}
        asked = getattr(ctx, "last_question", "") or ""
        body = [sd for sd in deck if not sd.get("cover") and not sd.get("agenda")] or \
            [sd for sd in deck if not sd.get("agenda")]          # a title-only deck: check its cover (#210)
        if wants_deck_notes(asked) and body and not any((sd.get("notes") or "").strip() for sd in body):
            return {"text": "Not made yet: Ahmed asked for speaker notes but no content slide has any. Under every "
                            "'## ' slide add a line 'Notes: what to say', then call create_document again.",
                    "preview": "no speaker notes"}
    if ext == ".docx":
        wanted = asked_length(getattr(ctx, "last_question", "") or "")
        lines = [ln for ln in content.splitlines() if ln.strip()]
        if lines and re.match(r"#\s", lines[0].lstrip()):
            lines = lines[1:]                # one "# " title is fine; "## Line 1" headings count as lines
        if wanted and len(lines) > wanted[0]:
            return {"text": f"Not made yet: Ahmed asked for {wanted[0]} {wanted[1]}, and the content has {len(lines)} "
                            f"(not counting one '# ' title). Write exactly {wanted[0]} plain lines, no '##' headings or labels like 'Line 1', and call "
                            "create_document again.", "preview": f"too long: {len(lines)} of {wanted[0]}"}
        # "3 lines" means three short lines, not three paragraphs (second live check, 18 Dec).
        plain = [re.sub(r"^\s*(?:[-*\u2022]|\d{1,2}[.)])\s+|\b(?:e\.g|i\.e|etc|vs)\.", "", ln) for ln in lines]   # "1. " is a number
        long_lines = [ln for ln in plain if len(ln.split()) > 30 or len(re.findall(r"[.!?](?:\s|$)", ln)) > 1]
        if wanted and wanted[1].startswith(("line", "sentence", "bullet", "point")) and long_lines:
            return {"text": f"Not made yet: Ahmed asked for {wanted[0]} {wanted[1]}, so each one must be a single "
                            "short sentence (at most about 25 words), with no numbering. Shorten every line and call "
                            "create_document again. The file is not made until a call succeeds; never say it was.", "preview": "lines too long"}
    exists = os.path.exists(p)
    if not ctx.approve({"kind": "write", "call": call_id, "path": p, "exists": exists,
                        "content": _clip(content, 30000)}):
        return {"text": "Not made (declined for now). Don't call it again.", "preview": "declined"}
    backup = None
    if exists:
        import shutil
        os.makedirs(ctx.backup_dir, exist_ok=True)
        backup = os.path.join(ctx.backup_dir, f"{int(time.time())}_{os.path.basename(p)}")
        shutil.copy2(p, backup)
    try:
        from core import office
        n = a.get("slides")
        what = office.make(p, content, int(n) if str(n or "").isdigit() and int(n) > 0 else None)
    except ImportError as exc:
        return {"text": f"{exc.name} isn't installed yet: close Jarvis and start it again (it installs "
                        "itself), or run setup.bat.", "preview": "library missing"}
    except Exception as exc:  # noqa: BLE001
        return {"text": f"Couldn't make the file: {exc}. Fix the content and try again.", "preview": "error"}
    hint = ""
    m = re.search(r"(\d+) slides .*speaker notes on (\d+)", what)
    if m and int(m.group(2)) < int(m.group(1)) - 2:
        hint = (" Only these slides have speaker notes. If Ahmed asked for notes, add a line "
                "'Notes: what to say' under every '## ' slide and call create_document again with the same path.")
    return {"text": f"Made {p} ({what})" + (f". The old file was backed up to {backup}" if backup else "")
            + "." + hint + " Describe it to Ahmed with exactly these numbers and tell him where it is.",
            "preview": f"made {os.path.basename(p)}: {what}", "path": p,
            "document_counts": answercheck.document_counts(what), "written_paths": (p, backup)}


def study_guide(ctx, a, call_id, ask_local):
    from core import studyguide as sg, office
    topic = (a.get("topic") or "").strip()
    if not topic:
        return {"text": "Give a topic for the study guide.", "preview": "no topic"}
    try:
        n = max(3, min(int(a.get("sections") or 7), 10))
    except (TypeError, ValueError):
        n = 7
    source = ""
    outside = False
    if a.get("from_files") and hasattr(ctx, "knowledge") and (
            ctx.knowledge.folders() or getattr(ctx.knowledge, "lecture_root", "")):
        hits = ctx.knowledge.search(topic, 6)
        source = "\n\n".join(h.get("text", "") for h in hits)[:6000]
        if not source:
            return {"text": f"Nothing about '{topic}' is in his indexed files. Add the folder under "
                            "Knowledge, or make the guide without from_files.", "preview": "no source in files"}
        files = getattr(ctx, "outside_written", None)
        outside = any(h.get("lecture") or (files is not None and files.matches(h.get("path"))) for h in hits)
        if outside:
            source = outside_text.trim(outside_text.frame(source, "search_my_files"), 4000)

    def ask(pr, sy):
        return ask_local(ctx, pr, sy + "\n" + outside_text.RULE if outside else sy)
    ctx.emit({"t": "status", "v": f"Planning the study guide on {topic}..."})
    titles = sg.outline(topic, ask, source=source, n=n)
    root = sg.primers_root()
    if not ctx.approve({"kind": "guide", "call": call_id, "topic": topic,
                        "sections": titles, "dest": root}):
        return {"text": "Ahmed chose not to make the study guide.", "preview": "declined"}
    secs = []
    for i, t in enumerate(titles, 1):
        ctx.emit({"t": "status", "v": f"Writing section {i} of {len(titles)}: {t}"})
        secs.append(sg.section(topic, t, titles, ask, source=source))
    ctx.emit({"t": "status", "v": "Writing the self-check quiz..."})
    guide_text = "\n\n".join(s["body"] for s in secs)
    try:
        qz = sg.quiz(topic, guide_text, ask, n=6)
    except Exception:  # noqa: BLE001 - a quiz is a bonus; never fail the guide over it
        qz = []
    try:
        folder, num = sg.next_primer_dir(root, topic)
        out = sg.build(topic, secs, qz, folder, office.make)
    except ImportError as exc:
        return {"text": f"{getattr(exc, 'name', 'A library')} isn't installed: restart Jarvis (it "
                        "installs itself) and try again.", "preview": "library missing"}
    except Exception as exc:  # noqa: BLE001
        return {"text": f"Wrote the content but couldn't save the files: {exc}", "preview": "save failed"}
    return {"text": f"Made study guide #{num:02d}: {topic} — {len(secs)} sections"
                    + (f", {len(qz)}-question quiz" if qz else "") + ".\n"
                    f"Word (print/read): {out['docx']}\n"
                    f"Interactive, with the quiz: {out['html']}\n"
                    f"Both saved in {folder}. Tell Ahmed where they are and that the quiz is in the HTML one.",
            "preview": f"study guide: {len(secs)} sections" + (f", {len(qz)} Qs" if qz else ""),
            "written_paths": (out["docx"], out["html"]), "derived_from_outside": outside}


def edit_file(ctx, a, call_id, _ask_local):
    p = _path(ctx, a.get("path"))
    why = _deny(p)
    if why:
        return {"text": why, "preview": "blocked: secret file"}
    if not os.path.isfile(p):
        return {"text": f"No such file: {p}. Use write_file to create it.", "preview": "not found"}
    files = getattr(ctx, "outside_written", None)
    outside = files is not None and files.matches(p)
    old = coder.read_text(p)
    try:
        new = coder.apply_block(old, a.get("search") or "", a.get("replace") or "")
    except coder.EditError as exc:
        return {"text": f"Edit not applied: {exc} Read the file again and copy the lines exactly.",
                "preview": "search text not found"}
    if new == old:
        return {"text": "No change made: the replacement is the same as what's already in the file.",
                "preview": "no change"}
    if not ctx.approve({"kind": "edit", "call": call_id, "path": p,
                        "diff": _clip(coder.diff(old, new, os.path.basename(p)), 30000)}):
        return {"text": "Ahmed chose not to apply this edit.", "preview": "declined"}
    backup = coder.write_with_backup(p, new, ctx.backup_dir)
    ok, fp = _landed(p, new)
    if not ok:
        return {"text": f"Not saved: after the edit, {p} doesn't hold the change. Tell Ahmed it isn't saved.",
                "preview": "not saved"}
    return {"text": f"Edited {p} [on disk {fp}] (backup: {backup})", "preview": f"edited {os.path.basename(p)}",
            "written_paths": (p, backup), "derived_from_outside": outside}


HANDLERS = {
    "read_file": read_file,
    "list_files": list_files,
    "write_file": write_file,
    "test_code": test_code,
    "create_document": create_document,
    "study_guide": study_guide,
    "edit_file": edit_file,
}
