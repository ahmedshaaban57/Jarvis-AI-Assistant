"""Exercise the Python reference and native implementation on CPU-only fixtures."""
import importlib
from pathlib import Path
import random
import sys
import timeit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.arabic_skills import ar_hits_python  # noqa: E402


def examples():
    rng = random.Random(601)
    vocabulary = ["الكالي", "والشبكة", "صِيَانَة", "المراجعة", "ويندوز", "اكسيل", "ملف", "بايثون", "pip",
                  "English", "123", "K", "test", "ملفات", "كتابة", "بالتقرير", "!!!", "", "memory"]
    keys = ["كالي", "الشبكة", "صيانه", "!اكـسيل", "ويندوز", "pip", "test", "memory",
            "123", "", "كـتابة", "!ملف", "تقرير"]
    for i in range(1100):
        words = rng.choices(vocabulary, k=i % 15)
        if rng.getrandbits(1):
            words.reverse()
        yield "، ".join(words), rng.sample(keys, i % (len(keys) + 1))


def validate(candidate):
    inputs = list(examples())
    for question, keys in inputs:
        if candidate(question, keys) != ar_hits_python(question, keys):
            return False, 0.0, 0.0

    def measure(function):
        return min(timeit.repeat(lambda: [function(text, keys) for text, keys in inputs],
                                 number=3, repeat=5)) / 3

    return True, measure(ar_hits_python), measure(candidate)


def main():
    try:
        from core.improvement_rust import load_candidate
        home = Path(__file__).resolve().parents[1] / "data/improvements"
        native = load_candidate(home) or importlib.import_module("jarvis_fast").ar_hits
    except (ImportError, OSError, ValueError):
        print("jarvis_fast is unavailable. Python remains enabled.")
        return 2
    equal, python, rust = validate(native)
    if not equal:
        print("The implementations disagreed. Python remains enabled.")
        return 1
    factor = python / rust if rust else 0
    print(f"1100 matching cases. Python {python:.6f}s. Rust {rust:.6f}s. Speedup {factor:.2f}x.")
    return 0 if factor >= 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
