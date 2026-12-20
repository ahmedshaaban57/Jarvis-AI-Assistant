import csv
import io
from collections import Counter
from core.pasted import counts

COMMAND = "protocols"
DESCRIPTION = "Count protocols in a Wireshark CSV export"
USAGE = "/protocols No.,Protocol ↵ 1,DNS ↵ 2,TLSv1.3 ↵ 3,DNS"


def summarize(text):
    rows = csv.reader(io.StringIO(text))
    header = [h.strip().strip("\ufeff").lower() for h in next(rows)]
    if "protocol" in header:
        i = header.index("protocol")
        labels = Counter(row[i].strip() for row in rows if len(row) > i and row[i].strip())
        if labels:
            return counts(labels)


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
