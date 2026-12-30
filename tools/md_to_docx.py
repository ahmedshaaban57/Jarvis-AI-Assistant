"""Turn the guides in how-to-use/ and how-we-make/ into Word files (29 Dec).

    python tools/md_to_docx.py <file.md> <file.docx> [--rtl]

Handles what the guides use: headings, paragraphs, bullets, numbered steps, tables, code blocks, pictures,
**bold** and `code`. With --rtl every paragraph and table reads right to left; code blocks stay left to
right. Needs python-docx (already in Jarvis's Python folder).
"""
import os
import re
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ARABIC = re.compile(r"[\u0600-\u06ff]")


# Word refuses a file whose XML children are out of the schema's order, so each element goes in its place.
AFTER_BIDI = ("w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing", "w:mirrorIndents",
              "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment", "w:textboxTightWrap",
              "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange")
AFTER_SHD = ("w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap", "w:overflowPunct", "w:topLinePunct",
             "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi") + AFTER_BIDI
AFTER_BIDI_VISUAL = ("w:tblStyleRowBandSize", "w:tblStyleColBandSize", "w:tblW", "w:jc", "w:tblCellSpacing",
                     "w:tblInd", "w:tblBorders", "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook",
                     "w:tblCaption", "w:tblDescription")
AFTER_RTL = ("w:cs", "w:em", "w:lang", "w:eastAsianLayout", "w:specVanish", "w:oMath")


def set_rtl(paragraph, rtl):
    ppr = paragraph._p.get_or_add_pPr()
    for old in ppr.findall(qn("w:bidi")):
        ppr.remove(old)
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1" if rtl else "0")
    ppr.insert_element_before(bidi, *AFTER_BIDI)
    if rtl:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT


def add_run(paragraph, text, bold=False, code=False, rtl=False):
    run = paragraph.add_run(text)
    run.bold = bold
    if code:
        run.font.name = "Consolas"
        run.font.size = Pt(10)
        run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
    rpr = run._r.get_or_add_rPr()
    if rtl and ARABIC.search(text):
        r = OxmlElement("w:rtl")
        r.set(qn("w:val"), "1")
        rpr.insert_element_before(r, *AFTER_RTL)
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    fonts.set(qn("w:cs"), "Arial")       # Arabic letters use the complex-script font
    return run


def inline(paragraph, text, rtl):
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            add_run(paragraph, part[2:-2], bold=True, rtl=rtl)
        elif part.startswith("`") and part.endswith("`"):
            add_run(paragraph, part[1:-1], code=True, rtl=rtl)
        else:
            add_run(paragraph, re.sub(r"<(https?://[^>]+)>", r"\1", part), rtl=rtl)


def table(doc, rows, rtl):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    cells = [r for r in cells if not all(re.fullmatch(r":?-{3,}:?", c) for c in r)]
    t = doc.add_table(rows=len(cells), cols=len(cells[0]))
    t.style = "Table Grid"
    if rtl:
        tblpr = t._tbl.tblPr
        b = OxmlElement("w:bidiVisual")
        b.set(qn("w:val"), "1")
        tblpr.insert_element_before(b, *AFTER_BIDI_VISUAL)
    for i, row in enumerate(cells):
        for j, text in enumerate(row[:len(cells[0])]):
            cell = t.cell(i, j)
            p = cell.paragraphs[0]
            set_rtl(p, rtl)
            inline(p, text, rtl)
            if i == 0:
                for run in p.runs:
                    run.bold = True
                shade = OxmlElement("w:shd")
                shade.set(qn("w:val"), "clear")
                shade.set(qn("w:fill"), "D9E2F3")
                cell._tc.get_or_add_tcPr().append(shade)
    doc.add_paragraph()


def convert(src, dest, rtl):
    base = os.path.dirname(os.path.abspath(src))
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)
    lines = open(src, encoding="utf-8").read().split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i].strip() if lines[i].startswith("   ") else lines[i])
                i += 1
            p = doc.add_paragraph()
            set_rtl(p, False)
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            ppr = p._p.get_or_add_pPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:fill"), "F2F2F2")
            ppr.insert_element_before(shd, *AFTER_SHD)
            for k, c in enumerate(code):
                if k:
                    add_run(p, "").add_break()
                add_run(p, c, code=True)
        elif s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            table(doc, rows, rtl)
            continue
        elif m := re.match(r"!\[([^\]]*)\]\(([^)]+)\)", s):
            doc.add_picture(os.path.join(base, m.group(2)), width=Inches(6.2))
            cap = doc.add_paragraph()
            set_rtl(cap, rtl)
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_run(cap, m.group(1), rtl=rtl).italic = True
        elif m := re.match(r"(#{1,4})\s+(.*)", s):
            h = doc.add_heading(level=len(m.group(1)) - (0 if len(m.group(1)) == 1 else 0))
            set_rtl(h, rtl)
            inline(h, m.group(2), rtl)
        elif m := re.match(r"[-*]\s+(.*)", s):
            if rtl:   # Word's bullet list puts the dot on the left even in a right-to-left paragraph
                p = doc.add_paragraph()
                set_rtl(p, rtl)
                p.paragraph_format.right_indent = Inches(0.25)
                inline(p, "\u2022 " + m.group(1), rtl)
            else:
                p = doc.add_paragraph(style="List Bullet")
                set_rtl(p, rtl)
                inline(p, m.group(1), rtl)
        elif m := re.match(r"(\d+)\.\s+(.*)", s):
            p = doc.add_paragraph()
            set_rtl(p, rtl)
            p.paragraph_format.left_indent = Inches(0.25) if not rtl else None
            p.paragraph_format.right_indent = Inches(0.25) if rtl else None
            inline(p, f"{m.group(1)}. {m.group(2)}", rtl)
        elif s:
            p = doc.add_paragraph()
            set_rtl(p, rtl)
            inline(p, s, rtl)
        i += 1
    zoom = doc.settings.element.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")      # python-docx's template leaves out this required value
    doc.save(dest)


if __name__ == "__main__":
    convert(sys.argv[1], sys.argv[2], "--rtl" in sys.argv)
    print("wrote", sys.argv[2])
