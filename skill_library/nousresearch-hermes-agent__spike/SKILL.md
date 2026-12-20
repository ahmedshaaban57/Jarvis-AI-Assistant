---
name: spike
description: "Quick throwaway experiment: try an idea, is it possible, compare A vs B, prototype before building the real thing."
---
Adapted for Jarvis from NousResearch/hermes-agent skills/software-development/spike/SKILL.md at commit fb193f6364a26650dc33ed824cda834600bebf53 (MIT). Original credit: Hermes Agent, adapted from gsd-build/get-shit-done (MIT, (c) 2025 Lex Christopherson).

# Spike: a small, throwaway experiment

## Quick answer (do this)
1. Turn the idea into 1-3 yes/no questions that a tiny program can answer, riskiest first. Example: "Can Python read packets from my Wi-Fi adapter on Windows without admin?"
2. Show the list and ask "Run them in this order?" Wait for his answer before writing code.
3. For each question, make one folder in the working folder: `spikes\001-short-name\` with `main.py` and `README.md` (`write_file`; he approves each).
4. Run it with `run_command` (PowerShell, he approves each run): `python spikes\001-short-name\main.py`. Or use `test_code` to catch startup errors first.
5. Write the verdict at the end of that README: **VALIDATED**, **PARTIAL** (works only if ...) or **INVALIDATED** (doesn't work because ...). A clear "no" is a successful spike.
6. Report in 5 lines: the question, what you ran, what happened, the verdict, and the recommendation for the real build.

## When not to spike
- The answer is in the docs or in his code: just read it (`read_file`, `search_my_files`, `read_webpage` when online).
- It is the real build: use the `project` tool instead.

## Building rules
- **Throwaway:** hardcode values, one file if possible, no config files, no Docker, no build tools.
- **Something he can see:** a CLI that prints a clear result, a tiny HTML page, or a test with a readable assert. Not just "it works".
- **Stay local and small:** the spike runs inside its own folder. No deleting, no scanning outside his lab, no system settings.
- **New packages:** `python -m pip install NAME` only after he agrees, because downloads cost data. Prefer the standard library.
- **Be honest:** run more than the happy path (an empty input, a big input, a wrong value). Report errors as they appeared; never claim a run you didn't do.
- **Missing:** there is no parallel or sub-agent tool. Build comparison spikes (002a, 002b) one after the other, then compare.

## Comparing two approaches (A vs B)
Number them 002a and 002b, the same question with different tools. After both run, add a small table to 002b's README:

| | 002a | 002b |
|---|---|---|
| Worked? | | |
| Setup | | |
| Speed | | |
| Problems | | |

**Winner:** ... and why.

## README template (per spike)
```
# 001: short-name
Question: Given ..., when ..., then ...
How: library / approach, and why
Ran: the exact command
## Verdict: VALIDATED | PARTIAL | INVALIDATED
- What worked:
- What didn't:
- Surprises:
- For the real build:
```

## Check before you answer
- Every claimed result comes from a run_command output in this chat.
- Each spike folder has a README with a verdict.
- Nothing outside `spikes\` was changed.
