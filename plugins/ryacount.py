import json
from collections import Counter
from core.pasted import counts

COMMAND = "ryacount"
DESCRIPTION = "Count verdicts from Rya flagged JSON"
USAGE = "/ryacount {\"flagged\":[{\"verdict\":\"suspicious\"}]}"


def summarize(text):
    rows = json.loads(text)
    if isinstance(rows, dict):
        rows = rows.get("flagged")
    if isinstance(rows, list) and all(isinstance(r, dict) for r in rows):
        keys = [r.get("verdict") for r in rows]
        result = Counter(k if k in ("malicious", "suspicious") else "unknown" for k in keys)
        return f"{len(rows)} supplied flags. This does not establish safety.\n" + counts(result)


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
