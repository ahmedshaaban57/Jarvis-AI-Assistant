---
name: code-wiki
description: "Document a codebase or repo: wiki pages, architecture overview and Mermaid diagrams, written to one folder."
---
Adapted for Jarvis from NousResearch/hermes-agent optional-skills/software-development/code-wiki/SKILL.md at commit fb193f6364a26650dc33ed824cda834600bebf53 (MIT). Original credit: Teknium (teknium1), Hermes Agent.

# Code wiki: reference docs for a repo

## Quick answer (do this)
1. **Target:** a folder on his laptop (default: the working folder). For a GitHub link, use "Explain a repo" (/repo) first so it is downloaded, then work on that folder.
2. **Output folder, agreed first:** ask once: "Write the wiki to `<repo>\docs\wiki\` or to `wikis\<repo-name>\` in the Jarvis workspace?" Default to the workspace one. Write nothing anywhere else.
3. **Scan, scoped:** `list_files` on the repo root and its top source folders only; skip `.git`, `node_modules`, `venv`, `.venv`, `__pycache__`, `dist`, `build`. Then `read_file` the README and one manifest (requirements.txt, pyproject.toml, package.json).
4. **Pick at most 8 modules** (folders or main files). Tell him the list before writing.
5. **Write one page at a time** with `write_file` (he approves each). Read only the 2-4 files a page needs, then write it, then move on. Never load the whole repo at once.
6. Finish by listing the files written, and say what was skipped.

## Pages (in this order)
1. `README.md`: what the project is, key ideas, entry points, a module table with links to `modules\<name>.md`.
2. `architecture.md`: 2-3 paragraphs plus one Mermaid `flowchart TD` (max ~20 nodes): what calls what, where data enters and leaves, where state lives.
3. `modules\<name>.md`, one per module: purpose, key files, public functions and classes (signatures only), uses / used by, gotchas.
4. `diagrams.md`: one Mermaid `classDiagram` for 5-10 main classes (skip it if the code has few classes) and 1-3 `sequenceDiagram`s for the main workflows, traced through real code.
5. `getting-started.md`: requirements, install and first-run commands **taken from the repo**, and the config files.

## Rules
- **Only real things:** every file, function, class and diagram box must exist in the code you read. Unknown means you write "TODO: check".
- Links are relative paths (`..\..\core\agent.py`), so they work offline.
- Mermaid: every block starts with ```` ```mermaid ```` and is closed; node names have no quotes or brackets inside the labels.
- Long files: read the parts you need. Prefer the top of the file, the class and def lines, and the entry point.
- Don't run the project to document it. If he wants the getting-started commands checked, ask first, then use `run_command` (he approves).
- **Missing:** there is no language-statistics tool and no repo-wide search; use `list_files` and `read_file`. For a big repo, say that the first pass covers 8 modules and offer a second pass.

## Check before you answer
- Every page listed in README.md exists; `list_files` the output folder to confirm.
- 2-3 source links point to real files.
- Each Mermaid block is opened and closed (`read_file` the diagram pages once).
- Nothing was written outside the agreed output folder.
