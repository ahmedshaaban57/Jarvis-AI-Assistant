"""Build and verify a pure Rust alternative using Cargo's local cache."""
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

from . import improvement_code as code


def artifact_path(home, text):
    pointer = json.loads(text)
    filename = pointer["file"]
    folder = pointer["artifact"]
    if not re.fullmatch(r"[a-f0-9]{12}", folder) or filename not in ("jarvis_fast.pyd", "jarvis_fast.so"):
        raise ValueError("Invalid native version.")
    file = home / "native" / folder / filename
    if file.resolve() != file or not file.is_file():
        raise ValueError("The native version is unavailable.")
    if hashlib.sha256(file.read_bytes()).hexdigest() != pointer["sha256"]:
        raise ValueError("The native version changed since verification.")
    return file


def load_candidate(home):
    pointer = home / "rust.json"
    if not pointer.is_file() or pointer.resolve() != pointer:
        return None
    path = artifact_path(home, pointer.read_text(encoding="utf-8"))
    spec = spec_from_file_location("jarvis_fast", path)
    if not spec or not spec.loader:
        raise ImportError("Native loader unavailable.")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ar_hits


def build_candidate(folder, manager, item):
    """Only reorder identical predicates in the pure scorer. The remainder stays byte-for-byte."""
    source = folder / "fast/src/lib.rs"
    before = source.read_text(encoding="utf-8")
    match = re.search(r'(const PREFIXES: &\[&str\] = &\[)([^\]]+)(\];)', before)
    if not match or not re.fullmatch(r'\s*(?:"[\u0600-\u06ff]+"\s*,?\s*)+', match[2]):
        raise ValueError("The scorer prefixes do not match the supported pure expression.")
    values = re.findall(r'"([^"]+)"', match[2])
    reordered = sorted(values, key=lambda value: (len(value), value))
    if values == reordered:
        raise ValueError("The candidate order is already present.")
    changed = before[:match.start(2)] + ", ".join(f'"{value}"' for value in reordered) + before[match.end(2):]
    source.write_text(changed, encoding="utf-8")
    env = dict(os.environ, CARGO_NET_OFFLINE="true", PYO3_PYTHON=sys.executable)
    try:
        built = subprocess.run(["cargo", "build", "--offline", "--release", "--manifest-path",
                                str(folder / "fast/Cargo.toml")], env=env, cwd=folder,
                               capture_output=True, timeout=240,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Offline Cargo timed out.") from exc
    if built.returncode:
        raise RuntimeError("Offline Cargo failed. See RUST_SETUP.md.")
    library = folder / "fast/target/release" / ("jarvis_fast.dll" if os.name == "nt" else
               ("libjarvis_fast.dylib" if sys.platform == "darwin" else "libjarvis_fast.so"))
    if not library.is_file() or library.resolve() != library:
        raise RuntimeError("The native build did not produce the expected artifact.")
    token = uuid.uuid4().hex[:12]
    filename = "jarvis_fast.pyd" if os.name == "nt" else "jarvis_fast.so"
    dest = folder / "data/improvements/native" / token / filename
    dest.parent.mkdir(parents=True)
    shutil.copy2(library, dest)
    shutil.copy2(source, dest.parent / "lib.rs")
    text = json.dumps({"file": filename, "artifact": token,
                       "sha256": hashlib.sha256(dest.read_bytes()).hexdigest()})
    (folder / "data/improvements/rust.json").write_text(text, encoding="utf-8")
    # The test loader sees the same verified artifact path that the running app will use.
    test = code.run([sys.executable, "-B", "fast/verify.py"], folder, timeout=100)
    if test.returncode:
        return False
    saved = manager.home / "native" / token
    saved.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(dest.parent, saved)
    item.update(after=text, display_before=before, display_after=changed)
    return True
