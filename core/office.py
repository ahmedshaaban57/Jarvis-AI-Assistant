"""
Word, PowerPoint and Excel: read them (so Jarvis can explain them) and make them (so Jarvis can
build a report, a deck or a sheet for Ahmed). Fully offline.

Reading turns each file into plain text Jarvis understands: slides keep their titles, bullets,
tables and speaker notes ([page N] = slide N, so Teach mode explains them slide by slide); sheets
keep their columns, values and formulas.

Making works from simple Markdown the model writes (headings, bullets, tables), which this module
turns into a real .docx, .pptx or .xlsx. Libraries: python-docx, python-pptx, openpyxl (MIT/BSD).
"""

import os
import re

MAX_ROWS = 200            # rows of each sheet shown to the model
MAX_COLS = 30


# =========================================================================================
# reading
# =========================================================================================
def read_pptx(path):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    prs = Presentation(path)
    slides = []

    def shape_lines(shape, skip):
        out = []
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            for s in shape.shapes:
                out += shape_lines(s, skip)
            return out
        if shape is skip:
            return out
        if getattr(shape, "has_table", False) and shape.has_table:
            for row in shape.table.rows:
                out.append("| " + " | ".join(c.text.strip().replace("\n", " ") for c in row.cells) + " |")
            return out
        if getattr(shape, "has_chart", False) and shape.has_chart:
            ch = shape.chart
            title = ch.chart_title.text_frame.text if ch.has_title else ""
            try:
                cats = list(ch.plots[0].categories)
                series = [f"{s.name}: " + ", ".join(str(v) for v in s.values) for s in ch.plots[0].series]
                out.append(f"[chart{': ' + title if title else ''}] categories {cats}; " + "; ".join(series))
            except Exception:  # noqa: BLE001
                out.append(f"[chart{': ' + title if title else ''}]")
            return out
        if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
            for p in shape.text_frame.paragraphs:
                t = "".join(r.text for r in p.runs).strip().lstrip("\u2022\u25aa\u25cf\u2013 ").strip()
                if t and not (t.isdigit() and len(t) <= 3):      # skip slide numbers
                    out.append("  " * p.level + "- " + t)
        elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            out.append("[picture]")
        return out

    for i, slide in enumerate(prs.slides, 1):
        title_shape = slide.shapes.title
        title = title_shape.text_frame.text.strip() if title_shape is not None and title_shape.has_text_frame else ""
        lines = [title] if title else []
        for shape in slide.shapes:
            lines += shape_lines(shape, title_shape)
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ""
            if notes:
                lines.append("Speaker notes: " + notes)
        slides.append(f"[page {i}]\n" + "\n".join(lines))
    return "\n\n".join(slides)


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).replace("\n", " ").replace("|", "/")


def read_xlsx(path, max_rows=MAX_ROWS):
    import openpyxl

    formulas = openpyxl.load_workbook(path, data_only=False, read_only=True)
    values = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out = []
    try:
        for ws in formulas.worksheets:
            wv = values[ws.title]
            rows_f = list(ws.iter_rows(values_only=True))
            rows_v = list(wv.iter_rows(values_only=True))
            rows_f = [r for r in rows_f if any(c not in (None, "") for c in r)]
            rows_v = [r for r in rows_v if any(c not in (None, "") for c in r)] or rows_f
            if not rows_f:
                out.append(f"## Sheet: {ws.title}\n(empty)")
                continue
            width = min(MAX_COLS, max(len(r) for r in rows_f))
            lines = [f"## Sheet: {ws.title} ({len(rows_f)} rows, {width} columns)"]
            for n, (rf, rv) in enumerate(zip(rows_f[:max_rows], rows_v[:max_rows])):
                cells = []
                for j in range(width):
                    f = rf[j] if j < len(rf) else None
                    v = rv[j] if j < len(rv) else None
                    if isinstance(f, str) and f.startswith("="):
                        cells.append(f"{f} → {_cell(v)}" if v not in (None, "") else f)
                    else:
                        cells.append(_cell(f))
                lines.append("| " + " | ".join(cells) + " |")
                if n == 0:
                    lines.append("|" + "---|" * width)
            if len(rows_f) > max_rows:
                lines.append(f"(... {len(rows_f) - max_rows} more rows not shown)")
            out.append("\n".join(lines))
    finally:
        formulas.close()
        values.close()
    return "\n\n".join(out)


def read_docx(path):
    """Word with its structure: headings become #, lists become -, tables stay tables."""
    import docx

    d = docx.Document(path)
    out = []
    body = d.element.body
    paras = {p._p: p for p in d.paragraphs}
    tables = {t._tbl: t for t in d.tables}
    for el in body.iterchildren():
        if el in paras:
            p = paras[el]
            t = p.text.strip()
            if not t:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            m = re.match(r"heading (\d)", style)
            if m:
                out.append("#" * min(6, int(m.group(1))) + " " + t)
            elif style == "title":
                out.append("# " + t)
            elif "list" in style:
                out.append("- " + t)
            else:
                out.append(t)
        elif el in tables:
            for i, row in enumerate(tables[el].rows):
                out.append("| " + " | ".join(c.text.strip().replace("\n", " ") for c in row.cells) + " |")
                if i == 0:
                    out.append("|" + "---|" * len(row.cells))
    return "\n\n".join(out)


OLD_FORMATS = {".doc": ".docx", ".ppt": ".pptx", ".xls": ".xlsx"}


def read_office(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in OLD_FORMATS:
        raise RuntimeError(f"That's the old {ext} format. Open it in Office and use Save As "
                           f"{OLD_FORMATS[ext]}, then send that.")
    if ext == ".pptx":
        return read_pptx(path)
    if ext in (".xlsx", ".xlsm"):
        return read_xlsx(path)
    if ext == ".docx":
        return read_docx(path)
    raise RuntimeError(f"Not an Office file: {ext}")


OFFICE_EXT = {".docx", ".pptx", ".xlsx", ".xlsm"}


# =========================================================================================
# making
# =========================================================================================
INLINE = re.compile(r"(\[[^\]]+\]\(https?://[^)\s]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)")
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")

# One palette for all three kinds of file: deep navy, a clear blue accent, warm callouts.
C_NAVY, C_ACCENT, C_INK, C_MUTED = "1F2A44", "2563EB", "1F2937", "6B7280"
C_LINE, C_BAND, C_HEAD_BG = "D6DCE5", "F3F6FA", "1F2A44"
CALLOUTS = {"tip": ("E8F1FF", "2563EB", "Tip"), "note": ("EEF2F7", "64748B", "Note"),
            "info": ("E8F1FF", "2563EB", "Info"), "important": ("FFF4E5", "D97706", "Important"),
            "warning": ("FDECEC", "DC2626", "Warning"), "caution": ("FDECEC", "DC2626", "Caution"),
            "example": ("EEF7EE", "16A34A", "Example"), "key point": ("FFF4E5", "D97706", "Key point")}
CALLOUT = re.compile(r"^\**(tip|note|info|important|warning|caution|example|key point)\**\s*[:.\-]\**\s*(.*)$", re.I)


def _rgb(hexs):
    from docx.shared import RGBColor
    return RGBColor.from_string(hexs)


def _hyperlink(par, text, url):
    """A real, clickable link in Word."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    rid = par.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                             is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), C_ACCENT)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rpr.append(color)
    rpr.append(u)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    h.append(r)
    par._p.append(h)


def _runs(par, text, size=None, color=None, bold=None):
    """Adds text to a Word paragraph, turning **bold**, *italic*, `code` and [links](url) into formatting."""
    from docx.shared import Pt
    for piece in INLINE.split(text or ""):
        if not piece:
            continue
        m = LINK.fullmatch(piece)
        if m:
            _hyperlink(par, m.group(1), m.group(2))
            continue
        if piece.startswith("**") and piece.endswith("**") and len(piece) > 4:
            r = par.add_run(piece[2:-2])
            r.bold = True
        elif piece.startswith("`") and piece.endswith("`") and len(piece) > 2:
            r = par.add_run(piece[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt((size or 11) - 1)
            _shade_run(r, "EEF1F5")
        elif piece.startswith("*") and piece.endswith("*") and len(piece) > 2:
            r = par.add_run(piece[1:-1])
            r.italic = True
        else:
            r = par.add_run(piece)
        if size and not r.font.size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = _rgb(color)
        if bold is not None and not r.bold:
            r.bold = bold


def _shade_run(run, fill):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    run._r.get_or_add_rPr().append(shd)


def _shade_par(par, fill, left=None, size=24):
    """A coloured box behind a paragraph, with an optional strong left edge (callouts, code)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    ppr = par._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    if left:
        bdr = OxmlElement("w:pBdr")
        side = OxmlElement("w:left")
        side.set(qn("w:val"), "single")
        side.set(qn("w:sz"), str(size))
        side.set(qn("w:space"), "8")
        side.set(qn("w:color"), left)
        bdr.append(side)
        ppr.append(bdr)
    ppr.append(shd)


def _rule(par, color=C_LINE, size=6, where="bottom"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    ppr = par._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    side = OxmlElement(f"w:{where}")
    side.set(qn("w:val"), "single")
    side.set(qn("w:sz"), str(size))
    side.set(qn("w:space"), "4")
    side.set(qn("w:color"), color)
    bdr.append(side)
    ppr.append(bdr)


def _field(par, code, size=9, color=C_MUTED):
    """A Word field (PAGE, NUMPAGES) so page numbers stay right."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    for kind, text in (("begin", None), ("instr", code), ("separate", None), ("text", "1"), ("end", None)):
        r = par.add_run()
        r.font.size = Pt(size)
        r.font.color.rgb = _rgb(color)
        if kind == "instr":
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = f" {text} "
            r._r.append(el)
        elif kind == "text":
            r.text = text
        else:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
            r._r.append(el)


def _cell_fill(cell, fill):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def _table_borders(table, color=C_LINE):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblpr.append(borders)
    mar = OxmlElement("w:tblCellMar")
    for side, w in (("top", 60), ("bottom", 60), ("left", 100), ("right", 100)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(w))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblpr.append(mar)


def _repeat_header(row):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    trpr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trpr.append(el)


NUMERIC = re.compile(r"^[-+]?[$€£]?\s?\d[\d,.]*\s?(%|EGP|USD|GB|MB|KB|ms|s|h|x)?$", re.I)


def _table_rows(lines):
    rows = []
    for ln in lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    return rows


def _blocks(md):
    """Splits Markdown into blocks: (kind, data). kinds: h1..h6, bullet, number, check, table, code, quote,
    rule, para."""
    lines = (md or "").replace("\r\n", "\n").split("\n")
    i, out = 0, []
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            out.append(("code", "\n".join(code)))
            i += 1
            continue
        if s.startswith("|"):
            tbl = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            out.append(("table", _table_rows(tbl)))
            continue
        m = re.match(r"(#{1,6})\s+(.*)", s)
        if m:
            out.append((f"h{len(m.group(1))}", m.group(2).strip().strip("#").strip()))
        elif re.match(r"[-*+]\s+\[[ xX]\]\s+", s):
            level = (len(ln) - len(ln.lstrip(" "))) // 2
            done = s[3:4].lower() == "x"
            out.append(("check", (min(level, 4), done, re.sub(r"^[-*+]\s+\[[ xX]\]\s+", "", s))))
        elif re.match(r"[-*+•]\s+", s):
            level = (len(ln) - len(ln.lstrip(" "))) // 2
            out.append(("bullet", (min(level, 4), re.sub(r"^[-*+•]\s+", "", s))))
        elif re.match(r"\d+[.)]\s+", s):
            level = (len(ln) - len(ln.lstrip(" "))) // 2
            out.append(("number", (min(level, 4), re.sub(r"^\d+[.)]\s+", "", s))))
        elif s.startswith(">"):
            quote = [s.lstrip("> ").strip()]
            while i + 1 < len(lines) and lines[i + 1].strip().startswith(">"):
                i += 1
                quote.append(lines[i].strip().lstrip("> ").strip())
            out.append(("quote", " ".join(q for q in quote if q)))
        elif re.fullmatch(r"-{3,}|\*{3,}|_{3,}", s):
            out.append(("rule", ""))
        else:
            out.append(("para", s))
        i += 1
    return out


def _col_widths(rows, total_twips):
    """Columns as wide as their content needs (within limits), adding up to the page width."""
    cols = max(len(r) for r in rows)
    need = []
    for c in range(cols):
        longest = max((len(LINK.sub(r"\1", r[c]).replace("**", "")) if c < len(r) else 0) for r in rows)
        need.append(min(max(longest, 6), 45))
    total = sum(need) or 1
    return [int(total_twips * n / total) for n in need]


def make_docx(md, path, title_hint=""):
    import datetime as _dt

    import docx
    from docx.enum.section import WD_SECTION
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.shared import Cm, Pt, Twips

    blocks = _blocks(md)
    d = docx.Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)            # A4
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)
    text_width = sec.page_width - sec.left_margin - sec.right_margin

    normal = d.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)
    normal.font.color.rgb = _rgb(C_INK)
    pf = normal.paragraph_format
    pf.space_after, pf.line_spacing_rule, pf.line_spacing = Pt(6), WD_LINE_SPACING.MULTIPLE, 1.15
    for level, size, color, before in ((1, 18, C_NAVY, 18), (2, 14, C_ACCENT, 14), (3, 12, C_INK, 10), (4, 11, C_INK, 8)):
        st = d.styles[f"Heading {level}"]
        st.font.name, st.font.size, st.font.bold = "Calibri", Pt(size), True
        st.font.color.rgb = _rgb(color)
        st.font.italic = False
        st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(before), Pt(4)
        st.paragraph_format.keep_with_next = True
        rpr = st.element.get_or_add_rPr()
        for el in rpr.findall("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts"):
            for k in list(el.attrib):
                if "Theme" in k:
                    del el.attrib[k]                 # use Calibri, not the theme's heading font
    for name in ("List Bullet", "List Bullet 2", "List Bullet 3", "List Number", "List Number 2", "List Number 3"):
        try:
            d.styles[name].paragraph_format.space_after = Pt(3)
        except KeyError:
            pass

    # ---- cover: the first "# Title" and the line under it
    title, subtitle = "", ""
    if blocks and blocks[0][0] == "h1":
        title = blocks.pop(0)[1]
        if blocks and blocks[0][0] == "para" and len(blocks[0][1]) < 220:
            subtitle = blocks.pop(0)[1]
    title = title or title_hint
    if title:
        p = d.add_paragraph()
        p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(4)
        _runs(p, title.replace("**", ""), 26, C_NAVY, True)
        if subtitle:
            p = d.add_paragraph()
            p.paragraph_format.space_after = Pt(4)
            _runs(p, subtitle, 13, C_MUTED)
        p = d.add_paragraph()
        _runs(p, _dt.date.today().strftime("%d %B %Y").lstrip("0"), 10, C_MUTED)
        p.paragraph_format.space_after = Pt(14)
        _rule(p, C_ACCENT, 18)

    # ---- contents, for a longer document
    h2 = [data for kind, data in blocks if kind == "h2"]
    if len(h2) >= 4:
        p = d.add_paragraph()
        _runs(p, "Contents", 12, C_NAVY, True)
        p.paragraph_format.space_after = Pt(2)
        for n, h in enumerate(h2, 1):
            p = d.add_paragraph()
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.left_indent = Cm(0.3)
            _runs(p, f"{n}.  " + LINK.sub(r"\1", h).replace("**", ""), 10.5, C_INK)
        d.add_paragraph().paragraph_format.space_after = Pt(4)

    prev = None
    for kind, data in blocks:
        if kind.startswith("h"):
            level = min(int(kind[1]), 4)
            if kind == "h1":
                level = 1
            hp = d.add_heading(level=level)
            hp.add_run(LINK.sub(r"\1", data).replace("**", ""))
            if level == 1:
                _rule(hp, C_LINE, 6)
        elif kind in ("bullet", "number"):
            level, text = data
            base = "List Bullet" if kind == "bullet" else "List Number"
            style = base if level == 0 else f"{base} {min(level + 1, 3)}"
            _runs(d.add_paragraph(style=style), text)
        elif kind == "check":
            level, done, text = data
            p = d.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6 + 0.6 * level)
            p.paragraph_format.first_line_indent = Cm(-0.6)
            p.paragraph_format.space_after = Pt(3)
            _runs(p, ("☑  " if done else "☐  "), 12, C_ACCENT)
            _runs(p, text)
        elif kind == "table" and data:
            cols = max(len(r) for r in data)
            rows = [r + [""] * (cols - len(r)) for r in data]
            t = d.add_table(rows=len(rows), cols=cols)
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            _table_borders(t)
            widths = _col_widths(rows, int(text_width / 635))      # EMU -> twips
            numeric_col = [all(NUMERIC.match(r[c].replace("**", "")) for r in rows[1:] if r[c].strip()) and
                           any(r[c].strip() for r in rows[1:]) for c in range(cols)]
            for r, row in enumerate(rows):
                for c in range(cols):
                    cell = t.cell(r, c)
                    cell.width = Twips(widths[c])
                    cell.text = ""
                    par = cell.paragraphs[0]
                    par.paragraph_format.space_after = Pt(0)
                    if r == 0:
                        _runs(par, row[c].replace("**", ""), 10.5, "FFFFFF", True)
                        _cell_fill(cell, C_HEAD_BG)
                    else:
                        _runs(par, row[c], 10.5)
                        if r % 2 == 0:
                            _cell_fill(cell, C_BAND)
                        if numeric_col[c]:
                            par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            _repeat_header(t.rows[0])
            d.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "code":
            lines = data.split("\n") or [""]
            for n, line in enumerate(lines):
                p = d.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.space_before = Pt(6) if n == 0 else Pt(0)
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.left_indent = Cm(0.2)
                _shade_par(p, "F3F4F6", "9CA3AF", 12)
                r = p.add_run(line or " ")
                r.font.name, r.font.size = "Consolas", Pt(9.5)
            d.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "quote":
            m = CALLOUT.match(data.strip())
            p = d.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.25)
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(8)
            if m:
                fill, edge, label = CALLOUTS[m.group(1).lower()]
                _shade_par(p, fill, edge, 24)
                _runs(p, label + ":  ", 11, edge, True)
                _runs(p, m.group(2))
            else:
                _shade_par(p, "F5F7FA", C_ACCENT, 18)
                _runs(p, data)
                for r in p.runs:
                    r.italic = True
        elif kind == "rule":
            p = d.add_paragraph()
            _rule(p, C_LINE, 6)
        else:
            p = d.add_paragraph()
            m = CALLOUT.match(data)
            if m and prev != "para":                       # "Tip: ..." written as a plain line
                fill, edge, label = CALLOUTS[m.group(1).lower()]
                p.paragraph_format.left_indent = Cm(0.25)
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(8)
                _shade_par(p, fill, edge, 24)
                _runs(p, label + ":  ", 11, edge, True)
                _runs(p, m.group(2))
            else:
                _runs(p, data)
        prev = kind

    # ---- header and footer: the title, and "page X of Y"
    sec.different_first_page_header_footer = True
    if title:
        hp = sec.header.paragraphs[0]
        _runs(hp, LINK.sub(r"\1", title).replace("**", ""), 9, C_MUTED)
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for footer in (sec.footer, sec.first_page_footer):
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _runs(fp, "Page ", 9, C_MUTED)
        _field(fp, "PAGE")
        _runs(fp, " of ", 9, C_MUTED)
        _field(fp, "NUMPAGES")
    d.core_properties.title = LINK.sub(r"\1", title).replace("**", "") if title else ""
    d.core_properties.author = "Jarvis for Ahmed"
    d.save(path)
    _ = WD_SECTION
    return f"{sum(1 for _ in d.paragraphs)} paragraphs, {len(d.tables)} tables"


# ---- PowerPoint --------------------------------------------------------------------------
NAVY, INK, MUTED, ACCENT = (0x1F, 0x2A, 0x44), (0x26, 0x2B, 0x33), (0x6B, 0x72, 0x80), (0x25, 0x63, 0xEB)


_NOTES = re.compile(r"(?:speaker\s+notes?|presenter\s+notes?|notes)\s*(?:[:：\-–—]\s*|$)(.*)", re.I | re.S)


def _notes_start(kind, data):
    """Speaker-notes text if this block starts the notes, else None. Models write them many ways:
    'Notes: ...', '**Notes:** ...', '*Speaker notes:* ...', '- Notes: ...', '> Notes: ...', '### Notes'."""
    if kind in ("para", "quote", "h3", "h4", "h5", "h6"):
        text = data
    elif kind == "bullet" and data[0] == 0:
        text = data[1]
    else:
        return None
    plain = re.sub(r"[*_`]", "", text).strip()
    m = _NOTES.fullmatch(plain)
    if not m or (kind.startswith("h") and m.group(1).strip()):
        return None if not m else m.group(1).strip()
    return m.group(1).strip()


def _slides(md):
    """Markdown -> [{"title", "subtitle", "items": [blocks], "notes"}]. '# ' = title slide, '## ' = slide."""
    slides, cur, in_notes = [], None, False
    for kind, data in _blocks(md):
        if kind in ("h1", "h2"):
            in_notes = False
        notes = _notes_start(kind, data) if cur is not None else None
        if notes is not None:
            cur["notes"] = (cur["notes"] + " " + notes).strip()
            in_notes = True
            continue
        if in_notes and kind in ("para", "bullet", "quote"):
            cur["notes"] += " " + (data[1] if kind == "bullet" else data)
            continue
        in_notes = False
        if kind == "h1":
            cur = {"title": data, "subtitle": "", "items": [], "notes": "", "cover": True}
            slides.append(cur)
        elif kind == "h2":
            cur = {"title": data, "subtitle": "", "items": [], "notes": "", "cover": False}
            slides.append(cur)
        elif cur is None:
            cur = {"title": "", "subtitle": "", "items": [], "notes": "", "cover": False}
            slides.append(cur)
            cur["items"].append((kind, data))
        elif kind == "para" and re.match(r"(speaker )?notes?:", data, re.I):
            cur["notes"] = re.sub(r"^(speaker )?notes?:\s*", "", data, flags=re.I)
        elif kind == "rule":
            continue
        elif cur.get("cover") and kind == "para" and not cur["subtitle"]:
            cur["subtitle"] = data
        elif cur["notes"] and kind == "para":
            cur["notes"] += " " + data
        else:
            cur["items"].append((kind, data))
    return slides


def prepare_pptx(md, slide_count=None):
    """The deck exactly as make_pptx will build it: (deck, deck_title, closing regex). Raises ValueError on a
    wrong slide count, so the agent can check a draft BEFORE asking Ahmed to approve it (Codex #208)."""
    deck = _slides(md) or [{"title": "Untitled", "subtitle": "", "items": [], "notes": "", "cover": True}]
    deck_title = next((sd["title"] for sd in deck if sd["cover"]), deck[0]["title"])
    closing = re.compile(r"^(questions\??|thank you|thanks|q ?& ?a|the end|any questions\??)$", re.I)
    content = [sd for sd in deck if not sd["cover"] and not closing.match(sd["title"].strip().strip("*"))]
    if slide_count is None and len(content) >= 5 and not any(re.match(r"(agenda|contents|outline|overview)\b", sd["title"], re.I)
                                      for sd in content[:2]):
        at = 1 if deck and deck[0]["cover"] else 0
        deck.insert(at, {"title": "Agenda", "subtitle": "", "notes": "", "cover": False, "agenda": True,
                         "items": [("number", (0, re.sub(r"\*\*", "", sd["title"]))) for sd in content[:9]]})
    if slide_count and len(deck) != slide_count:
        raise ValueError(f"Ahmed asked for {slide_count} slides (counting cover and closing) but this Markdown "
                         f"makes {len(deck)}. Write exactly {slide_count} slides: one '# ' cover plus "
                         f"{slide_count - 1} '## ' slides")
    return deck, deck_title, closing


def make_pptx(md, path, slide_count=None):
    import datetime as _dt

    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    W, H = prs.slide_width, prs.slide_height
    LIGHT = (0xF3, 0xF6, 0xFA)

    def text_box(slide, x, y, w, h, text, size, color, bold=False, align=None, anchor=None):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        if anchor is not None:
            tf.vertical_anchor = anchor
        p = tf.paragraphs[0]
        _pptx_runs(p, text, size, color, bold)
        if align is not None:
            p.alignment = align
        return tb

    def bar(slide, x, y, w, h, rgb, shape=MSO_SHAPE.RECTANGLE):
        s = slide.shapes.add_shape(shape, x, y, w, h)
        s.fill.solid()
        s.fill.fore_color.rgb = RGBColor(*rgb)
        s.line.fill.background()
        s.shadow.inherit = False
        return s

    def bullet(p, char, level, color=ACCENT):
        """A real bullet (PowerPoint's own), with a hanging indent so wrapped lines line up."""
        ppr = p._p.get_or_add_pPr()
        indent = 342900 + 228600 * level
        ppr.set("marL", str(indent))
        ppr.set("indent", str(-285750))
        for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buClr"):
            for el in ppr.findall(qn(tag)):
                ppr.remove(el)
        clr = ppr.makeelement(qn("a:buClr"), {})
        srgb = clr.makeelement(qn("a:srgbClr"), {"val": "%02X%02X%02X" % color})
        clr.append(srgb)
        ppr.append(clr)
        if char == "#":
            ppr.append(ppr.makeelement(qn("a:buAutoNum"), {"type": "arabicPeriod"}))
        else:
            ppr.append(ppr.makeelement(qn("a:buChar"), {"char": char}))

    def footer(slide, n, title):
        bar(slide, Inches(0.7), H - Inches(0.62), W - Inches(1.4), Emu(9000), (0xD6, 0xDC, 0xE5))
        text_box(slide, Inches(0.7), H - Inches(0.58), Inches(9), Inches(0.4), title, 10, MUTED)
        text_box(slide, W - Inches(1.7), H - Inches(0.58), Inches(1.0), Inches(0.4), str(n), 10, MUTED,
                 align=PP_ALIGN.RIGHT)

    def fill_bullets(slide, items, x, y, w, h, size):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        for i, (k, d) in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if k in ("bullet", "number", "check"):
                level, text = (d[0], d[-1])
                if k == "check":
                    text = ("☑ " if d[1] else "☐ ") + text
                p.level = min(level, 4)
                bullet(p, "#" if k == "number" else ("•" if level == 0 else "–"), level)
                _pptx_runs(p, text, size - 3 * min(level, 2), INK if level == 0 else MUTED)
            elif k.startswith("h"):
                _pptx_runs(p, d, size, NAVY, True)
            elif k == "quote":
                _pptx_runs(p, d, size - 2, ACCENT, False)
            else:
                _pptx_runs(p, d, size, INK)
            p.space_after = Pt(10 if size >= 20 else 6)
        return tb

    deck, deck_title, closing = prepare_pptx(md, slide_count)
    for n, sd in enumerate(deck, 1):
        slide = prs.slides.add_slide(blank)
        items = sd["items"]
        if sd["cover"] or closing.match(sd["title"].strip().strip("*")):
            bar(slide, 0, 0, W, H, NAVY)
            bar(slide, W - Inches(4.2), 0, Inches(4.2), H, (0x26, 0x34, 0x55))
            bar(slide, Inches(0.9), Inches(3.62), Inches(1.4), Emu(70000), ACCENT)
            text_box(slide, Inches(0.9), Inches(1.6), Inches(10.5), Inches(2.0), sd["title"], 42, (255, 255, 255), True,
                     anchor=MSO_ANCHOR.BOTTOM)
            sub = sd["subtitle"] or (next((d for k, d in items if k == "para"), "") if not sd["cover"] else "")
            if sub:
                text_box(slide, Inches(0.9), Inches(3.9), Inches(10.5), Inches(1.0), sub, 20, (0xC8, 0xD0, 0xDE))
            if sd["cover"]:
                text_box(slide, Inches(0.9), H - Inches(1.2), Inches(8), Inches(0.5),
                         _dt.date.today().strftime("%d %B %Y").lstrip("0"), 14, (0x9A, 0xA6, 0xBA))
            if sd["notes"]:
                slide.notes_slide.notes_text_frame.text = sd["notes"]
            continue

        # a content slide: accent edge, headline, then bullets / table / code / a callout
        bar(slide, 0, 0, Inches(0.16), H, ACCENT)
        text_box(slide, Inches(0.7), Inches(0.4), Inches(11.9), Inches(1.05), sd["title"], 30, NAVY, True,
                 anchor=MSO_ANCHOR.MIDDLE)
        tables = [d for k, d in items if k == "table" and d]
        codes = [d for k, d in items if k == "code"]
        callouts = [d for k, d in items if k == "quote" or (k == "para" and CALLOUT.match(d))]
        bullets = [(k, d) for k, d in items if k not in ("table", "code") and d not in callouts]
        top, bottom = Inches(1.65), H - Inches(0.8)
        y = top
        callout_h = Inches(0.85) if callouts else 0
        visual = tables or codes
        if bullets:
            count = len(bullets)
            size = 24 if count <= 4 else 21 if count <= 6 else 18
            if visual:
                size = min(size, 18)
            space = bottom - y - callout_h
            if visual and count <= 6 and not sd.get("agenda"):     # text left, table/code right
                fill_bullets(slide, bullets, Inches(0.8), y, Inches(5.0), space, size)
                vx, vw, vy = Inches(6.1), Inches(6.5), y
            elif count > 7 and not visual:                          # a long list: two columns
                half = (count + 1) // 2
                fill_bullets(slide, bullets[:half], Inches(0.8), y, Inches(5.8), space, 18)
                fill_bullets(slide, bullets[half:], Inches(6.9), y, Inches(5.8), space, 18)
                vx = vw = vy = None
            else:
                h_text = space if not visual else Inches(0.5) * min(count, 4) + Inches(0.2)
                fill_bullets(slide, bullets, Inches(0.8), y, Inches(11.8), h_text, size)
                vx, vw, vy = Inches(0.8), Inches(11.8), y + h_text + Inches(0.1)
        else:
            vx, vw, vy = Inches(0.8), Inches(11.8), y
        if vx is not None:
            for rows in tables[:1]:
                cols = max(len(r) for r in rows)
                rows = [r + [""] * (cols - len(r)) for r in rows[:9]]
                fs = 16 if len(rows) <= 5 and cols <= 4 else 13 if len(rows) <= 8 else 11
                row_h = Inches(0.5 if fs >= 16 else 0.4)
                th = min(row_h * len(rows), bottom - vy - callout_h)
                shape = slide.shapes.add_table(len(rows), cols, vx, vy, vw, th)
                tbl = shape.table
                for r, row in enumerate(rows):
                    for c in range(cols):
                        cell = tbl.cell(r, c)
                        cell.text = ""
                        cell.margin_left = cell.margin_right = Inches(0.1)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = RGBColor(*(NAVY if r == 0 else (LIGHT if r % 2 == 0 else (255, 255, 255))))
                        _pptx_runs(cell.text_frame.paragraphs[0], row[c].replace("**", "") if r == 0 else row[c], fs,
                                   (255, 255, 255) if r == 0 else INK, r == 0)
                vy += th + Inches(0.15)
            for code in codes[:1]:
                ch = min(Inches(0.32) * (len(code.split("\n")[:14]) + 1), bottom - vy - callout_h)
                box = bar(slide, vx, vy, vw, ch, (0x1E, 0x29, 0x3B), MSO_SHAPE.ROUNDED_RECTANGLE)
                box.adjustments[0] = 0.04
                tf = box.text_frame
                tf.word_wrap = True
                tf.vertical_anchor = MSO_ANCHOR.TOP
                tf.margin_left = tf.margin_top = Inches(0.2)
                for i, line in enumerate(code.split("\n")[:14]):
                    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    p.alignment = PP_ALIGN.LEFT
                    r = p.add_run()
                    r.text = line or " "
                    r.font.name = "Consolas"
                    r.font.size = Pt(14)
                    r.font.color.rgb = RGBColor(0xE5, 0xE7, 0xEB)
                vy += ch + Inches(0.15)
        if callouts:
            text = callouts[0]
            m = CALLOUT.match(text.strip())
            label, body = (CALLOUTS[m.group(1).lower()][2], m.group(2)) if m else ("", text)
            cy = bottom - callout_h + Inches(0.05)
            box = bar(slide, Inches(0.8), cy, Inches(11.8), callout_h - Inches(0.1), (0xE8, 0xF1, 0xFF),
                      MSO_SHAPE.ROUNDED_RECTANGLE)
            box.adjustments[0] = 0.12
            tf = box.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = Inches(0.25)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            if label:
                _pptx_runs(p, label + ":  ", 17, ACCENT, True)
            _pptx_runs(p, body, 17, INK)
        footer(slide, n, deck_title)
        if sd["notes"]:
            slide.notes_slide.notes_text_frame.text = sd["notes"]
    prs.core_properties.title = re.sub(r"\*\*", "", deck_title)
    prs.core_properties.author = "Jarvis for Ahmed"
    prs.save(path)
    # What was really built, so the model reports facts ("notes on 0 of 8"), not what it meant to write.
    built = list(prs.slides)
    with_notes = sum(1 for s in built if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip())
    tables = sum(1 for s in built for sh in s.shapes if getattr(sh, "has_table", False) and sh.has_table)
    return (f"{len(built)} slides (counting cover and closing); speaker notes on {with_notes} of them; "
            f"{tables} table{'s' if tables != 1 else ''}")


def _pptx_runs(p, text, size, color, bold=False):
    from pptx.dml.color import RGBColor
    from pptx.util import Pt
    for piece in INLINE.split(text or ""):
        if not piece:
            continue
        r = p.add_run()
        b = bold
        if piece.startswith("**") and piece.endswith("**"):
            piece, b = piece[2:-2], True
        elif piece.startswith("`") and piece.endswith("`"):
            piece = piece[1:-1]
            r.font.name = "Consolas"
        elif piece.startswith("*") and piece.endswith("*") and len(piece) > 2:
            piece = piece[1:-1]
            r.font.italic = True
        r.text = piece
        r.font.size = Pt(size)
        r.font.bold = b
        r.font.color.rgb = RGBColor(*color)


# ---- Excel -----------------------------------------------------------------------------
NUMBER = re.compile(r"^[-+]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


def _value(s):
    s = (s or "").strip()
    if s.startswith("="):
        return s, None
    raw = s.replace("$", "").replace("EGP", "").replace("£", "").replace("€", "").strip()
    if raw.endswith("%") and NUMBER.match(raw[:-1].strip()):
        return float(raw[:-1].replace(",", "")) / 100, "0%"
    if NUMBER.match(raw):
        v = float(raw.replace(",", ""))
        return (int(v) if v.is_integer() and "." not in raw else v), ("#,##0.00" if "." in raw else "#,##0")
    return s, None


FORMULA_LINE = re.compile(r"^\s*([^=|]{1,40}?)\s*[:=\-\u2013]?\s*(=[A-Z]+\(.+\)|=[A-Z]{1,2}\d+.*)\s*$", re.I)


def make_xlsx(md, path):
    """'## Sheet name' then a Markdown table, for each sheet. Cells starting with = are formulas."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    name, sheets, notes, after_table = "Sheet1", [], [], False
    for kind, data in _blocks(md):
        if kind.startswith("h"):
            name = re.sub(r"^sheet:\s*", "", data, flags=re.I)[:31] or "Sheet"
            name = re.sub(r"[\[\]:*?/\\]", "-", name)
            after_table = False
        elif kind == "table" and data:
            sheets.append((name, data, notes))
            notes, after_table = [], True
            name = f"Sheet{len(sheets) + 1}"
        elif kind in ("para", "bullet", "number"):
            line = data if kind == "para" else data[1]
            m = FORMULA_LINE.match(line.replace("**", ""))
            if after_table and m:                       # "Grand Total: =SUM(D2:D6)" -> a real row
                rows = sheets[-1][1]
                width = max(len(r) for r in rows)
                ref = re.search(r"\b([A-Z]{1,2})\d+", m.group(2))
                col = min(width - 1, max(1, ord(ref.group(1)[-1]) - 65)) if ref else width - 1
                row = [""] * width
                row[0], row[col] = "**" + m.group(1).strip() + "**", m.group(2).strip()
                rows.append(row)
            elif after_table:
                sheets[-1][2].append(line)              # notes under a table stay with it
            else:
                notes.append(line)
    if not sheets:
        raise ValueError("No table found. Write each sheet as '## Sheet name' followed by a Markdown table.")
    used = set()
    for name, rows, notes in sheets:
        base, k = name, 2
        while name in used:
            name = f"{base[:28]} {k}"
            k += 1
        used.add(name)
        ws = wb.create_sheet(name)
        thin = Side(style="thin", color="D6DCE5")
        width = max(len(r) for r in rows)
        widths = {}
        for r, row in enumerate(rows, 1):
            row = row + [""] * (width - len(row))
            first = row[0].replace("**", "").strip().lower()
            is_total = r > 2 and (row[0].startswith("**") or first in ("total", "grand total", "sum", "average",
                                                                      "الإجمالي", "المجموع"))
            for c, text in enumerate(row, 1):
                if r == 1:
                    cell = ws.cell(r, c, text.replace("**", ""))
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="1F2A44")
                    cell.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
                else:
                    bold = text.startswith("**") and text.endswith("**")
                    v, fmt = _value(text.replace("**", ""))
                    cell = ws.cell(r, c, v)
                    if fmt:
                        cell.number_format = fmt
                    if isinstance(v, str) and v.startswith("=") and not fmt:
                        # a formula's result: thousands separators, decimals when it divides or averages
                        cell.number_format = "#,##0.00" if re.search(r"/|AVERAGE|%", v, re.I) else "#,##0"
                    if isinstance(v, (int, float)) or (isinstance(v, str) and v.startswith("=")):
                        cell.alignment = Alignment(horizontal="right")
                    if bold or is_total:
                        cell.font = Font(bold=True)
                    if is_total:
                        cell.border = Border(top=Side(style="medium", color="1F2A44"), bottom=thin, left=thin, right=thin)
                        cell.fill = PatternFill("solid", fgColor="E8EEF7")
                        continue
                    if r % 2 == 1:
                        cell.fill = PatternFill("solid", fgColor="F3F6FA")
                cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
                widths[c] = max(widths.get(c, 0), min(50, len(str(text)) + 3))
        for c, w in widths.items():
            ws.column_dimensions[get_column_letter(c)].width = max(11, w)
        ws.row_dimensions[1].height = 24
        ws.freeze_panes = "A2"
        ws.sheet_view.showGridLines = False
        if len(rows) > 2:
            ws.auto_filter.ref = f"A1:{get_column_letter(width)}{len(rows)}"
        if notes:
            start = len(rows) + 2
            for i, note in enumerate(notes):
                ws.cell(start + i, 1, note).font = Font(italic=True, color="6B7280")
    wb.save(path)
    return f"{len(sheets)} sheet{'s' if len(sheets) > 1 else ''}, " + \
        ", ".join(f"{n} ({len(r) - 1} rows)" for n, r, _ in sheets)


MAKERS = {".docx": make_docx, ".pptx": make_pptx, ".xlsx": make_xlsx}


def make(path, content, slide_count=None):
    ext = os.path.splitext(path)[1].lower()
    if ext not in MAKERS:
        raise ValueError("The file name must end in .docx, .pptx or .xlsx.")
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    if ext == ".pptx" and slide_count:
        return make_pptx(content, path, slide_count=slide_count)
    return MAKERS[ext](content, path)
