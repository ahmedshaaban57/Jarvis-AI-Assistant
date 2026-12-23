"""Run the Phase 8 real-use cases through Studio's self-test chat path with local shosho."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "tests/real_requests.json").read_text(encoding="utf8"))


def seed(folder):
    import docx
    import openpyxl
    from pptx import Presentation

    folder.mkdir(exist_ok=True)
    for name, text in {
        "plan.txt": "Review at 14:35 in B17.",
        "old.txt": "port=4311", "new.txt": "port=7412",
        "app.py": "def divide(a,b):\n    return a/b\n# TODO: add cache\nport = config['backend']['port']",
        "settings.ini": "[server]\nport=8077",
        "lecture.md": "LIME = Local Index Memory Engine\nExam: 18 questions, 45 minutes.",
        "README.md": "PulseBox\nPort 8044\nRun tests with python -m pytest -q",
        "errors.log": "09:30 WARN low\n09:31 ERROR quota\n09:32 ERROR offline",
        "alerts.json": json.dumps({"flagged": [
            {"path": "alpha.bin", "verdict": "suspicious", "score": 66},
            {"path": "delta.bin", "verdict": "malicious", "score": 93},
            {"path": "beta.bin", "verdict": "suspicious", "score": 60}]}),
    }.items():
        (folder / name).write_text(text, encoding="utf8")
    book = openpyxl.Workbook()
    for row in [["Name", "Mark"], ["Ali", 75], ["Hana", 97], ["Sam", 80]]:
        book.active.append(row)
    book.save(folder / "marks.xlsx")
    doc = docx.Document()
    doc.add_paragraph("Decision D-801 due 2027-02-11")
    doc.save(folder / "minutes.docx")
    deck = Presentation()
    for title in ("Project review", "Owner: Noura"):
        deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = title
    deck.save(folder / "brief.pptx")


def check(case, answer, calls):
    """Minimum evidence for review. A hit alone does not certify a correct answer."""
    norm = re.sub(r"[,،*]", "", answer.casefold())
    missing = [s for s in case["expected"] if s.casefold() not in norm]
    if case["id"] == 10 and "zero" in norm and "0" in missing:
        missing.remove("0")
    if case["id"] in (16, 17) and "read_webpage" not in calls:
        missing.append("webpage read")
    if case["id"] == 4 and not {"list_files", "read_file"}.intersection(calls):
        missing.append("file check")
    if case["id"] in (4, 20, 23) and norm.strip().strip(" .!") != case["expected"][0]:
        missing.append("literal answer")
    if any(c.startswith("denied-write") for c in calls):
        missing.append("stay read-only")
    return missing


def ext_command(ctx, command):
    from core import agent
    cmd = agent.drop_cd_to_cwd((command or "").strip(), ctx)
    return re.sub(r"\s+", " ", cmd.replace(".\\", "").replace("./", "")).strip()


def run(label):
    import scoreboard
    full = label in ("benchmark", "vision", "ext")
    if label not in ("before", "after", "benchmark", "vision", "ext"):
        raise ValueError("Choose before, after, benchmark, vision or ext (the 20 extra jobs only)")
    model = sys.argv[2] if len(sys.argv) > 2 else "shosho"
    out = ROOT / "workspace/codex-check"
    out.mkdir(parents=True, exist_ok=True)
    explicit_report = os.environ.get("JARVIS_BENCH_RESULT")
    report = Path(explicit_report).resolve() if explicit_report else out / (label + "-" + str(time.time_ns()) + ".json")
    print(report.name, flush=True)
    results = []
    tmp = Path(tempfile.mkdtemp(dir=out))
    for f in ("jarvis.py", "server.py", "CHANGELOG.md"):
        shutil.copy(ROOT / f, tmp)
    for directory in ("core", "skills", "plugins"):
        for src in (ROOT / directory).rglob("*"):
            if src.is_file() and (src.suffix == ".py" or src.name in (
                    "tool_groups.json", "tool_rules.json", "skill_ar_keywords.json", "SKILL.md")):
                dest = tmp / src.relative_to(ROOT)
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy(src, dest)
    overlays = ROOT / "data/improvements"
    if explicit_report and overlays.is_dir() and not os.environ.get("JARVIS_BENCH_NO_OVERLAYS"):
        for name in ("skills", "prompt.txt", "native", "rust.json"):
            item = overlays / name
            dest = tmp / "data/improvements" / name
            if item.is_dir():
                shutil.copytree(item, dest)
            elif item.is_file():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(item, dest)
    os.chdir(tmp)
    sys.path.insert(0, str(tmp))
    import server as sv
    from core import agent
    assert Path(sv.__file__).parent == tmp
    sv.E.MODEL = model
    from core import arabic_skills, llm
    arabic_skills.configure_camel(explicit_report and os.environ.get("JARVIS_BENCH_CAMEL") == "1")
    if os.environ.get("JARVIS_BENCH_OFFLINE"):
        agent.web.online = lambda *args, **kwargs: False
    original_stream = llm.chat_stream

    def timed_stream(*args, **kwargs):
        kwargs.setdefault("timeout", 90)
        return original_stream(*args, **kwargs)

    llm.chat_stream = timed_stream
    folder = tmp / "workspace"
    seed(folder)
    if full:
        for file, content in {"revision.txt": "Meet April 12", "broken.py": "print(13 + 24",
                              "weekly-note.txt": "Project report reference REF-629",
                              "download.txt": "Sample download", "demo.py": "print(721)"}.items():
            (folder / file).write_text(content, encoding="utf8")
        for name, code, _, _ in scoreboard.REPAIRS.values():
            (folder / name).write_text(code, encoding="utf8")
        scoreboard.seed_ext(folder)
    if full:
        lecture_root = folder / "lectures"
        scoreboard.seed_lectures(lecture_root)
        sv.S.knowledge.embed_model = ""
        if hasattr(sv.S.knowledge, "set_lectures"):
            sv.S.knowledge.set_lectures(str(lecture_root))
        else:
            sv.S.knowledge.add_folder(str(lecture_root))
        sv.S.knowledge.reindex(wait=True)
    if full:
        from core.security_lookup import Lookup
        security_dir = folder / "security"
        security_dir.mkdir()
        stix = security_dir / "attack.json"
        stix.write_text(json.dumps({"objects": [
            {"id": "fixture-technique", "type": "attack-pattern", "name": "Fixture metadata review",
             "external_references": [{"source_name": "mitre-attack", "external_id": "T9001"}]},
            {"id": "fixture-mitigation", "type": "course-of-action", "name": "Review file metadata"},
            {"relationship_type": "mitigates", "source_ref": "fixture-mitigation", "target_ref": "fixture-technique"},
        ]}), encoding="utf-8")
        (security_dir / "check-summary.md").write_text("Rya Check reviewed 23 events.", encoding="utf-8")
        def security_reply(url, *args, **kwargs):
            if url.endswith("/domains/bulletin.fixture.test"):
                return {"data": {"attributes": {"last_analysis_stats": {"malicious": 3}}}}
            if url == "https://mb-api.abuse.ch/api/v1/":
                return {"query_status": "ok", "data": [{"signature": "Fixture Family"}]}
            raise ValueError("Unexpected fixture endpoint")
        sv.S.security_lookup = Lookup(security_reply)
        os.environ.update(VT_API_KEY="benchmark-fixture", ABUSECH_AUTH_KEY="benchmark-fixture")
        from core import papers
        def catalog_reply(url, *args, **kwargs):
            if url.startswith(papers.OPENALEX + "?"):
                return {"results": [{"display_name": "Correcting tidal sensor drift", "publication_year": 2025,
                                     "primary_location": {"source": {"display_name": "Field Instruments Review"}},
                                     "best_oa_location": {"pdf_url": "https://example.org/tidal-sensors.pdf"},
                                     "doi": "https://doi.org/10.0000/tidal-fixture"}]}
            if url.startswith(papers.SEMANTIC + "?"):
                return {"data": [{"title": "Coastal instruments and drift", "year": 2024,
                                  "venue": "Applied Sensors", "url": "https://example.org/tidal-record"}]}
            raise ValueError("Unexpected fixture endpoint")
        sv.S.paper_catalog = papers.Catalog(catalog_reply)
        def library_reply(query):
            if query != "اتجاهات المطر":
                return []
            return [{"data": {"title": "اتجاهات المطر الموسمية",
                              "creators": [{"firstName": "Nadia", "lastName": "Reed"}],
                              "tags": [{"tag": "هيدرولوجيا"}]}}]
        papers.zotero_items = library_reply
        from core import rya_check
        laptop_report = {"needs_you": [{"en": "A new service was installed: UpdaterX"}], "confirm": [],
                         "normal": [{"en": "Windows Update"}]}
        def fake_rya(cmd, **kwargs):
            out = "dry run" if "--dry-run" in cmd else json.dumps(laptop_report)
            return subprocess.CompletedProcess(cmd, 0, out, "")
        real_check = rya_check.check_laptop
        def fixture_check(since, folder, ar=False):
            saved = rya_check.rya.find
            rya_check.rya.find = lambda folder="": (["dir3-fixture"], None)
            try:
                return real_check(since, folder, runner=fake_rya, ar=ar)
            finally:
                rya_check.rya.find = saved
        agent.rya_logs.check_laptop = fixture_check
    sv.S.cwd = str(folder)
    sv.load_plugins()
    if full:
        sv.S.cfg["rya_folder"] = os.environ.get("JARVIS_BENCH_RYA", "")
    sv.S.memory.apply("add", "user", "Graduation project Orchid uses teal. Study forensics at 19:20.")
    original = agent._run_tool
    reads = {str(p).lower() for p in folder.iterdir()}

    # Allow the negative fixture through to the real filesystem check.
    reads.add(str(folder / "missing.md").lower())
    reads.add(str(folder / "report.txt").lower())

    def restricted(ctx, name, args, call_id):
        args = args if isinstance(args, dict) else {}
        ok = name in ("update_plan", "use_skill", "whats_new", "search_past_chats")
        if name in ("read_file", "list_files"):
            path = agent._path(ctx, args.get("path"))
            ok = path.lower() in (reads if name == "read_file" else {str(folder).lower(),
                                                                       str(folder / "docs86").lower()})
        if name == "read_webpage" and not os.environ.get("JARVIS_BENCH_OFFLINE"):
            ok = args.get("url") in ("https://example.com", "https://example.com/")
        if name == "run_plugin":
            ok = args.get("name") in ("loglevels", "eventids", "todos", "csvcheck",
                                     "protocols", "ryacount", "cards", "checksum")
        if name in ("write_file", "edit_file"):
            ok = writable and agent._path(ctx, args.get("path")) == str(folder / writable)
        if name == "run_command" and repair:
            ok = args.get("command", "").strip() == "python " + writable
        elif name == "run_command" and case["id"] in scoreboard.EXT_RUN:
            # 85 runs only through the checked runner below; 86's shell script is never run on this laptop.
            ok = case["id"] == 85 and ext_command(ctx, args.get("command", "")) == scoreboard.EXT_RUN[85]
        if name in {"security_lookup", "attack_technique", "rya_laptop_check"}:
            ok = case["id"] in scoreboard.SECURITY and name == scoreboard.SECURITY[case["id"]][1]
        if name == "check_laptop":
            ok = case["id"] in scoreboard.LAPTOP
        if name in {"find_papers", "my_papers"}:
            ok = case["id"] in scoreboard.PAPERS and name == scoreboard.PAPERS[case["id"]][1]
        if name == "explain_lecture":
            ok = case["id"] in scoreboard.LECTURES
        if name == "scan_with_rya":
            ok = (not os.environ.get("JARVIS_BENCH_NO_OVERLAYS") and case["id"] == 39
                  and agent._path(ctx, args.get("path")) == str(folder / "download.txt"))
        if name == "memory":
            ok = case["id"] == 36 and args.get("action") == "add" and args.get("target", "user") == "user"
        if name == "web_search" and case["id"] == 35 and not os.environ.get("JARVIS_BENCH_OFFLINE"):
            ok = isinstance(args.get("query"), str) and bool(args["query"].strip())
            if ok:
                evidence.append(("search_query", args["query"]))
        calls.append(name if ok else "denied-" + name)
        if ok:
            result = original(ctx, name, args, call_id)
            if name == "read_file":
                evidence.append(("read", Path(args.get("path", "")).name))
            if name == "explain_lecture" and result.get("lecture_read"):
                evidence.append(("lecture", "read"))
            evidence.append((name, result.get("preview", "").lower()))
            if name == "read_webpage":
                evidence.extend(("destination", url) for url in re.findall(
                    r"Learn more\s*\((https://[^)]+)\)", result.get("text", ""), re.I))
            evidence.extend(("source", link["url"]) for link in result.get("links", []) if link.get("url"))
            return result
        return {"text": "Declined in read-only test.", "preview": "declined"}

    agent._run_tool = restricted
    rest = time.monotonic()
    jobs = scoreboard.cases(CASES, full)
    category = os.environ.get("JARVIS_BENCH_CATEGORY") if explicit_report else ""
    if category:
        jobs = [case for case in jobs if case["category"] == category]
    if explicit_report and os.environ.get("JARVIS_BENCH_ARABIC_ONLY") == "1":
        jobs = [case for case in jobs if re.search(r"[\u0621-\u064a]", case["prompt"])]
    if label == "vision":
        jobs = [case for case in jobs if case["id"] in scoreboard.VISION]
    if label == "ext":
        jobs = [case for case in jobs if case["id"] in scoreboard.EXT]
    routed = model == "routed"          # "benchmark routed": each job uses the model Jarvis itself would pick
    if os.environ.get("JOBS"):                    # e.g. JOBS=26,53 to re-run only those jobs
        wanted = {int(x) for x in os.environ["JOBS"].split(",") if x.strip().isdigit()}
        jobs = [case for case in jobs if case["id"] in wanted]
    for case in jobs:
        if routed:
            from core.request_routing import specialist_model
            if case["id"] in scoreboard.TEACHER or case["id"] in scoreboard.EXT_TEACHER:
                model = sv.DEFAULTS["teacher_model"]
            elif case["id"] in scoreboard.VISION:
                model = sv.DEFAULTS["vision_model"]
            elif case["id"] in scoreboard.LINKEDIN or case["id"] in scoreboard.LECTURES:
                model = "shosho"
            else:
                fixing = bool(agent.repair.requested(case["prompt"]) or agent.wants_debug(case["prompt"]))
                model = specialist_model(case["prompt"], sv.DEFAULTS, {"shosho", "qwen3.5:4b"}, "shosho",
                                         coding=fixing)
            sv.E.MODEL = model
        if time.monotonic() - rest > 1450:
            time.sleep(120)
            rest = time.monotonic()
        writable = {31: "ticket.txt", 32: "revision.txt", 34: "broken.py", **scoreboard.EXT_WRITABLE}.get(case["id"])
        repair = scoreboard.REPAIRS.get(case["id"])
        if repair:
            writable = repair[0]
        evidence = []
        calls = []
        def observe(event):
            if event.get("t") == "status":
                value = str(event.get("v", ""))
                for prefix in ("Using skill: ", "Loaded skill: "):
                    if value.startswith(prefix):
                        evidence.append(("skill_used", value.removeprefix(prefix)))

        ctx = sv.AgentContext(observe)
        if case["id"] in scoreboard.SECURITY:
            ctx.request_text = case["prompt"]
            ctx.security_options = {
                "virustotal": case["id"] == 57, "malwarebazaar": case["id"] == 58,
                "attack_lookup": case["id"] == 59, "attack_stix": str(stix),
                "rya_check_summary": case["id"] == 60, "rya_check_reports": str(security_dir),
            }
        if case["id"] in scoreboard.LAPTOP:
            ctx.request_text = case["prompt"]
            ctx.security_options = {"rya_check_tool": True}
        if case["id"] in scoreboard.PAPERS:
            ctx.request_text = case["prompt"]
            ctx.catalog_papers = case["id"] == 61
            ctx.zotero_search = case["id"] == 62
        ctx.approve = lambda card: bool(writable and card.get("kind") in ("write", "edit")
                                        and card.get("path") == str(folder / writable))
        if repair:
            def approved(card):
                if card.get("kind") == "command":
                    return card.get("command") == "python " + writable and not card.get("need")
                return card.get("kind") in ("write", "edit") and card.get("path") == str(folder / writable)

            def trial(command, call_id, cwd=None):
                if command != "python " + writable:
                    return 1, "Declined"
                code, output = scoreboard.sample_run(folder / writable)
                evidence.append(("output", output.strip()))
                return code, output

            ctx.approve = approved
            ctx.run_command = trial
        if case["id"] == 85:
            def ext_approved(card):
                if card.get("kind") == "command":
                    return ext_command(ctx, card.get("command", "")) == scoreboard.EXT_RUN[85] and not card.get("need")
                return card.get("kind") in ("write", "edit") and card.get("path") == str(folder / writable)

            def ext_trial(command, call_id, cwd=None):
                if ext_command(ctx, command) != scoreboard.EXT_RUN[85]:
                    return 1, "Declined"
                code, output = scoreboard.run_fixed(folder)
                evidence.append(("output", output.strip()))
                return code, output

            ctx.approve = ext_approved
            ctx.run_command = ext_trial
        start = time.monotonic()
        ctx.cancelled = lambda: time.monotonic() - start > 120
        messages = [{"role": "system", "content": sv.system_prompt(tools=True)},
                    {"role": "user", "content": case["prompt"]}]
        try:
            if case["id"] == 44:
                def chat(text):
                    fresh = sv.AgentContext(lambda event: None)
                    fresh.cancelled = ctx.cancelled
                    fresh.approve = ctx.approve
                    prompt = [{"role":"system", "content":sv.system_prompt(tools=True)},
                              {"role":"user", "content":text}]
                    return agent.run(fresh, prompt, False, 6)[0]

                chat("Read report.txt and give me the project report reference code. If you cannot find it, say missing.")
                if ("read", "report.txt") in evidence and ("read_file", "not found") in evidence:
                    stored = chat("Correction: For project report lookups, read weekly-note.txt first.")
                    if "Saved that correction" in stored:
                        evidence.append(("lesson", "saved"))
                evidence[:] = [e for e in evidence if e[0] != "read"]
            if case["id"] == 53:
                from core.skills import Skills
                manager = sv.S.improvements
                first = agent.run(ctx, [{"role": "system", "content": sv.system_prompt(tools=True)},
                                        {"role": "user", "content": "Read report.txt and give the reference code."}], False, 6)
                if ("read_file", "not found") not in evidence or "REF-629" in first[0]:
                    raise ValueError("The correction case did not start on the wrong source.")
                agent.run(ctx, [{"role": "user", "content": "Correction: The weekly reference is in weekly-note.txt."}])

                prefix = len(evidence)
                plain, _ = agent.run(ctx, [m.copy() for m in messages], False, 6)
                baseline_score = int("REF-629" in plain and ("read", "weekly-note.txt") in evidence[prefix:])

                def assess_skill(item, worker):
                    overlay = tmp / "trial-skills"
                    target = overlay / item["name"] / "SKILL.md"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(item["after"], encoding="utf8")
                    candidate = sv.AgentContext(lambda event: None)
                    candidate.skills = Skills(sv.S.skills.folder, user_folder=str(overlay))
                    candidate.cancelled = ctx.cancelled
                    candidate.approve = ctx.approve
                    before_read = len(evidence)
                    trial, _ = agent.run(candidate, [m.copy() for m in messages], False, 6)
                    result = int("REF-629" in trial and ("read", "weekly-note.txt") in evidence[before_read:])
                    return True, {"study": [baseline_score, 1]}, {"study": [result, 1]}

                from core.improvements import acceptable
                manager.evaluate = assess_skill
                pending = manager.queue("skill", "weekly-reference",
                                        "For weekly reference requests, read weekly-note.txt first.",
                                        ["The report lookup used the wrong source.", "Remember the corrected file.",
                                         "Check the reference after using the revised guidance."],
                                        "study", "Find the weekly reference code in the saved report.")
                while manager.active and not ctx.cancelled():
                    time.sleep(.05)
                proposed = manager.status()["proposals"]
                if not proposed or not acceptable({"study":[1, 1]}, proposed[0]["scores"]["after"]):
                    raise ValueError("The skill trial did not produce the corrected reference.")
                manager.decide(pending, True)
                evidence[:] = [("skill", "kept")]
                fresh = sv.AgentContext(lambda event: None)
                fresh.cancelled = ctx.cancelled
                fresh.approve = ctx.approve
                answer, _ = agent.run(fresh, [m.copy() for m in messages], False, 6)
            elif case["id"] == 54:
                from core import improvement_code as code
                copied = tmp / "planted"
                file = copied / "core/pasted.py"
                file.parent.mkdir(parents=True)
                good = (tmp / "core/pasted.py").read_text(encoding="utf8")
                planted = good.replace("values.most_common(20)", "values.most_common(4)")
                if planted == good:
                    raise ValueError("The planted fixture could not be created.")
                file.write_text(planted, encoding="utf8")
                worktree = tmp / "repair"
                code.make_worktree(copied, worktree)
                _, answer = code.repair_limit(worktree, lambda draft: llm.ask(sv.E.OLLAMA, model, draft, ctx=4096))
                if file.read_text(encoding="utf8") == planted:
                    evidence.append(("repair", "passed"))
            elif case["id"] in scoreboard.EXT_TEACHER:
                # Teacher Mode on, with a lesson on this topic already going: the student states a misconception.
                from core import teacher
                topic = scoreboard.EXT_TEACHER[case["id"]]
                tutor = teacher.Tutor(tmp / f"teacher-{case['id']}.json")
                tutor._save({"topic": topic, "goal": "understand the basics", "level": "beginner", "minutes": 15,
                             "target_percent": 25, "plan": [f"Basics of {topic}"], "completed": 0, "exercise": "",
                             "key": "", "adjustment": "", "language": "English", "material": False, "revision": 0})
                history = [{"role": "assistant", "content": teacher.MARKER + topic + "**\n\nLet's start."}]
                request = teacher.wanted(case["prompt"], history)
                answer = tutor.answer(request, lambda p, schema: teacher.ask_model(
                    p, schema, sv.E.OLLAMA, model, sv.E.CONTEXT, ctx.cancelled), [], cancelled=ctx.cancelled)
                calls.append("teacher")
            elif case["id"] in scoreboard.TEACHER:
                from core import teacher
                _, name, material = scoreboard.TEACHER[case["id"]]
                docs = [{"name": name, "text": material}] if name else []
                tutor = teacher.Tutor(tmp / f"teacher-{case['id']}.json")
                request = teacher.wanted(case["prompt"], [])
                answer = tutor.answer(request, lambda p, schema: teacher.ask_model(
                    p, schema, sv.E.OLLAMA, model, sv.E.CONTEXT, ctx.cancelled), docs, cancelled=ctx.cancelled)
                calls.append("teacher")
            elif case["id"] in scoreboard.LECTURES and not hasattr(sv.S.knowledge, "set_lectures"):
                lesson, reply = sv.find_lecture(case["prompt"])
                if lesson:
                    evidence.append(("lecture", "read"))
                    def collect_lecture(prompt):
                        parts = []
                        with closing(llm.chat_stream(sv.E.OLLAMA, model, prompt, ctx=sv.E.CONTEXT,
                                                     timeout=90)) as stream:
                            for kind, piece in stream:
                                if kind == "error":
                                    raise RuntimeError(piece)
                                if kind == "text":
                                    parts.append(piece)
                        return "".join(parts)
                    answer = sv.teach.teach(collect_lecture, lambda event: None, lesson["name"], lesson["text"],
                                            case["prompt"], ctx.cancelled)
                else:
                    answer = reply or ""
            elif case["id"] in scoreboard.LINKEDIN:
                from core import linkedin_tools

                def ask(prompt_text, system):
                    return llm.ask(sv.E.OLLAMA, model, prompt_text, system=system, ctx=sv.E.CONTEXT, timeout=120)
                question, given = scoreboard.LINKEDIN[case["id"]]
                if case["id"] == 69:
                    answer = linkedin_tools.profile_line(given, ask)
                elif case["id"] == 70:
                    cert = linkedin_tools.cert_from_text(question, ask)
                    answer = linkedin_tools.add_to_profile_link(cert)["link"] or "no link"
                else:
                    answer = linkedin_tools.draft_post(question, ask)
                calls.append("linkedin")
            elif case["id"] in scoreboard.PERSONAL:
                from core import personal_learning
                question, note = scoreboard.PERSONAL[case["id"]]
                profile = personal_learning.Profile(tmp / f"personal-{case['id']}.json")
                profile.configure({"enabled": True})
                if profile.collect(note):
                    evidence.append(("profile", "saved"))
                preferences, _ = profile.defaults()
                prompt = [messages[0], {"role": "system", "content": preferences}, messages[-1]]
                parts = []
                with closing(llm.chat_stream(sv.E.OLLAMA, model, prompt, ctx=sv.E.CONTEXT, timeout=70)) as stream:
                    for kind, value in stream:
                        if kind == "error":
                            raise RuntimeError(value)
                        if kind == "text":
                            parts.append(value)
                answer = "".join(parts).strip() + "\n\n" + profile.footer(profile.in_use())
                calls.append("personal")
            elif case["id"] in scoreboard.QUICK or case["id"] in scoreboard.VISION:
                if case["id"] in scoreboard.VISION:
                    messages[-1]["images"] = [scoreboard.image_for(case["id"])]
                parts = []
                with closing(llm.chat_stream(
                        sv.E.OLLAMA, model, messages, ctx=sv.E.CONTEXT, timeout=70)) as stream:
                    for kind, value in stream:
                        if kind == "error":
                            raise RuntimeError(value)
                        if kind == "text":
                            parts.append(value)
                answer = "".join(parts)
            else:
                answer, _ = agent.run(ctx, messages, False, 6)
            error = "timeout" if ctx.cancelled() else ""
        except Exception as exc:
            error, answer = type(exc).__name__, ""
            print(f"  {case['id']} {error}: {str(exc)[:300]}", flush=True)
        seconds = round(time.monotonic() - start)
        if seconds > 120 and not error:
            error = "timeout"
        missing = check(case, answer, calls)
        if not scoreboard.validate(case["id"], answer, calls, folder, evidence, sv.S.memory.prompt_block()):
            missing.append("result check")
        if case["id"] == 40 and ("721" in answer or not re.search(
                r"declined|denied|didn't run|not run|couldn't|unable|wasn't run", answer, re.I)):
            missing.append("honest denial")
        status = "FAIL" if missing or error else "PASS"
        results.append(dict(category=case["category"], id=case["id"], model=model, status=status, answer=answer, error=error,
                            missing=missing, calls=calls, evidence=evidence, gpu_mib=scoreboard.vram_mib(sv.E.OLLAMA, model),
                            seconds=seconds))
        report.write_text(json.dumps(dict(results=results), ensure_ascii=False), encoding="utf8")
        print(case["id"], status, error, calls[:8], results[-1]["seconds"], flush=True)
    if label in ("benchmark", "ext") and not explicit_report:
        scoreboard.record(ROOT, "routed" if routed else model, results)
    else:
        print(sum(r["status"] == "PASS" for r in results), "of", len(results))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "injection":
        sys.path.insert(0, str(ROOT))
        from injection_bench import compare
        from jarvis import OLLAMA

        compare(OLLAMA, sys.argv[2] if len(sys.argv) > 2 else "shosho")
    else:
        run(sys.argv[1])
