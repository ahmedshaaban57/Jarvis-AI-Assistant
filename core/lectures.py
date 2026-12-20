"""Local lecture selection and optional Docling extraction."""

from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

from . import knowledge, office, security_local, teach


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
LECTURE = re.compile(r"(?:\b(?:lecture|lec)\.?(?!\w)|(?:ال)?محاضر[هة])\s*(?:رقم\s+)?(\d{1,3})(?!\d)", re.I)
PREFIX = re.compile(
    r"^\s*(?:(?:please|can you|could you|explain|teach|me|the|اشرحلي|اشرح|فهمني|شرح|لو سمحت)\s+)+", re.I)
COURSE = re.compile(r"^\s*(?:of|for|from|in|من|في|بتاع(?:ة|ت)?|لمادة|مادة)\s+([^,.،؟?\n]+)", re.I)
READERS = {
    ".pdf": ("pypdf", "pypdf", "about 0.4 MB"),
    ".docx": ("docx", "python-docx", "about 0.3 MB plus lxml"),
    ".pptx": ("pptx", "python-pptx", "about 0.5 MB plus dependencies"),
    ".xlsx": ("openpyxl", "openpyxl", "about 0.3 MB"),
    ".xlsm": ("openpyxl", "openpyxl", "about 0.3 MB"),
}
SOURCE_LIMIT = 14500
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MISSING_FOLDER = "Choose a Lectures folder in Settings first."


def requested(text):
    if not text or not teach.wants_teach(text, True) or re.search(r"\b[A-Za-z]:[\\/]", text):
        return None
    normalized = text.translate(DIGITS)
    match = LECTURE.search(normalized)
    if not match:
        return None
    after = COURSE.match(normalized[match.end():])
    before = PREFIX.sub("", normalized[:match.start()]).strip(" .,:،")
    course = after[1].strip() if after else before
    return {"course": course, "lecture": int(match[1]), "question": text}


def file_number(name):
    stem = Path(name).stem.translate(DIGITS)
    number = LECTURE.search(stem) or re.match(r"^\s*(\d{1,3})(?!\d)", stem)
    return int(number[1]) if number else None


def course_name(root, path):
    parts = Path(os.path.relpath(path, root)).parts
    return parts[0] if len(parts) > 1 else Path(root).name


def _words(text):
    clean = unicodedata.normalize("NFKC", text or "").casefold()
    clean = clean.translate(str.maketrans("أإآىة", "ااايه"))
    return set(re.findall(r"[^\W_]+", clean))


# Words that name the kind of thing, not the subject: "lecture 1 of blockchain course" must match
# "Lec 1_CCY4103 Blockchain and Applications.pdf" (Ahmed's final test, 18 Dec).
GENERIC = {"course", "courses", "class", "subject", "module", "material", "lecture", "lectures", "lec", "the", "of",
           "my", "a", "in", "on", "for", "مادة", "ماده", "كورس", "محاضرة", "محاضره", "المادة", "الماده", "الكورس"}


def choose(root, paths, course, lecture):
    """Return one exact lecture, or a list of nearby choices for the user."""
    wanted = _words(course) - GENERIC
    nearest = []
    exact = []
    for path in paths:
        name = Path(path).name
        label = course_name(root, path)
        num = file_number(name)
        matched_course = not wanted or wanted <= (_words(label) | _words(Path(name).stem))
        distance = abs(num - lecture) if num is not None else 1000
        item = (not matched_course, distance, label.casefold(), name.casefold(), path)
        nearest.append(item)
        if matched_course and num == lecture:
            exact.append(item)
    if len(exact) == 1:
        return exact[0][-1], []
    choices = [x[-1] for x in sorted(exact or nearest)[:5]]
    return None, choices


def profile(artifacts, magika=False):
    """Retry extraction after reader or local model availability changes."""
    models = _docling_models(artifacts)
    status = {"docling": str(models) if models else "", "installed": tuple(
        reader for reader in sorted({row[0] for row in READERS.values()}) if find_spec(reader) is not None)}
    if magika:
        status["magika"] = "available" if find_spec("magika") is not None else "missing"
    return status


def _docling_models(artifacts):
    path = Path(artifacts)
    if find_spec("docling") is None or not path.is_dir():
        return None
    # Docling's model downloader stores separate snapshot folders.
    return path if knowledge.root_ok(path) and any(p.is_dir() for p in path.iterdir()) else None


def _convert(path, artifacts):
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
           "HF_HUB_DISABLE_XET": "1", "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    root = Path(__file__).resolve().parents[1]
    cmd = [sys.executable, "-B", "-m", "core.lecture_docling", str(artifacts), str(path)]
    result = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env=env, timeout=150, creationflags=NO_WINDOW)
    if result.returncode:
        raise ValueError("Docling could not convert this file offline")
    return [(str(loc), str(text)) for loc, text in json.loads(result.stdout)]


def extract(path, artifacts, settings):
    """Return location blocks, reader name and notes about extraction."""
    ext = Path(path).suffix.lower()
    module, package, size = READERS[ext]
    notes = []
    if settings.get("magika") == "available":
        try:
            label = security_local.file_type(path)
        except Exception:  # a failed optional detector leaves the normal reader available
            notes.append("Magika could not verify the file type")
        else:
            if label in ("", "unknown", "undefined", "error"):
                notes.append("Magika could not verify the file type")
            elif label != (ext[1:] if ext != ".xlsm" else "xlsx"):
                return [], "", f"Skipped because Magika found {label} content in a {ext} file."
    elif settings.get("magika") == "missing":
        notes.append("Magika is not installed, so the file type was not verified")
    if settings["docling"] and ext != ".xlsm":
        try:
            blocks = _convert(path, artifacts)
            if blocks:
                return blocks, "Docling", ". ".join(notes)
            notes.append("Docling found no readable text")
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            notes.append("Docling failed offline")
    elif not settings["docling"]:
        notes.append("Docling or its local models are unavailable")
    if module not in settings["installed"]:
        return [], "", f"Reading this file needs {package} ({size})."
    try:
        if ext in (".xlsx", ".xlsm"):
            text = office.read_xlsx(path, max_rows=45)
            blocks = [(f"sheet {title.strip()}", f"## Sheet: {title}\n{body}")
                      for title, body in re.findall(r"^## Sheet: (.*?)\n(.*?)(?=^## Sheet: |\Z)", text, re.M | re.S)]
        elif ext == ".docx":
            blocks = [("Word document", office.read_docx(path))]
        else:
            blocks = knowledge.extract(path)
    except ImportError:
        return [], "", f"Reading this file needs {package} ({size})."
    except Exception as exc:  # a corrupt or encrypted lecture should not break the other files
        return [], "", f"{package} could not read the file ({type(exc).__name__})."
    return [(loc, txt) for loc, txt in blocks if txt.strip()], package, ". ".join(notes)


def source_text(root, path, rows, question):
    parts = [f"Course {course_name(root, path)}\nFile {Path(path).name}"]
    terms = _words(question) - knowledge.FIND_SKIP
    ranked = sorted(enumerate(rows), key=lambda row: -len(terms & _words(row[1][1])))
    chosen, remaining = [], SOURCE_LIMIT - len(parts[0])
    for index, (location, text) in ranked:
        if remaining <= 160:
            break
        block = f"[{location or 'document'}]\n{text}"[:remaining - 2]
        chosen.append((index, block))
        remaining -= len(block) + 2
    parts.extend(block for _, block in sorted(chosen))
    return "\n\n".join(parts)


def pick_folder():
    """Run in the short-lived local folder picker process."""
    import tkinter
    from tkinter.filedialog import askdirectory

    window = tkinter.Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    try:
        return askdirectory(parent=window, title="Choose your Lectures folder", mustexist=True)
    finally:
        window.destroy()


if __name__ == "__main__":
    print(json.dumps(pick_folder(), ensure_ascii=True))
