"""/onenote - reads your OneNote notebooks through the OneNote desktop app on this laptop (read-only).

Jarvis never changes a notebook: it only asks OneNote for the list of notebooks, sections and pages
(GetHierarchy) and for the text of one page (GetPageContent). `/onenote save <section>` copies a
section's text into the Jarvis workspace (OneNote folder) so Knowledge can search it.
Only notebooks that are open in the OneNote desktop app can be read. Nothing goes online."""
import os
import re
import xml.etree.ElementTree as ET

COMMAND = "onenote"
DESCRIPTION = "Read your OneNote notebooks: list them, find a page, read it, or save a section for Knowledge"
USAGE = "/onenote   |   /onenote find word   |   /onenote read page title   |   /onenote save section name"

PREAMBLE = ("$ErrorActionPreference = 'Stop'; [Console]::OutputEncoding = [Text.Encoding]::UTF8; "
            "$on = New-Object -ComObject OneNote.Application; [string]$x = ''; ")
HIERARCHY = PREAMBLE + "$on.GetHierarchy('', 4, [ref]$x); $x"          # 4 = down to pages
PAGE = PREAMBLE + "$on.GetPageContent('{id}', [ref]$x, 0); $x"
SAFE_ID = re.compile(r"^[A-Za-z0-9{}\-]{10,200}$")
NOT_OPEN = ("OneNote has no notebooks open on this laptop, so there is nothing to read. Open the OneNote desktop "
            "app, sign in, and open your notebooks once (File > Open); then ask again.")
NO_APP = ("I couldn't reach the OneNote desktop app. Jarvis reads OneNote only through that app (Microsoft 365 "
          "or OneNote 2016-2024), not OneNote for the web.")
MAX_PAGES_SAVED = 300


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_hierarchy(xml_text):
    """[{'notebook', 'section', 'title', 'id', 'time'}] for every page, from GetHierarchy's XML."""
    start = xml_text.find("<")
    root = ET.fromstring(xml_text[start:]) if start >= 0 else None
    pages = []

    def walk(node, notebook="", groups=()):
        for child in node:
            kind = _local(child.tag)
            name = child.get("name", "")
            if kind == "Notebook":
                walk(child, child.get("nickname") or name, ())
            elif kind == "SectionGroup":
                if child.get("isRecycleBin") != "true":
                    walk(child, notebook, groups + (name,))
            elif kind == "Section":
                if child.get("isInRecycleBin") == "true":
                    continue
                section = " / ".join(groups + (name,))
                for page in child:
                    if _local(page.tag) == "Page" and page.get("isInRecycleBin") != "true":
                        pages.append({"notebook": notebook, "section": section, "title": page.get("name", ""),
                                      "id": page.get("ID", ""), "time": page.get("lastModifiedTime", "")})
                if not any(_local(p.tag) == "Page" for p in child):
                    pages.append({"notebook": notebook, "section": section, "title": None, "id": "", "time": ""})
    if root is not None:
        walk(root)
    return pages


def page_text(xml_text):
    """Plain text of one page from GetPageContent's XML: titles, outlines, tables (cells joined with |)."""
    start = xml_text.find("<")
    root = ET.fromstring(xml_text[start:])
    lines = []

    def clean(text):
        text = re.sub(r"<[^>]+>", "", text or "")
        return text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").strip()

    def all_text(node):
        return " ".join(t for t in (clean(x.text) for x in node.iter() if _local(x.tag) == "T") if t)

    def walk(node, depth=0):
        for child in node:
            kind = _local(child.tag)
            if kind == "Table":
                for row in child:
                    if _local(row.tag) == "Row":
                        cells = [all_text(c) for c in row if _local(c.tag) == "Cell"]
                        if any(cells):
                            lines.append(" | ".join(cells))
            elif kind == "OE":
                own = " ".join(t for t in (clean(x.text) for x in child if _local(x.tag) == "T") if t)
                if own:
                    lines.append(("  " * max(depth - 1, 0)) + ("- " if depth else "") + own)
                walk(child, depth + 1)
            elif kind in ("Title", "Outline", "OEChildren"):
                walk(child, depth if kind != "Title" else 0)
    walk(root)
    return "\n".join(lines)


def _hierarchy(ctx):
    code, out = ctx.run(HIERARCHY, timeout=60)
    if code != 0 or "<" not in out:
        return None
    try:
        return parse_hierarchy(out)
    except ET.ParseError:
        return None


def _read(ctx, page):
    if not SAFE_ID.match(page.get("id") or ""):
        return None
    code, out = ctx.run(PAGE.format(id=page["id"]), timeout=60)
    if code != 0 or "<" not in out:
        return None
    try:
        return page_text(out)
    except ET.ParseError:
        return None


def overview(pages):
    books = {}
    for p in pages:
        books.setdefault(p["notebook"], {}).setdefault(p["section"], 0)
        if p["title"] is not None:
            books[p["notebook"]][p["section"]] += 1
    lines = [f"OneNote has {len(books)} notebook{'s' if len(books) != 1 else ''} open:", ""]
    for book, sections in books.items():
        lines.append(f"**{book}**")
        lines += [f"- {s}: {n} page{'s' if n != 1 else ''}" for s, n in sections.items()]
    lines += ["", "Try `/onenote find word`, `/onenote read page title` or `/onenote save section name`."]
    return "\n".join(lines)


def _match(pages, words, key):
    words = words.lower().strip()
    exact = [p for p in pages if p[key] and p[key].lower() == words]
    return exact or [p for p in pages if p[key] and words in p[key].lower()]


def run(arg, ctx):
    if os.name != "nt":
        return {"show": "OneNote reading works on Windows only."}
    pages = _hierarchy(ctx)
    if pages is None:
        return {"show": NO_APP}
    if not pages:
        return {"show": NOT_OPEN}
    arg = (arg or "").strip()
    cmd, _, rest = arg.partition(" ")
    cmd, rest = cmd.lower(), rest.strip()
    real = [p for p in pages if p["title"] is not None]
    if not arg:
        return {"show": overview(pages)}
    if cmd == "find" and rest:
        hits = _match(real, rest, "title") or _match(real, rest, "section")
        if not hits:
            return {"show": f"No page or section title has \"{rest}\" in it. Page text isn't searched here: "
                            "save the section with `/onenote save` and ask Knowledge."}
        rows = [f"- {p['title'] or '(untitled)'}  ({p['notebook']} > {p['section']})" for p in hits[:30]]
        more = f"\n\n{len(hits) - 30} more not shown." if len(hits) > 30 else ""
        return {"show": f"{len(hits)} page{'s' if len(hits) != 1 else ''} found:\n\n" + "\n".join(rows) + more}
    if cmd == "read" and rest:
        hits = _match(real, rest, "title")
        if not hits:
            return {"show": f"I couldn't find a page called \"{rest}\". `/onenote find {rest}` lists close matches."}
        if len(hits) > 1 and hits[0]["title"].lower() != rest.lower():
            names = "\n".join(f"- {p['title']} ({p['section']})" for p in hits[:10])
            return {"show": f"More than one page matches \"{rest}\":\n\n{names}\n\nUse the full title."}
        text = _read(ctx, hits[0])
        if text is None:
            return {"show": "OneNote didn't give me that page's text."}
        p = hits[0]
        return {"show": f"**{p['title']}** ({p['notebook']} > {p['section']})\n\n" + (text or "(the page is empty)")}
    if cmd == "save" and rest:
        chosen = _match(real, rest, "section")
        sections = sorted({(p["notebook"], p["section"]) for p in chosen})
        if not sections:
            return {"show": f"No section called \"{rest}\". `/onenote` lists the sections."}
        exact = [s for s in sections if s[1].lower() == rest.lower()]
        sections = exact or sections
        if len(sections) > 1:
            names = "\n".join(f"- {b} > {s}" for b, s in sections[:10])
            return {"show": f"More than one section matches \"{rest}\":\n\n{names}\n\nUse the full name."}
        book, section = sections[0]
        todo = [p for p in chosen if (p["notebook"], p["section"]) == (book, section)][:MAX_PAGES_SAVED]
        folder = os.path.join(ctx.workspace, "OneNote")
        os.makedirs(folder, exist_ok=True)
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", f"{book} - {section}").strip(" .-")[:120] or "section"
        path = os.path.join(folder, name + ".md")
        got, missing = [], 0
        for p in todo:
            text = _read(ctx, p)
            if text is None:
                missing += 1
                continue
            got.append(f"## {p['title'] or '(untitled)'}\n\n{text}\n")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# {book} > {section}\n\nCopied from OneNote by Jarvis (read-only). Save again after you "
                    f"change the notes.\n\n" + "\n".join(got))
        note = f" {missing} page{'s' if missing != 1 else ''} couldn't be read." if missing else ""
        return {"show": f"Saved {len(got)} page{'s' if len(got) != 1 else ''} of {book} > {section} to "
                        f"`{path}`.{note} Add the OneNote folder in Knowledge (or press Re-index) to search it."}
    return {"show": "Usage: " + USAGE}
