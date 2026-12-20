"""/note - a quick notebook. Works without the model, so it's instant."""
import os
import time

COMMAND = "note"
DESCRIPTION = "Jot a note, list recent notes, or search them"
USAGE = "/note text   |   /note   |   /note find word"


def run(arg, ctx):
    path = os.path.join(ctx.workspace, "notes.md")
    lines = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            lines = [ln.rstrip("\n") for ln in f if ln.strip()]

    if not arg:
        if not lines:
            return {"show": "No notes yet. Add one with `/note buy a second 16GB RAM stick`."}
        recent = lines[-15:]
        return {"show": f"Your last {len(recent)} notes, saved in `{path}`:\n\n" + "\n".join(recent)}

    if arg.lower().startswith("find "):
        word = arg[5:].strip().lower()
        hits = [ln for ln in lines if word in ln.lower()]
        if not hits:
            return {"show": f"No notes mention \"{word}\"."}
        return {"show": f"{len(hits)} notes mention \"{word}\":\n\n" + "\n".join(hits[-25:])}

    entry = f"- {time.strftime('%Y-%m-%d %H:%M')}  {arg}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(entry + "\n")
    return {"show": f"Saved. You have {len(lines) + 1} notes.\n\n{entry}"}
