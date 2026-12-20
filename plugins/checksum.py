import re

COMMAND = "checksum"
DESCRIPTION = "Compare two hexadecimal file digests"
USAGE = "/checksum expected_digest actual_digest"


def summarize(text):
    pair = text.lower().split()
    if (len(pair) == 2 and len(pair[0]) == len(pair[1]) in (32, 40, 56, 64, 96, 128)
            and all(re.fullmatch("[a-f0-9]+", item) for item in pair)):
        return ("Match" if pair[0] == pair[1] else "Mismatch") + f" ({len(pair[0])*4} bits)."


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
