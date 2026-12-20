# Event log summarizer (overnight trial 3)

Build a small Python command-line tool that reads a Windows-style text log and summarizes it.

Input lines look like: `2026-12-11 22:16:03 ERROR disk C: is 95% full`
(date, time, level = INFO|WARNING|ERROR, then a message).

What it must do:
1. Parse one line into (date, time, level, message); return None for a line that doesn't match.
2. Count lines per level, and list the 3 most common ERROR messages with their counts.
3. Print a short report: totals per level, then the top errors.
4. `python summarize.py <logfile>` runs it.

## Answers
- Python standard library only; Python 3.12.
- Unknown levels are skipped, not errors.
- Empty file: print "No log lines found."

## Acceptance
- run: python summarize.py sample.log
- expect: ERROR
- expect: 2
- expect: disk C: is 95% full
