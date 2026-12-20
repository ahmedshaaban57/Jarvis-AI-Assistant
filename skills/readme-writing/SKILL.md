---
name: readme-writing
description: "Write a README for a project or repo from its real code: read it first, claim only what it does, mark unknowns TODO"
---

# Writing a README from the code

## Quick answer (do this every time)
- **Put the full README text in your reply**, as Markdown. If he pasted the code, that is all you need: write it now. Saving the file comes after and is optional; if the write is declined, the reply still holds the README.
- **Name the real file** everywhere (`# script.py`, `python script.py ...`), never a made-up name.
- **Usage line from the code:** read argparse / `sys.argv` / `input()`. Positional args become `python NAME.py URL`; every option is listed with its default, like `--out FILE (default: titles.txt)`. A web app: the real start command (`python app.py`, or `flask run`) and the real port (`app.run(port=5000)` → http://127.0.0.1:5000).
- **Requirements = every non-standard import**, with its pip name: `requests`, `bs4` → `beautifulsoup4`, `cv2` → `opencv-python`, `PIL` → `pillow`, `yaml` → `pyyaml`, `flask`. No requirements file: say so and add `TODO: add requirements.txt`.
- **Platform from the code:** `ping -n` is the Windows flag (Linux/macOS use `-c`), so write "Windows only"; `C:\...` paths are hard-coded and Windows-only. Never claim it runs on other operating systems unless the code handles each OS (`sys.platform`, `os.name`).
- **Limitations section, always:** hard-coded paths, ports or hosts; no error handling (e.g. a missing argument crashes with IndexError); no tests; not tested by you.
- **Write only about what the project has.** Don't mention tools, files or services it doesn't use, not even to say they are missing: if he tells you something is absent, leave it out of the README. The one exception is "No tests" under Limitations.
- **Unknown = TODO**, never invented: Python version, licence (only if a LICENSE file exists), tests, containers, an install-from-a-package-index line. Write `TODO: confirm X` and list the TODOs at the end.

## When the project is on disk
- list_files, then read_file the entry point (main.py, app.py, index.js), requirements.txt / pyproject.toml / package.json, any README and LICENSE. Never read `.env` (`.env.example` is fine). Follow imports one level to see what it reads, writes and calls.
- If running it is safe (deletes nothing, sends nothing, scans nothing, needs no keys), run the shortest example or `--help` with run_command and use the real output. Otherwise mark "not tested".

## Template
```
# Name
One sentence: what it does.

## Requirements
## Install
## Usage          (real command, real example, expected output)
## How it works   (3-5 lines, file by file)
## Limitations
## License        (only if a LICENSE file exists)
```
Install: `python -m venv .venv`, then `.venv\Scripts\python.exe -m pip install -r requirements.txt` only if a requirements file exists; otherwise `python -m pip install` the listed packages and mark the TODO.

## Save
After the README is in the reply, offer write_file README.md in the project folder. If a README.md exists, show what would change and ask before overwriting. End with three short lines: what you wrote, the TODOs, what you ran.
