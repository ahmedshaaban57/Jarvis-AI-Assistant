"""A bounded repair turn. All actions still go through agent.run_tool."""
import ast
import os
from pathlib import Path
import re
import stat

from .file_tools import _deny

SKIP = {"node_modules", "venv", "__pycache__", "data", "workspace", "dist", "build", "vendor"}
EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".cpp", ".ps1", ".cs", ".rb", ".php", ".sh"}
EDITS = {"edit_file", "write_file"}
CHECKS = {"test_code", "run_command"}
TEST = re.compile(r"^(?:(?:python3?|py)(?:\.exe)?\s+-m\s+)?(?:unittest|pytest)\b|"
                  r"^(?:npm|cargo|go|dotnet|pnpm|yarn)\s+test\b", re.I)
SCRIPT = re.compile(r'^(?:py|python3?|node|ruby|bash|php|pwsh)(?:\.exe)?\s+(?:-File\s+)?["\']?([^"\']+?)["\']?$', re.I)
CLAIM = re.compile(r"\b(?:fixed|resolved|repaired|works now|tests? pass(?:ed)?)\b|اتصلح|تم إصلاح", re.I)


def requested(q):
    return bool(re.search(r"\b(?:fix|repair|debug|patch|correct)\b|صلح|اصلح|أصلح", q, re.I)
                and re.search(r"\.(?:py|js|ts|tsx|jsx|go|rs|java|cpp|ps1|cs|rb|php|sh)\b|"
                              r"\b(?:code|tests?|script|bug|repo|project)\b|الكود|المشروع", q, re.I)
                and not re.search(r"without (?:editing|changing)|do not (?:edit|run)|don't (?:edit|run)|"
                                  r"no edits|dry run|how (?:do|can) I|من غير (?:تعديل|تنفيذ)|متعدل|متنفذ", q, re.I))


def project_map(root, question, budget=2100):
    """Names only. Never follow directory links or copy source bodies into the map."""
    root = Path(root)
    entries = []
    related = set()
    seen = 0
    for base, dirs, files in os.walk(root):
        def eligible(name):
            p = Path(base, name)
            try:
                info = p.lstat()
                return (not name.startswith(".") and not _deny(str(p)) and not stat.S_ISLNK(info.st_mode)
                        and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            except OSError:
                return False
        dirs[:] = [d for d in dirs if d.lower() not in SKIP and eligible(d)][:24]
        if len(Path(base).relative_to(root).parts) >= 3:
            dirs.clear()
        seen += 1
        for f in sorted(files, key=lambda x: x.lower() not in question.lower()):
            p = Path(base, f)
            if p.suffix.lower() not in EXT or not eligible(f):
                continue
            direct = f.lower() in question.lower()
            symbols = []
            try:
                if p.stat().st_size <= 96000:
                    code = p.read_text(encoding="utf-8-sig")
                    if p.suffix == ".py":
                        for node in ast.parse(code).body:
                            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                                symbols.append(node.name + ("()" if not isinstance(node, ast.ClassDef) else ""))
                            elif direct and isinstance(node, ast.ImportFrom) and node.module:
                                related.add(node.module.split(".")[-1])
                            elif direct and isinstance(node, ast.Import):
                                related.update(a.name.split(".")[-1] for a in node.names)
                    else:
                        symbols = re.findall(r"(?m)^\s*(?:export\s+)?(?:function|class|func|fn|def)\s+([\w-]+)", code)
            except (OSError, SyntaxError, ValueError, RecursionError):
                pass
            name = str(p.relative_to(root)).replace("\n", " ")
            entries.append((direct, p.stem, name + ("  " + ", ".join(symbols[:10]) if symbols else "")))
            if len(entries) >= 100:
                break
        if seen >= 50 or len(entries) >= 100:
            break
    entries.sort(key=lambda row: (not row[0], row[1] not in related, row[2]))
    return "\n".join(row[2][:220] for row in entries)[:budget]


class Repair:
    def __init__(self, root="."):
        self.root = root
        self.edits = self.runs = 0
        self.changed = set()
        self.output = ""
        self.passed = self.declined = False

    def key(self, path):
        return os.path.normcase(os.path.abspath(os.path.join(self.root, path)))

    def blocked(self, name):
        return (self.declined or self.runs >= 4 or (self.edits >= 4 and name in EDITS)) and name in EDITS | CHECKS

    def observe(self, name, args, result):
        preview = result.get("preview", "")
        if name not in EDITS | CHECKS:
            return
        if preview in ("declined", "not allowed"):
            self.passed = False
            self.declined = True
        if name in EDITS:
            if preview.startswith(("edited ", "saved ")):
                self.changed.add(self.key(args.get("path", "")))
                self.edits += 1
                self.output = ""
                self.passed = False
            return
        cmd = (result.get("command") or args.get("command") or "").strip()
        match = SCRIPT.fullmatch(cmd)
        script = match and self.key(match[1]) in self.changed
        tests = TEST.search(cmd) and not re.search(r"[;&|<>\r\n]|--(?:help|version|collect-only)|\s-h\b", cmd)
        if name == "run_command" and not (script or tests):
            if self.changed:
                self.passed = False
            return
        if not self.changed:
            return
        self.runs += 1
        self.output = str(result.get("text", ""))[-1800:]
        empty = re.search(r"Ran 0 tests|no tests (?:ran|collected)|all tests skipped", self.output, re.I)
        self.passed = not empty and (result.get("test_status") == "passed" if name == "test_code"
                                     else result.get("code") == 0)

    def next_step(self):
        if self.declined or self.passed or self.runs >= 4:
            return None
        if not self.changed:
            return "Read the relevant code and propose the repair with edit_file before claiming success."
        if not self.output:
            return "Verify the saved change. Run the project tests or the edited script with run_command now."
        if self.edits < 4:
            return "Read the failure in the latest output. Correct the implementation with edit_file and check it again."
        return None

    def summary(self, text):
        if self.passed and not self.declined:
            return text + "\n\nLast successful check\n\n" + self.output
        if self.changed or CLAIM.search(text):
            reason = "Approval declined." if self.declined else "No passing run after the last change."
            return ("Repair unverified. " + reason + ("\n\nLast check\n\n" + self.output if self.output else ""))
        return text
