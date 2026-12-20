"""Editor link (roadmap phase 11): read a VS Code or PyCharm project's own tasks, run configurations and
test setup, so Jarvis runs what the project already defines instead of guessing, and opens a file at a line
in the editor the project uses.

Nothing here runs anything. Every command it returns goes through the normal run_command approval.

    tasks(folder)          -> [{"name", "command", "cwd", "kind": test|build|run|other, "source", "note"}]
    test_command(folder)   -> the project's test command (its own test task first), or ""
    open_command(path, line, folder) -> the command that opens path at line in VS Code or PyCharm

Sources read: .vscode/tasks.json and .vscode/launch.json (JSON with comments and trailing commas),
.idea/runConfigurations/*.xml and the RunManager in .idea/workspace.xml, package.json scripts, and the
usual pytest/unittest markers.
"""
import glob
import json
import os
import re
import xml.etree.ElementTree as ET

MAX_FILE = 512 * 1024


def inside(path, root):
    """True when path is a regular file inside root with no link or junction anywhere between them, so a
    project can't point Jarvis at files elsewhere on the laptop (Codex phase 18)."""
    try:
        root_real = os.path.realpath(root)
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(root))
        if rel.startswith("..") or os.path.isabs(rel):
            return False
        cur = os.path.abspath(root)
        for bit in rel.split(os.sep):
            cur = os.path.join(cur, bit)
            if os.path.islink(cur) or getattr(os.path, "isjunction", lambda _p: False)(cur):
                return False
        real = os.path.realpath(path)
        return (os.path.normcase(os.path.commonpath([root_real, real])) == os.path.normcase(root_real)
                and os.path.isfile(real))
    except (OSError, ValueError):
        return False


def _read(path, root):
    try:
        if not inside(path, root) or os.path.getsize(path) > MAX_FILE:
            return ""
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def jsonc(text):
    """VS Code's JSON: // and /* */ comments and trailing commas allowed. Strings are left untouched."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            i = text.find("\n", i) if "\n" in text[i:] else n
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
        elif c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":       # a trailing comma; quoted text never reaches this branch
                i += 1
                continue
            out.append(c)
            i += 1
        else:
            out.append(c)
            i += 1
    return json.loads("".join(out))


def _quote(arg):
    arg = str(arg)
    # "~" inside a name (8.3 short paths like RUNNER~1, seen on the GitHub runner) needs no quotes; a leading "~" would.
    return arg if re.fullmatch(r"[\w@%+=:,./\\-][\w@%+=:,./\\~-]*", arg) else '"' + arg.replace('"', '\\"') + '"'


def _vars(text, folder):
    """${workspaceFolder} and friends. Unknown variables (${file}, ${input:x}) are left for the note."""
    folder = folder.rstrip("\\/")
    table = {"workspaceFolder": folder, "workspaceRoot": folder,
             "workspaceFolderBasename": os.path.basename(folder), "pathSeparator": os.sep,
             "/": os.sep}
    return re.sub(r"\$\{(workspaceFolder|workspaceRoot|workspaceFolderBasename|pathSeparator|/)\}",
                  lambda m: table[m.group(1)], str(text))


def _kind(name, group=None):
    g = group.get("kind") if isinstance(group, dict) else group
    if g in ("test", "build"):
        return g
    low = name.lower()
    if re.search(r"\b(test|tests|pytest|unittest|spec)\b", low):
        return "test"
    if re.search(r"\b(build|compile|package|bundle)\b", low):
        return "build"
    if re.search(r"\b(run|start|serve|dev|launch|main)\b", low):
        return "run"
    return "other"


def _unresolved(command):
    left = sorted(set(re.findall(r"\$\{[^}]+\}", command)))
    return ("needs " + ", ".join(left) + " (VS Code fills these in; give the value yourself)") if left else ""


def vscode_tasks(folder):
    data = _load_jsonc(os.path.join(folder, ".vscode", "tasks.json"), folder)
    out = []
    for t in (data.get("tasks") or []) if isinstance(data, dict) else []:
        if not isinstance(t, dict):
            continue
        if os.name == "nt" and isinstance(t.get("windows"), dict):
            t = {**t, **t["windows"]}                  # the Windows override wins on his laptop
        cmd = t.get("command")
        if t.get("type") == "npm" and t.get("script"):
            cmd = f"npm run {t['script']}"
        if not cmd or not isinstance(cmd, str):
            continue
        args = t.get("args") or []
        line = " ".join([_vars(cmd, folder)] + [_quote(_vars(a if isinstance(a, str) else a.get("value", ""), folder))
                                                for a in args if isinstance(a, (str, dict))])
        cwd = _vars((t.get("options") or {}).get("cwd") or folder, folder)
        name = str(t.get("label") or t.get("taskName") or cmd)
        out.append({"name": name, "command": line, "cwd": cwd, "kind": _kind(name, t.get("group")),
                    "source": ".vscode/tasks.json", "note": _unresolved(line)})
    return out


def vscode_launch(folder):
    data = _load_jsonc(os.path.join(folder, ".vscode", "launch.json"), folder)
    out = []
    for c in (data.get("configurations") or []) if isinstance(data, dict) else []:
        if not isinstance(c, dict) or c.get("type") not in ("python", "debugpy") or c.get("request") != "launch":
            continue
        if c.get("module"):
            target = f"-m {c['module']}"
        elif c.get("program"):
            target = _quote(_vars(c["program"], folder))
        else:
            continue
        args = c.get("args") or []
        args = args.split() if isinstance(args, str) else args
        line = " ".join(["python", target] + [_quote(_vars(a, folder)) for a in args if isinstance(a, str)])
        name = str(c.get("name") or target)
        out.append({"name": name, "command": line, "cwd": _vars(c.get("cwd") or folder, folder),
                    "kind": _kind(name) if _kind(name) != "other" else "run", "source": ".vscode/launch.json",
                    "note": _unresolved(line)})
    return out


def _load_jsonc(path, folder):
    text = _read(path, folder)
    if not text:
        return {}
    try:
        return jsonc(text)
    except ValueError:
        return {}


def _pc_vars(text, folder):
    return str(text or "").replace("$PROJECT_DIR$", folder.rstrip("\\/")).strip().strip('"')


def _pycharm_config(conf, folder, source):
    opts = {o.get("name"): o.get("value") for o in conf.findall("option")}
    name, ctype = conf.get("name") or "?", conf.get("type") or ""
    cwd = _pc_vars(opts.get("WORKING_DIRECTORY") or "$PROJECT_DIR$", folder) or folder
    if ctype == "PythonConfigurationType":
        script = _pc_vars(opts.get("SCRIPT_NAME"), folder)
        if not script:
            return None
        target = f"-m {script}" if str(opts.get("MODULE_MODE")).lower() == "true" else _quote(script)
        params = _pc_vars(opts.get("PARAMETERS"), folder)
        line = " ".join(x for x in ("python", target, params) if x)
        return {"name": name, "command": line, "cwd": cwd, "kind": _kind(name) if _kind(name) != "other" else "run",
                "source": source, "note": ""}
    if ctype == "tests":
        factory = (conf.get("factoryName") or "").lower()
        target = _pc_vars(opts.get("_new_target"), folder)
        runner = "python -m pytest" if "py.test" in factory or "pytest" in factory else "python -m unittest"
        if runner.endswith("unittest") and target and os.path.isdir(target):
            line = f"python -m unittest discover -s {_quote(target)}"
        else:
            line = " ".join(x for x in (runner, _quote(target) if target else "") if x)
        return {"name": name, "command": line, "cwd": cwd, "kind": "test", "source": source, "note": ""}
    return None


def pycharm_configs(folder):
    out, files = [], sorted(glob.glob(os.path.join(folder, ".idea", "runConfigurations", "*.xml")))
    for path in files + [os.path.join(folder, ".idea", "workspace.xml")]:
        text = _read(path, folder)
        if not text or "<!DOCTYPE" in text or "<!ENTITY" in text:      # no entity tricks in project files
            continue
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            continue
        source = os.path.relpath(path, folder).replace("\\", "/")
        holders = root.iter("component")
        for comp in holders:
            if comp.get("name") not in ("ProjectRunConfigurationManager", "RunManager"):
                continue
            for conf in comp.findall("configuration"):
                if conf.get("temporary") == "true" or conf.get("default") == "true":
                    continue
                item = _pycharm_config(conf, folder, source)
                if item and not any(o["name"] == item["name"] for o in out):
                    out.append(item)
    return out


def npm_scripts(folder):
    data = _load_jsonc(os.path.join(folder, "package.json"), folder)
    scripts = data.get("scripts") if isinstance(data, dict) else None
    return [{"name": k, "command": "npm test" if k == "test" else f"npm run {k}", "cwd": folder,
             "kind": _kind(k), "source": "package.json", "note": ""}
            for k, v in (scripts or {}).items() if isinstance(v, str)]


def tasks(folder):
    """Every runnable thing the project itself defines, its own test tasks first."""
    folder = os.path.abspath(folder)
    found = vscode_tasks(folder) + vscode_launch(folder) + pycharm_configs(folder) + npm_scripts(folder)
    order = {"test": 0, "build": 1, "run": 2, "other": 3}
    return sorted(found, key=lambda t: order[t["kind"]])


def detected_test_command(folder):
    """No test task defined: what the files say (pytest config, a tests folder, package.json)."""
    has = lambda *names: any(os.path.exists(os.path.join(folder, n)) for n in names)   # noqa: E731
    pyproject = _read(os.path.join(folder, "pyproject.toml"), folder)
    if has("pytest.ini", "conftest.py") or "[tool.pytest" in pyproject or \
            "[tool:pytest]" in _read(os.path.join(folder, "setup.cfg"), folder):
        return "python -m pytest"
    tests_dir = next((d for d in ("tests", "test") if os.path.isdir(os.path.join(folder, d))), None)
    if tests_dir:
        texts = " ".join(_read(p, folder)[:4000] for p in glob.glob(os.path.join(folder, tests_dir, "test*.py"))[:20])
        if re.search(r"^\s*import pytest|^\s*from pytest\b|@pytest\.", texts, re.M):
            return "python -m pytest"
        return f"python -m unittest discover -s {tests_dir}"
    if any(t["name"] == "test" for t in npm_scripts(folder)):
        return "npm test"
    return ""


def test_command(folder):
    folder = os.path.abspath(folder)
    own = [t for t in tasks(folder) if t["kind"] == "test" and not t["note"]]
    return own[0]["command"] if own else detected_test_command(folder)


def editor_for(folder):
    """'pycharm' or 'vscode': the one whose settings folder the project has (VS Code when both or neither)."""
    folder = os.path.abspath(folder or ".")
    if os.path.isdir(os.path.join(folder, ".idea")) and not os.path.isdir(os.path.join(folder, ".vscode")):
        return "pycharm"
    return "vscode"


def open_command(path, line=None, folder=None):
    """The command that opens path (at line) in the project's editor. VS Code: code -g file:line.
    PyCharm: pycharm --line N file (the launcher is pycharm64.exe on Windows, pycharm on Linux/macOS)."""
    path = os.path.abspath(path)
    line = int(line) if str(line or "").isdigit() and int(line) > 0 else None
    if editor_for(folder or os.path.dirname(path)) == "pycharm":
        exe = "pycharm64.exe" if os.name == "nt" else "pycharm"
        return f"{exe} " + (f"--line {line} " if line else "") + _quote(path)
    return "code -g " + _quote(path + (f":{line}" if line else ""))


def summary(folder):
    """A short text for the model: what this project defines, ready to run through run_command."""
    found = tasks(folder)
    test = test_command(folder)
    lines = [f"Project editor: {'PyCharm' if editor_for(folder) == 'pycharm' else 'VS Code'}."]
    if test:
        lines.append(f"Test command: {test}")
    for t in found[:12]:
        lines.append(f"- [{t['kind']}] {t['name']}: {t['command']}" + (f" ({t['note']})" if t["note"] else "")
                     + f"  [from {t['source']}]")
    if not found and not test:
        lines.append("No tasks, run configurations or tests found.")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    print(summary(sys.argv[1] if len(sys.argv) > 1 else "."))
