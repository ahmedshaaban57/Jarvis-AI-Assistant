import csv
import io
import re
from collections import Counter
from core.pasted import counts

COMMAND = "eventids"
DESCRIPTION = "Group Windows event IDs from CSV or labeled text"
USAGE = "/eventids Event ID,Level ↵ 4625,Warning ↵ 4625,Warning"


def summarize(text):
    rows = csv.reader(io.StringIO(text))
    header = [h.lower().replace(" ", "").strip("\ufeff") for h in next(rows)]
    if "eventid" in header:
        i = header.index("eventid")
        ids = [row[i].strip() for row in rows if len(row) > i and row[i].strip().isdigit()]
    else:
        ids = re.findall(r"\bEvent\s*ID\s*[:=]\s*(\d+)\b", text, re.I)
    if ids:
        return counts(Counter(ids))


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
