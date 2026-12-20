import re

from core.pasted import literal

COMMAND = "cards"
DESCRIPTION = "Turn term and definition lines into bilingual study cards"
USAGE = "/cards ذاكرة: memory; CPU: processor   (one card per line, or separate cards with ;)"
# One card per line, or several on one line split by ";", "|", " / " or a typed ↵ (the old hint showed ↵, and
# Ahmed typed it: final test, 18 Dec). A plain "/" inside a term, like TCP/IP, is kept.
SPLIT = re.compile(r"\r?\n|;|\||↵|\s/\s")
# term: definition, term = definition, term - definition (spaces needed around - so "e-mail" stays whole)
PAIR = re.compile(r"^(?P<q>[^:=]+?)\s*(?::|=|\s[-–—]\s)\s*(?P<a>.+)$")


def summarize(text):
    pairs, skipped = [], []
    for piece in (p.strip() for p in SPLIT.split(text)):
        if not piece:
            continue
        m = PAIR.match(piece)
        if m and m["q"].strip() and m["a"].strip():
            pairs.append((m["q"].strip(), m["a"].strip()))
        else:
            skipped.append(piece)
    if not pairs:
        return None
    prompts = [f"Q{i}. {q}" for i, (q, _) in enumerate(pairs, 1)]
    answers = [f"A{i}. {a}" for i, (_, a) in enumerate(pairs, 1)]
    shown = literal(prompts + ["", "Answers"] + answers)
    if skipped:
        shown += ("\nSkipped (no definition after ':'): " + ", ".join(skipped[:10]) +
                  ". Write them as term: definition.")
    return shown


def run(arg, ctx):
    from core.pasted import show
    return show(arg, summarize, USAGE)
