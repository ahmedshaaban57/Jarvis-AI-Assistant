---
name: onenote-export
description: Read OneNote notebooks with /onenote (read-only), or guide Ahmed to export notes to PDF or Word for Jarvis Knowledge
---

# OneNote notes into Jarvis

Since 30 Dec Jarvis can read notebooks that are open in the OneNote desktop app, read-only, with the `/onenote` command (run_plugin onenote): `/onenote` lists notebooks and sections, `/onenote find word` finds page titles, `/onenote read page title` shows a page, and `/onenote save section name` copies a section into the workspace OneNote folder for Knowledge. Try that first. If it says no notebooks are open, Ahmed opens the OneNote desktop app, signs in and opens his notebooks once. It still can't read `.one` files directly or OneNote for the web. The export route below is the fallback: Ahmed exports from the OneNote desktop app, then adds the export folder under Knowledge. Everything stays on his laptop. Don't suggest the Microsoft Graph API or an Azure app: it needs a sign-in setup and is not part of Jarvis. Notes that already live in Notion are different: use the notion tool.

## 1. Export (Ahmed does this in OneNote)
1. Use the OneNote desktop app (2016, 2021, 2024 or Microsoft 365). OneNote for the web can export one page only, not a section or notebook. If he is in the web version, he can use Editing > Open in Desktop App.
2. Open what he wants to export, then File > Export.
3. Under Export Current, choose Page, Section or Notebook.
4. Under Select Format choose PDF (*.pdf), or Word Document (*.docx) if his version lists it. Click Export, pick a folder, Save.
5. Best layout: one PDF per section, named after the section (CTI-Lecture-3.pdf), all in one new folder, for example `C:\Users\NAME\Documents\OneNote-export`. Jarvis cites the file name, so good names make good citations.

## 2. Add the folder to Knowledge (what exists in Jarvis)
There is no tool for this; Ahmed does it in the window. Either:
- Sidebar, Knowledge, Add folder, paste the full folder path, Add. Or
- type `/index` and the folder path in the chat box.
Indexing starts at once and a progress line shows. Files become searchable first and meaning search follows in the background.

## 3. Use it
Ask normally; Jarvis uses search_my_files and cites the file and page, like (CTI-Lecture-3.pdf, p.4). To check what is in the folder before he adds it, run_command with `Get-ChildItem -Recurse -File "PATH" | Select-Object Name, Length`.

## When it finds nothing
- Files over 40 MB are skipped. Run `Get-ChildItem -Recurse -File "PATH" | Where-Object Length -gt 40MB`. Fix: export per section instead of the whole notebook.
- Only text is indexed (PDF, Word, PowerPoint, Excel, plain text and code). Pictures, handwriting and scanned pages inside a PDF are not read. Say so honestly.
- `.one` and `.onepkg` files are ignored; they are backups, not searchable.
- The folder can't be a whole drive or his home folder, and subfolders starting with a dot are skipped.
- An export is a snapshot. After he changes notes in OneNote: export again over the same file names, then Knowledge, Re-index.
- Tables and layout can come out messy in an export; check one file with read_file before trusting a big batch.

SOURCES: support.microsoft.com "Export notes from OneNote as a PDF" and "Export notes as a PDF in OneNote for the web"; Jarvis core/knowledge.py and ui/index.html (Knowledge section, /index command).
