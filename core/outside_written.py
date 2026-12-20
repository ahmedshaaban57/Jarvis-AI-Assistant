"""Persist the identity of files written by a turn that read outside text."""

import hashlib
import json
import logging
import os
from pathlib import Path
import threading

from .improvements import atomic


def _key(path):
    return os.path.normcase(os.path.realpath(path))


def _digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        try:
            entries = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            entries = {}
        except (OSError, ValueError):
            logging.getLogger(__name__).warning("Couldn't read outside-written file records")
            entries = {}
        self._entries = entries if isinstance(entries, dict) else {}

    def _save(self):
        try:
            atomic(self.path, json.dumps(self._entries, ensure_ascii=False, indent=2) + "\n")
        except OSError:
            logging.getLogger(__name__).warning("Couldn't save outside-written file records")

    def record(self, *paths):
        with self._lock:
            changed = False
            for path in paths:
                if not path:
                    continue
                key = _key(path)
                try:
                    digest = _digest(key)
                except OSError:
                    logging.getLogger(__name__).warning("Couldn't hash an outside-written file")
                    continue
                if self._entries.get(key) != digest:
                    self._entries[key] = digest
                    changed = True
            if changed:
                self._save()

    def matches(self, path):
        if not path:
            return False
        key = _key(path)
        with self._lock:
            expected = self._entries.get(key)
            if not expected:
                return False
            try:
                if _digest(key) == expected:
                    return True
            except FileNotFoundError:
                pass
            except OSError:
                return True
            del self._entries[key]
            self._save()
            return False
