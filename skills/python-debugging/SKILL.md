---
name: python-debugging
description: "Find and fix the cause of a Python error, exception, crash or wrong output, using the traceback, a re-run, and a reviewed edit."
---

# Debugging a Python script

0. If Ahmed already pasted the error, start from it: don't re-run the script to reproduce it.
   A ModuleNotFoundError needs no investigation: go straight to the install (see below).
1. Otherwise run it and capture everything: `python script.py` (run_command). Read the traceback from
   the bottom: the last line is the error, the last "File ..., line N" in Ahmed's own file is
   where to look (ignore lines inside site-packages).
2. Read that part of the file (read_file with start_line a few lines before N).
3. Name the cause in one sentence before changing anything.
4. Fix it with edit_file: copy the SEARCH lines exactly, change as little as possible.
5. Run it again to prove the fix. If a new error appears, repeat from step 1 (at most 3 rounds,
   then explain what's going on instead of guessing).

## Common causes
- ModuleNotFoundError: `python -m pip install PACKAGE` (the import name and the package name can differ: cv2 = opencv-python, PIL = pillow, yaml = pyyaml).
- UnicodeDecodeError reading a file: open it with `encoding="utf-8", errors="replace"`.
- Paths with backslashes: use raw strings `r"C:\path"` or `pathlib.Path`.
- IndentationError: mixed tabs and spaces; re-indent the block with 4 spaces.
