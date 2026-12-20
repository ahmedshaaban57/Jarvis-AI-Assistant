---
name: office-documents
description: Write a professional Word document, PowerPoint deck or Excel sheet with create_document (.docx, .pptx, .xlsx)
---

# Making Office files that look good

The file is built from your Markdown, so the structure you write IS the design. Thin Markdown makes
a thin file. Always write the complete content: no "[add details here]". If he gave no real data (scan results, prices), still make the file now with sensible example values marked "example", and say which to replace; don't stop to ask first.

## Word (.docx)
- `# Title` on the first line, then ONE short subtitle line (what it is, for whom).
- Then `## Summary`: 2-4 sentences with the main point.
- 3-8 `## Sections`, each with a short intro sentence and then bullets, numbered steps or a table.
  Use `### Sub-headings` inside long sections.
- Put comparisons, settings, options and "what/when/example" lists in tables (| a | b |). 3-5 columns.
- Use callouts for what matters most:
  `> **Tip:** ...`  `> **Note:** ...`  `> **Warning:** ...`  (each becomes a coloured box)
- Steps the reader does: `1.` numbered lists. Checklists: `- [ ] item`.
- Commands and code in ``` blocks. Links as [text](https://...).
- A guide or report is usually 600-1500 words. Don't pad; be concrete (names, numbers, examples).

## PowerPoint (.pptx)
- `# Deck title` + one subtitle line = the cover.
- Each `## Slide title` is one slide: a headline that says the point ("Phishing causes 36% of breaches",
  not "Phishing"). 3-6 bullets, each under ~12 words. Indent two spaces for a sub-point.
- One table per slide at most (up to 6 rows). `Notes: ...` holds what to say (speaker notes).
- A deck usually has 6-12 slides: cover, the content slides, then `## Summary` or `## Questions?`.
  An agenda slide is added for you when there are 5 or more slides.

## Excel (.xlsx)
- `## Sheet name` then a Markdown table; the first row is the headers (keep them short).
- Numbers plain (2500, 15%, 3.5). Formulas start with = and use real cells: header is row 1,
  data starts at row 2 (=SUM(C2:C9), =B2*C2, =AVERAGE(D2:D9)).
- A totals line under a table: `Total: =SUM(C2:C9)` becomes a bold totals row.
- When he asks for a formula, each such cell must start with = (`=B2*C2`). A typed result like 45 is not a formula.
- Several related tables: one sheet each. Notes under a table stay under it.
