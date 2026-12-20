"""A name defined twice at module or class level means the second copy silently wins. The 12 Dec rebuild
replayed some edits onto an older copy of a block, so a stale emergency notice, router table and online
picker overrode the newer ones (the picker's old copy even lacked the lookup= argument its callers pass).
This test keeps that from coming back."""
import ast
import glob
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def duplicates(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    found = []

    def scan(body, where):
        seen = {}
        for node in body:
            names = []
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names = [node.name]
                if isinstance(node, ast.ClassDef):
                    scan(node.body, f"{where}{node.name}.")
                if any(isinstance(d, ast.Attribute) and d.attr in ("setter", "deleter") for d in
                       getattr(node, "decorator_list", [])):
                    names = []                                     # @x.setter legitimately reuses the name
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            for name in names:
                if name in seen:
                    found.append(f"{where}{name} (lines {seen[name]} and {node.lineno})")
                seen.setdefault(name, node.lineno)
    scan(tree.body, "")
    return found


class NoDuplicateDefinitionsTest(unittest.TestCase):
    def test_app_code_defines_each_name_once(self):
        files = [os.path.join(ROOT, "server.py"), os.path.join(ROOT, "jarvis.py")] + \
            sorted(glob.glob(os.path.join(ROOT, "core", "*.py")))
        problems = {os.path.relpath(f, ROOT): d for f in files if os.path.exists(f) for d in [duplicates(f)] if d}
        self.assertEqual(problems, {})


if __name__ == "__main__":
    unittest.main()


class UiScriptTest(unittest.TestCase):
    """The window's script must parse: a duplicated `const AUTO_INFO` block (rebuild artifact, fixed 12 Dec)
    made the browser reject the whole script, so no button worked."""

    def test_index_script_parses(self):
        import re
        import shutil
        import subprocess
        import tempfile
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js not installed")
        with open(os.path.join(ROOT, "ui", "index.html"), encoding="utf-8") as f:
            scripts = re.findall(r"<script[^>]*>(.*?)</script>", f.read(), re.S)
        for i, code in enumerate(scripts):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tmp:
                tmp.write(code)
            try:
                r = subprocess.run([node, "--check", tmp.name], capture_output=True, text=True, timeout=60)
            finally:
                os.unlink(tmp.name)
            self.assertEqual(r.returncode, 0, f"script {i}: {r.stderr[-500:]}")

    def test_test_files_define_each_test_once(self):
        files = sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py")))
        problems = {os.path.relpath(f, ROOT): d for f in files for d in [duplicates(f)] if d}
        self.assertEqual(problems, {})


class UiIdsTest(unittest.TestCase):
    def test_element_ids_are_unique(self):
        import collections
        import re
        with open(os.path.join(ROOT, "ui", "index.html"), encoding="utf-8") as f:
            markup = f.read().split("<script")[0]
        counts = collections.Counter(re.findall(r'\bid="([^"]+)"', markup))
        self.assertEqual({k: v for k, v in counts.items() if v > 1}, {})
