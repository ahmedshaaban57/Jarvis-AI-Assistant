"""Small text-only plugins. Never interpret pasted content as a path or command."""
import csv


def literal(lines):
    return "```text\n" + "\n".join(lines).replace("`", "ˋ") + "\n```"


def counts(values):
    return literal([f"{key} = {value}" for key, value in values.most_common(20)])


def show(arg, summarize, usage):
    if not isinstance(arg, str) or len(arg) > 100000:
        return {"show": "Paste up to 100000 characters."}
    try:
        arg = arg.replace("\u21b5", "\n")     # the usage hints show a line break as ↵, and people type it
        result = summarize(arg.strip()) if arg.strip() else None
    except (ValueError, StopIteration, csv.Error, RecursionError):
        result = None
    return {"show": result or "No matching data. Try " + usage}
