import re
from collections import Counter
from core.pasted import counts

COMMAND = "loglevels"
DESCRIPTION = "Count log levels and locate the first error"
USAGE = "/loglevels INFO start ↵ ERROR disk full"


def summarize(text):
    levels = Counter()
    first = None
    for n, line in enumerate(text.splitlines(), 1):
        match = re.search(r"\b(DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL)\b", line, re.I)
        if match:
            key = match[1].upper().replace("WARNING", "WARN")
            levels[key] += 1
            if first is None and key in ("ERROR", "CRITICAL", "FATAL"):
                first = n
    if levels:
        return counts(levels) + (f"\nFirst error on line {first}" if first else "")


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
