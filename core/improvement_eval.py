"""Compare local benchmark results in temporary, code-only copies."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from . import improvement_code as code


def read_scores(results):
    if not results or any(r.get("error") for r in results):
        # A transport failure makes this comparison inconclusive.
        raise ValueError("The benchmark could not finish all jobs.")
    scores = {"total": [0, 0]}
    for result in results:
        passed = int(result["status"] == "PASS")
        categories = ["total", result["category"]]
        if result.get("id") in (2, 6, 21):
            categories.append("Arabic")
        for name in categories:
            score = scores.setdefault(name, [0, 0])
            score[0] += passed
            score[1] += 1
    return scores, [result["id"] for result in results]


class Evaluation:
    def __init__(self, manager, model, resting=time.sleep):
        self.manager = manager
        self.model = model
        self.resting = resting

    def _benchmark(self, directory, category, required_skill=""):
        report = directory / "candidate-report.json"
        env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
                   JARVIS_SEED="601", JARVIS_BENCH_OFFLINE="1", JARVIS_BENCH_RESULT=str(report),
                   JARVIS_BENCH_CATEGORY=category)
        try:
            result = subprocess.run([sys.executable, "-B", "tests/real_use.py", "benchmark", self.model()],
                                    cwd=directory, env=env, timeout=1650, capture_output=True,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Benchmark timed out.") from exc
        if result.returncode or not report.is_file():
            raise RuntimeError("Benchmark could not complete.")
        results = json.loads(report.read_text(encoding="utf-8"))["results"]
        if required_skill:
            from .skills import slug
            if not any(key == "skill_used" and slug(name) == required_skill
                       for row in results for key, name in row.get("evidence", [])):
                raise ValueError("No benchmark job exercised the proposed skill.")
        return read_scores(results)

    def __call__(self, item, worker):
        with tempfile.TemporaryDirectory(prefix="jarvis-proposal-") as scratch:
            root = Path(scratch).resolve()
            base = root / "before"
            after = root / "after"
            code.snapshot(self.manager.root, base)
            # Include Ahmed's reviewed skill/prompt overlays in both dry runs. They are not copied
            # to Git: a code repair worktree is made before adding overlays.
            if item["kind"] in ("code", "rust"):
                code.make_worktree(base, after)
            else:
                code.snapshot(base, after)
            if item["kind"] == "code":
                original = after / code.allowed_path(item["name"])
                from .improvements import read_text
                if read_text(original) != item["before"]:
                    raise ValueError("The source changed before evaluation.")
                candidate, _ = worker(after)
                if original.read_text(encoding="utf-8") != candidate.replace("\r\n", "\n"):
                    raise ValueError("The repair result differs from the tested file.")
                item["after"] = candidate
            for folder in (base, after):
                self._overlay(folder)
            if item["kind"] == "rust":
                if not worker(after, item):
                    return False, {}, {}
            elif item["kind"] != "code":
                from .improvements import atomic
                target = ("prompt.txt" if item["kind"] == "prompt" else
                          f"skills/{item['name']}/SKILL.md")
                atomic(after / "data/improvements" / target, item["after"])
            if item["kind"] in ("code", "prompt", "rust"):
                variants = ["0", "1"] if item["kind"] == "rust" else ["0"]
                for disabled in variants:
                    try:
                        suite = code.run([sys.executable, "-B", "tests/check_all.py"], after, timeout=1250,
                                         env_extra={"JARVIS_DISABLE_FAST": disabled})
                    except subprocess.TimeoutExpired as exc:
                        raise RuntimeError("The isolated tests timed out.") from exc
                    if suite.returncode or "ALL PASSED" not in suite.stdout:
                        return False, {}, {}
            category = item.get("category", "") if item["kind"] == "skill" else ""
            before, ids = self._benchmark(base, category)
            self.resting(120)
            required_skill = item["name"] if item["kind"] == "skill" else ""
            final, final_ids = self._benchmark(after, category, required_skill)
            if ids != final_ids:
                return False, before, final
            return True, before, final

    def _overlay(self, destination):
        dest = destination / "data/improvements"
        if self.manager.skills.is_dir():
            for path in self.manager.skills.glob("*/SKILL.md"):
                if path.resolve() != path:
                    continue
                target = dest / "skills" / path.parent.name / "SKILL.md"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        if self.manager.notes.is_file() and self.manager.notes.resolve() == self.manager.notes:
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "prompt.txt").write_bytes(self.manager.notes.read_bytes())

        if self.manager.native.is_file():
            from .improvement_rust import artifact_path
            text = self.manager.native.read_text(encoding="utf-8")
            file = artifact_path(self.manager.home, text)
            target = dest / file.relative_to(self.manager.home)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file.read_bytes())
            (dest / "rust.json").write_text(text, encoding="utf-8")
