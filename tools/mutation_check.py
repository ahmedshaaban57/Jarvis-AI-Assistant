"""Mutation check: put small bugs into a copy of the code on purpose and see whether the tests catch them.

    python tools/mutation_check.py [how many mutants per file, default 12]

Works on a throw-away copy made with `git archive`, so the real files are never touched. For each target
file it changes one operator or constant at a time (< to <=, and to or, + to -, True to False, a number
to another number), runs that file's own tests, and counts a mutant as "killed" when a test fails.
Standard library only.
"""
import io
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# file -> the test modules that check it
TARGETS = {
    "core/datecalc.py": ["tests.test_room_and_weekday", "tests.test_fuzz", "tests.test_mutation_gaps"],
    "core/gpucheck.py": ["tests.test_room_and_weekday", "tests.test_mutation_gaps"],
    "core/secretscan.py": ["tests.test_offline_checks", "tests.test_secrets_dec13", "tests.test_fuzz", "tests.test_mutation_gaps"],
    "core/guard.py": ["tests.test_core", "tests.test_fuzz", "tests.test_mutation_gaps"],
    "core/turn_guidance.py": ["tests.test_offline_checks", "tests.test_scoreboard"],
    "core/cwe.py": ["tests.test_offline_checks"],
}

SWAPS = [(r"(?<![<>=!])<(?![<=])", "<="), (r"<=", "<"), (r"(?<![<>=!-])>(?![>=])", ">="), (r">=", ">"),
         (r"==", "!="), (r"!=", "=="), (r"\band\b", "or"), (r"\bor\b", "and"), (r"\bTrue\b", "False"),
         (r"\bFalse\b", "True"), (r"(?<=[\w)\]] )\+(?= )", "-"), (r"(?<=[\w)\]] )-(?= [\w(])", "+"),
         (r"(?<![\w.])([2-9])(?![\w.])", None), (r"\bnot (?=\w)", "")]


def copy_repo():
    tmp = tempfile.mkdtemp(prefix="jarvis-mut-")
    data = subprocess.check_output(["git", "-C", ROOT, "archive", "--format=tar", "HEAD"])
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(tmp, filter="data")
    for rel in TARGETS:                       # use the working copy of each target and its tests
        shutil.copy(os.path.join(ROOT, rel), os.path.join(tmp, rel))
    for name in os.listdir(os.path.join(ROOT, "tests")):
        if name.endswith(".py"):
            shutil.copy(os.path.join(ROOT, "tests", name), os.path.join(tmp, "tests", name))
    return tmp


def code_lines(src):
    """Line numbers that are code, not comments or docstrings (a rough but safe filter)."""
    out, in_doc = [], False
    for i, line in enumerate(src.split("\n")):
        s = line.strip()
        if s.count('"""') == 1:
            in_doc = not in_doc
            continue
        if in_doc or not s or s.startswith("#") or s.startswith('"""') or s.startswith(("import ", "from ")):
            continue
        out.append(i)
    return out


def mutants(src, limit, rng):
    lines = src.split("\n")
    found = []
    for i in code_lines(src):
        code = lines[i].split("  #")[0]
        for pat, rep in SWAPS:
            for m in re.finditer(pat, code):
                if code[:m.start()].count('"') % 2 or code[:m.start()].count("'") % 2:
                    continue                    # inside a string
                new = rep if rep is not None else str(int(m.group(1)) + 1)
                found.append((i, m.start(), m.end(), new))
    rng.shuffle(found)
    for i, a, b, new in found[:limit]:
        changed = lines[:]
        changed[i] = lines[i][:a] + new + lines[i][b:]
        yield i + 1, lines[i].strip(), changed[i].strip(), "\n".join(changed)


def run_tests(tmp, modules):
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "-q", *modules], cwd=tmp,
                       capture_output=True, text=True, timeout=600)
    return r.returncode == 0


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    rng = random.Random(20261228)
    tmp = copy_repo()
    total = killed = 0
    survivors = []
    try:
        for rel, modules in TARGETS.items():
            path = os.path.join(tmp, rel)
            with open(path, encoding="utf-8") as f:
                original = f.read()
            if not run_tests(tmp, modules):
                print(f"{rel}: its tests fail without any change, skipped")
                continue
            k = n = 0
            for line, before, after, src in mutants(original, limit, rng):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(src)
                n += 1
                if not run_tests(tmp, modules):
                    k += 1
                else:
                    survivors.append(f"{rel}:{line}  {before}  ->  {after}")
            with open(path, "w", encoding="utf-8") as f:
                f.write(original)
            print(f"{rel}: {k} of {n} mutants caught")
            total, killed = total + n, killed + k
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nTotal: {killed} of {total} caught ({100 * killed // max(total, 1)}%)")
    if survivors:
        print("\nNot caught (each is a change no test noticed):")
        print("\n".join(survivors))


if __name__ == "__main__":
    main()
