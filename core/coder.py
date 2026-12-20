"""
Editing your code files safely: Jarvis proposes changes, you see a diff, you press Apply.

The edit format is aider's SEARCH/REPLACE blocks (Aider-AI/aider, Apache-2.0). Instead of
rewriting a whole file (where small models drop lines), the model writes only the part to
change and what it becomes. This module's matching and applying code is written new for Jarvis:
exact match first, then a match that forgives indentation and trailing-space differences.
Every applied edit keeps a backup copy, so you can undo.
"""

import difflib
import os
import re
import shutil
import time

EDIT_PROMPT = """You are editing a file for Ahmed. Reply with SEARCH/REPLACE blocks only, then one short
sentence saying what you changed. Each block looks exactly like this:

{name}
<<<<<<< SEARCH
lines copied exactly from the current file
=======
the new lines that replace them
>>>>>>> REPLACE

Rules:
- The SEARCH part must be copied character for character from the file, including indentation.
- Keep each SEARCH part short: just the lines that change plus one or two lines around them.
- Use several blocks for changes in different places. Don't repeat unchanged code.
- To add code, SEARCH for the line before where it goes and REPLACE with that line plus the new code.
- To create a new file, use an empty SEARCH part.

The file {name}:
```
{content}
```

Change to make: {instruction}"""

BLOCK = re.compile(
    r"^(?:```[\w-]*\n)?(?:(?P<path>[^\n<>=`]+?)\s*\n)?(?:```[\w-]*\n)?<{5,9} SEARCH[^\n]*\n"
    r"(?P<search>.*?)^={5,9}[ \t]*\n(?P<replace>.*?)^>{5,9} REPLACE[^\n]*$",
    re.M | re.S)


class EditError(Exception):
    pass


def parse_blocks(text):
    blocks = []
    for m in BLOCK.finditer(text):
        path = (m.group("path") or "").strip().strip("`*").strip() or None
        if path and (len(path) > 200 or " " in path.strip() and not os.path.splitext(path)[1]):
            path = None
        blocks.append({"path": path, "search": m.group("search"), "replace": m.group("replace")})
    return blocks


def _lines(text):
    return text.splitlines(keepends=True)


def _norm(line):
    return line.rstrip()


def apply_block(content, search, replace):
    """Returns the new content, or raises EditError explaining what didn't match."""
    if not search.strip():
        if not content.strip():
            return replace
        return content.rstrip("\n") + "\n" + replace
    if search in content:
        if content.count(search) > 1:
            raise EditError("The SEARCH text appears more than once; include more lines around it.")
        return content.replace(search, replace, 1)

    lines, find = _lines(content), _lines(search)
    while find and not find[-1].strip():
        find.pop()
    while find and not find[0].strip():
        find.pop(0)
    rep = _lines(replace)
    n = len(find)
    if n == 0:
        raise EditError("Empty SEARCH part.")

    # 1) same text, different trailing spaces or line endings
    hits = [i for i in range(len(lines) - n + 1)
            if [_norm(x) for x in lines[i:i + n]] == [_norm(x) for x in find]]
    # 2) same text, different indentation everywhere (re-indent the replacement to match)
    shift = ""
    if not hits:
        def strip_all(seq):
            return [x.strip() for x in seq]
        hits = [i for i in range(len(lines) - n + 1) if strip_all(lines[i:i + n]) == strip_all(find)]
        if hits:
            first_real = next((x for x in find if x.strip()), "")
            have = lines[hits[0] + find.index(first_real)] if first_real else ""
            want_indent = have[:len(have) - len(have.lstrip())]
            got_indent = first_real[:len(first_real) - len(first_real.lstrip())]
            if len(want_indent) >= len(got_indent):
                shift = want_indent[:len(want_indent) - len(got_indent)]
                rep = [(shift + x) if x.strip() else x for x in rep]
            else:
                cut = len(got_indent) - len(want_indent)
                rep = [x[cut:] if x[:cut].strip() == "" else x.lstrip() for x in rep]
    if len(hits) > 1:
        raise EditError("The SEARCH text matches more than one place; include more lines around it.")
    if not hits:
        best = difflib.get_close_matches(_norm(find[0]), [_norm(x) for x in lines], n=1, cutoff=0.5)
        hint = f" The closest line in the file is: {best[0].strip()!r}" if best else ""
        raise EditError("The SEARCH text isn't in the file." + hint)
    i = hits[0]
    if rep and not rep[-1].endswith("\n") and i + n < len(lines):
        rep[-1] += "\n"
    # Windows files use CRLF; the model writes LF. Keep the file's own line endings, not a mix.
    if sum(x.endswith("\r\n") for x in lines) > len(lines) // 2:
        rep = [x[:-1] + "\r\n" if x.endswith("\n") and not x.endswith("\r\n") else x for x in rep]
    return "".join(lines[:i] + rep + lines[i + n:])


def apply_all(content, blocks):
    """Applies every block. Returns (new_content, failures)."""
    failures = []
    for b in blocks:
        try:
            content = apply_block(content, b["search"], b["replace"])
        except EditError as exc:
            failures.append({"search": b["search"][:300], "error": str(exc)})
    return content, failures


def diff(old, new, name):
    return "".join(difflib.unified_diff(_lines(old), _lines(new), f"a/{name}", f"b/{name}", n=2))


def _encoding(raw):
    """The file's encoding. UTF-16 only with its BOM: without one, almost any even-length
    Arabic (cp1256) file "decodes" as UTF-16 into Chinese-looking garbage."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    for enc in ("utf-8", "cp1256"):
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    enc = _encoding(raw)
    if enc != "utf-16" and b"\x00" in raw[:4096]:
        raise EditError("That's a binary file, not code.")
    return raw.decode(enc)


def write_with_backup(path, content, backup_dir):
    """Writes the file. If it existed, a copy goes to backup_dir first. Returns the backup path."""
    backup, enc = None, "utf-8"
    if os.path.exists(path):
        os.makedirs(backup_dir, exist_ok=True)
        stem = f"{time.strftime('%Y%m%d-%H%M%S')}_{os.path.basename(path)}"
        backup, k = os.path.join(backup_dir, stem), 1
        while os.path.exists(backup):          # two edits in one second must not overwrite the first backup
            k += 1
            backup = os.path.join(backup_dir, f"{k}_{stem}")
        shutil.copy2(path, backup)
        with open(path, "rb") as f:
            old = _encoding(f.read())
        try:                                   # keep the file's own encoding (BOM, UTF-16, Arabic code page)
            content.encode(old)
            enc = old
        except (UnicodeEncodeError, LookupError):
            pass
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding=enc, newline="") as f:
        f.write(content)
    return backup
