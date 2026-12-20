"""/lab - security lab notebook: scope, nmap results, findings, next steps and a report."""
import os

from core import lab as L

COMMAND = "lab"
DESCRIPTION = "Lab/CTF engagement: scope guard, nmap import, findings, next steps, report"
USAGE = "/lab start NAME TARGETS  |  /lab import scan.xml  |  /lab finding TEXT  |  /lab next  |  /lab report"

HELP = """**Lab notebook**

| Command | What it does |
|---|---|
| `/lab start NAME 10.10.11.5` | Start (or reopen) an engagement and set its scope |
| `/lab scope add 10.10.11.0/24` | Add targets you're allowed to test |
| `/lab import scan.xml` | Read an `nmap -oX scan.xml` result into the notebook |
| `/lab finding TEXT` | Save a finding (start with high:, medium: ... to set severity) |
| `/lab next` | Ask Jarvis for the next steps, based on what's known |
| `/lab report` | Write a Markdown report draft to your workspace |
| `/lab stop` | Close the engagement |

Your own lab (192.168.x.x, 10.x.x.x, 172.16-31.x.x) is always in scope. Anything else must be
added with `/lab scope add`, or Jarvis warns you before every scan. You can also drop an nmap
.xml file into the window."""

NEXT = """You are helping Ahmed with an authorized lab or CTF engagement. Here is everything known:

{state}

Build a short task tree like a pentester: what is done, what is most promising next, and why.
Then give the next 3 concrete steps, most promising first, each with the exact command for his
Windows laptop or his Kali VM (say which). Only target hosts in the scope. Keep it tight."""


def run(arg, ctx):
    lab = ctx.lab
    words = arg.split()
    sub = words[0].lower() if words else ""
    eng = lab.load()

    if not sub:
        if not eng:
            return {"show": "No engagement is active.\n\n" + HELP}
        hosts = len(eng["hosts"])
        return {"show": f"**{eng['name']}** (since {eng['created']})  \nScope: "
                        f"{', '.join(eng['scope']) or 'private lab ranges'}  \n{hosts} hosts, "
                        f"{len(eng['findings'])} findings.\n\n" + HELP}

    if sub == "start":
        if len(words) < 2:
            return {"show": "Give it a name: `/lab start metasploitable 192.168.56.101`"}
        eng = lab.start(words[1], words[2:])
        return {"show": f"Engagement **{eng['name']}** is active. Scope: "
                        f"{', '.join(eng['scope']) or 'private lab ranges only'}."}

    if not eng:
        return {"show": "Start an engagement first: `/lab start NAME TARGETS`"}

    if sub == "scope":
        targets = [w for w in words[1:] if w.lower() not in ("add",)]
        eng = lab.start(eng["name"], targets)
        return {"show": f"Scope is now: {', '.join(eng['scope']) or 'private lab ranges only'}"}

    if sub == "import":
        path = " ".join(words[1:]).strip('"')
        path = path if os.path.isabs(path) else os.path.join(ctx.cwd, path)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                scan = L.parse_nmap_xml(f.read())
        except Exception as exc:  # noqa: BLE001
            return {"show": f"Couldn't read that nmap file: {exc}"}
        lab.add_scan(scan)
        return {"show": L.nmap_markdown(scan) + "\n\nSaved to the notebook. `/lab next` for ideas."}

    if sub == "finding":
        text = arg.split(None, 1)[1] if len(words) > 1 else ""
        severity = "info"
        for s in ("critical", "high", "medium", "low", "info"):
            if text.lower().startswith(s + ":"):
                severity, text = s, text[len(s) + 1:].strip()
        return {"show": lab.add_finding(text, severity)}

    if sub == "next":
        return {"ask": NEXT.format(state=lab.prompt_block())}

    if sub == "report":
        text = lab.report()
        folder = os.path.join(ctx.workspace, "lab-reports")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{eng['name']}.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return {"show": f"Report draft saved to `{path}`.\n\n" + text}

    if sub == "stop":
        lab.stop()
        return {"show": f"Closed **{eng['name']}**. Its notes stay saved; `/lab start {eng['name']}` reopens it."}

    return {"show": HELP}
