"""
Offline study-guide engine.

Turns a topic (or text pulled from Ahmed's own lecture files) into a proper study guide, the
CCNA-style primer he likes: real theory, then how it looks in practice (on the wire, in Wireshark,
on a Linux box), key terms, and a self-check quiz. Two outputs, built fully offline by the local
model:

  - a styled Word .docx (theory + key terms, NO quiz), via core/office.py
  - a self-contained interactive .html (theory + key terms + a clickable quiz)

Both land in the "Learning Primers" folder on the Desktop, each primer in its own numbered
subfolder (01_Subnetting, 02_OSPF, ...), matching how Ahmed keeps them.

Design: one model call for the outline, one per section (the whole outline stays in view so
sections don't repeat each other), one for the quiz. Building section by section beats one giant
prompt on a small local model.
"""

import html
import os
import re
import time

OUTLINE_SYS = (
    "You are Jarvis, building a study guide for Ahmed, a cybersecurity student. "
    "Given a topic, list the section headings a strong, CCNA-quality study guide would have: "
    "enough to learn it properly, in a sensible teaching order. Reply with ONLY the headings, "
    "one per line, no numbers, no extra words.")

SECTION_SYS = (
    "You are Jarvis, writing one section of a study guide for Ahmed, a cybersecurity student, "
    "like a great tutor. You get the whole outline and the one section to write now. Teach that "
    "section only (don't drift into the others). Write it in this exact shape:\n\n"
    "A few clear paragraphs of theory.\n\n"
    "**In practice:** one paragraph on how it actually looks — on the wire, in Wireshark, on a "
    "Linux box, or in a real command — with a concrete example.\n\n"
    "**Key terms:** term one — short definition; term two — short definition; term three — short "
    "definition\n\n"
    "No heading line (it's added for you). Keep it accurate and specific, not fluffy.")

QUIZ_SYS = (
    "You are Jarvis, writing a self-check quiz for Ahmed's study guide. Given the guide's text, "
    "write multiple-choice questions that test real understanding (not trivia). Use EXACTLY this "
    "shape for each question, nothing else:\n\n"
    "Q: the question\n"
    "A) option\nB) option\nC) option\nD) option\n"
    "Answer: B\n"
    "Why: one sentence saying why that answer is right\n\n"
    "Separate questions with a blank line.")


# ---- model-driven content ------------------------------------------------------------
def outline(topic, ask_model, source="", n=7):
    """Return a list of section titles for the topic."""
    prompt = f"Topic: {topic}\n"
    if source:
        prompt += f"\nBase it on these notes:\n{source[:6000]}\n"
    prompt += f"\nGive about {n} section headings."
    raw = ask_model(prompt, OUTLINE_SYS) or ""
    titles = []
    for line in raw.splitlines():
        t = re.sub(r"^\s*(\d+[.)]|[-*#]+)\s*", "", line).strip(" \t#*-").strip()
        if t and len(t) < 120 and not t.lower().startswith(("here", "sure", "topic", "section headings")):
            titles.append(t)
    # de-dup, keep order
    seen, out = set(), []
    for t in titles:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out[:max(3, n + 2)] or [topic]


_TERMS_RE = re.compile(r"\*\*\s*key terms\s*:?\s*\*\*\s*(.+)", re.I | re.S)
_PRACT_RE = re.compile(r"\*\*\s*in practice\s*:?\s*\*\*", re.I)


def _split_terms(blob):
    """'term — def; term — def' (or newlines) -> [(term, def), ...]."""
    out = []
    for piece in re.split(r";|\n", blob):
        m = re.match(r"\s*(.+?)\s*[—:\-]\s+(.+)", piece.strip())
        if m:
            term, meaning = m.group(1).strip(" *"), m.group(2).strip()
            if term and meaning:
                out.append((term[:60], meaning[:300]))
    return out[:12]


def section(topic, title, outline_titles, ask_model, source=""):
    """Write one section. Returns {'title', 'body', 'practice', 'terms': [(t, d)]}."""
    prompt = (f"Topic of the whole guide: {topic}\n"
              f"Full outline:\n- " + "\n- ".join(outline_titles) +
              f"\n\nWrite the section: {title}")
    if source:
        prompt += f"\n\nYou may use these notes:\n{source[:4000]}"
    raw = (ask_model(prompt, SECTION_SYS) or "").strip()
    terms = []
    m = _TERMS_RE.search(raw)
    if m:
        terms = _split_terms(m.group(1))
        raw = raw[:m.start()].rstrip()
    practice = ""
    pm = _PRACT_RE.search(raw)
    if pm:
        practice = raw[pm.end():].strip()
        raw = raw[:pm.start()].rstrip()
    return {"title": title, "body": raw.strip(), "practice": practice, "terms": terms}


_Q_RE = re.compile(
    r"Q:\s*(?P<q>.+?)\s*\n"
    r"\s*A\)\s*(?P<a>.+?)\s*\n\s*B\)\s*(?P<b>.+?)\s*\n\s*C\)\s*(?P<c>.+?)\s*\n\s*D\)\s*(?P<d>.+?)\s*\n"
    r"\s*Answer:\s*(?P<ans>[ABCD])\b.*?\n\s*Why:\s*(?P<why>.+?)(?:\n\s*\n|\Z)",
    re.I | re.S)


def quiz(topic, guide_text, ask_model, n=6):
    """Return [{'q', 'options': [4], 'answer': idx, 'explain'}]."""
    prompt = (f"Topic: {topic}\n\nGuide text:\n{guide_text[:8000]}\n\n"
              f"Write {n} questions.")
    raw = ask_model(prompt, QUIZ_SYS) or ""
    items = []
    for m in _Q_RE.finditer(raw):
        opts = [m.group(k).strip() for k in ("a", "b", "c", "d")]
        ans = "ABCD".index(m.group("ans").upper())
        items.append({"q": " ".join(m.group("q").split()), "options": opts,
                      "answer": ans, "explain": " ".join(m.group("why").split())})
    return items[:n]


# ---- assembling the two files --------------------------------------------------------
def to_markdown(topic, sections):
    """Markdown for the Word file: title, sections with an 'In practice' callout and a key-terms
    table. No quiz (the quiz lives only in the HTML, as Ahmed prefers)."""
    out = [f"# {topic}", "", f"*Study guide — {time.strftime('%B %d, %Y')}*", ""]
    for s in sections:
        out.append(f"## {s['title']}")
        out.append("")
        if s["body"]:
            out.append(s["body"])
            out.append("")
        if s["practice"]:
            out.append(f"> **In practice:** {s['practice']}")
            out.append("")
        if s["terms"]:
            out.append("| Term | Meaning |")
            out.append("|---|---|")
            for term, meaning in s["terms"]:
                out.append(f"| {term} | {meaning} |")
            out.append("")
    return "\n".join(out)


def _e(s):
    return html.escape(s or "")


def to_html(topic, sections, quiz_items):
    """A self-contained, themed study-guide page with a clickable quiz. No external files."""
    secs = []
    for i, s in enumerate(sections, 1):
        terms = ""
        if s["terms"]:
            rows = "".join(f"<tr><td>{_e(t)}</td><td>{_e(d)}</td></tr>" for t, d in s["terms"])
            terms = f'<table class="terms"><thead><tr><th>Term</th><th>Meaning</th></tr></thead><tbody>{rows}</tbody></table>'
        practice = f'<div class="practice"><span>In practice</span>{_e(s["practice"])}</div>' if s["practice"] else ""
        body = "".join(f"<p>{_e(p.strip())}</p>" for p in re.split(r"\n\s*\n", s["body"]) if p.strip())
        secs.append(f'<section><h2><span class="num">{i}</span>{_e(s["title"])}</h2>{body}{practice}{terms}</section>')

    qjson = _quiz_json(quiz_items)
    quiz_html = ""
    if quiz_items:
        quiz_html = f'''<section class="quiz"><h2>Check yourself</h2>
<div id="score" class="score" hidden></div><div id="qbox"></div>
<button id="again" class="again" hidden>Try again</button></section>
<script>const QUIZ={qjson};{_QUIZ_JS}</script>'''

    return _HTML_SHELL.format(title=_e(topic), date=time.strftime("%B %d, %Y"),
                             sections="".join(secs), quiz=quiz_html, css=_CSS)


def _quiz_json(items):
    import json
    return json.dumps([{"q": it["q"], "o": it["options"], "a": it["answer"], "e": it["explain"]}
                       for it in items])


# ---- where primers are saved ---------------------------------------------------------
def desktop_dir(home=None):
    home = home or os.path.expanduser("~")
    for cand in (os.path.join(home, "OneDrive", "Desktop"), os.path.join(home, "Desktop")):
        if os.path.isdir(cand):
            return cand
    return os.path.join(home, "Desktop")


def primers_root(home=None):
    return os.path.join(desktop_dir(home), "Learning Primers")


def _slug(title):
    s = re.sub(r"[^\w\s-]", "", title).strip()
    s = re.sub(r"\s+", "_", s)
    return s[:50] or "Study_Guide"


def next_primer_dir(root, title):
    """Make the next numbered subfolder (01_Title, 02_Title, ...). Returns (path, number)."""
    os.makedirs(root, exist_ok=True)
    nums = []
    for name in os.listdir(root):
        m = re.match(r"(\d+)[ _-]", name)
        if m and os.path.isdir(os.path.join(root, name)):
            nums.append(int(m.group(1)))
    n = (max(nums) + 1) if nums else 1
    path = os.path.join(root, f"{n:02d}_{_slug(title)}")
    os.makedirs(path, exist_ok=True)
    return path, n


def build(topic, sections, quiz_items, dest_dir, office_make):
    """Write the .docx and .html into dest_dir. Returns {'docx', 'html', 'folder'}."""
    base = _slug(topic)
    docx_path = os.path.join(dest_dir, base + ".docx")
    html_path = os.path.join(dest_dir, base + ".html")
    office_make(docx_path, to_markdown(topic, sections))
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(to_html(topic, sections, quiz_items))
    return {"docx": docx_path, "html": html_path, "folder": dest_dir}


# ---- HTML template (offline, themed, dark/light) -------------------------------------
_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--fg:#1a2230;--muted:#5b6b7a;--line:#e4e7ec;--accent:#2563eb;--prac:#0e7490;--pracbg:#ecfeff}
@media(prefers-color-scheme:dark){:root{--bg:#0f1420;--card:#171d2b;--fg:#e8ecf4;--muted:#9aa6bd;--line:#273043;--accent:#5b9bff;--prac:#67e8f9;--pracbg:#0b2a33}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.65 system-ui,Segoe UI,Arial,sans-serif;padding:0 0 60px}
.wrap{max-width:860px;margin:0 auto;padding:0 20px}
header{padding:44px 0 26px;border-bottom:3px solid var(--accent);margin-bottom:10px}
h1{font-size:30px;margin:0 0 6px}.date{color:var(--muted);font-size:14px}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 24px;margin:18px 0}
h2{font-size:21px;margin:0 0 12px;display:flex;align-items:center;gap:12px}
.num{display:inline-grid;place-items:center;min-width:30px;height:30px;border-radius:8px;background:var(--accent);color:#fff;font-size:15px}
p{margin:0 0 12px}
.practice{background:var(--pracbg);border-left:4px solid var(--prac);border-radius:8px;padding:12px 16px;margin:14px 0}
.practice span{display:block;font-weight:700;color:var(--prac);font-size:13px;text-transform:uppercase;letter-spacing:.5px;margin-bottom:4px}
table.terms{width:100%;border-collapse:collapse;margin-top:14px;font-size:15px}
table.terms th,table.terms td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
table.terms th{background:var(--bg);width:28%}
.quiz h2{color:var(--accent)}
.q{border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:12px 0}
.q .stem{font-weight:600;margin-bottom:10px}
.opt{display:block;width:100%;text-align:left;border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:8px;padding:10px 12px;margin:6px 0;cursor:pointer;font:inherit}
.opt:hover{border-color:var(--accent)}
.opt.right{border-color:#16a34a;background:#16a34a22}.opt.wrong{border-color:#dc2626;background:#dc262622}
.why{font-size:14px;color:var(--muted);margin-top:8px}
.score{font-size:18px;font-weight:700;margin:10px 0}
.again{background:var(--accent);color:#fff;border:0;border-radius:8px;padding:10px 18px;font:inherit;cursor:pointer}
"""

_QUIZ_JS = r"""
let done=0,right=0;const box=document.getElementById('qbox');
function render(){box.innerHTML='';done=0;right=0;
document.getElementById('score').hidden=true;document.getElementById('again').hidden=true;
QUIZ.forEach((q,qi)=>{const d=document.createElement('div');d.className='q';
const s=document.createElement('div');s.className='stem';s.textContent=(qi+1)+'. '+q.q;d.appendChild(s);
q.o.forEach((opt,oi)=>{const b=document.createElement('button');b.className='opt';b.textContent=String.fromCharCode(65+oi)+') '+opt;
b.onclick=()=>pick(d,q,oi,b);d.appendChild(b);});
const w=document.createElement('div');w.className='why';w.hidden=true;d.appendChild(w);box.appendChild(d);});}
function pick(d,q,oi,btn){if(d.dataset.ans)return;d.dataset.ans=1;done++;
const opts=d.querySelectorAll('.opt');opts[q.a].classList.add('right');
if(oi===q.a){right++;}else{btn.classList.add('wrong');}
const w=d.querySelector('.why');w.textContent=(oi===q.a?'Correct. ':'Not quite. ')+q.e;w.hidden=false;
if(done===QUIZ.length){const sc=document.getElementById('score');sc.textContent='Score: '+right+' / '+QUIZ.length;sc.hidden=false;
document.getElementById('again').hidden=false;}}
document.getElementById('again').onclick=render;render();
"""

_HTML_SHELL = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — Study Guide</title><style>{css}</style></head>
<body><div class="wrap">
<header><h1>{title}</h1><div class="date">Study guide — {date}</div></header>
{sections}
{quiz}
</div></body></html>"""
