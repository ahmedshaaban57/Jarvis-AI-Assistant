import csv
import io

COMMAND = "csvcheck"
DESCRIPTION = "Find blank cells, uneven rows and duplicate records in CSV"
USAGE = "/csvcheck id,total ↵ 1, ↵ 1, ↵ 2"


def summarize(text):
    rows = csv.reader(io.StringIO(text), strict=True)
    header = next(rows)
    seen = set()
    blanks = duplicates = uneven = total = 0
    for row in rows:
        total += 1
        blanks += sum(not cell.strip() for cell in row)
        uneven += len(row) != len(header)
        duplicates += tuple(row) in seen
        seen.add(tuple(row))
    if total:
        return (f"Data rows = {total}. Blank cells = {blanks}. "
                f"Uneven rows = {uneven}. Duplicates = {duplicates}.")


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
