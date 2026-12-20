import re
from core.pasted import literal

COMMAND = "todos"
DESCRIPTION = "Collect TODO, FIXME and unchecked project tasks with line numbers"
USAGE = "/todos done ↵ # FIXME: parser ↵ - [ ] docs"


def summarize(text):
    tasks = [f"{n}. {line.strip()}" for n, line in enumerate(text.splitlines(), 1)
             if re.search(r"\b(?:TODO|FIXME)\b|^\s*[-*] \[ \]", line, re.I)]
    if tasks:
        return literal(tasks)


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
