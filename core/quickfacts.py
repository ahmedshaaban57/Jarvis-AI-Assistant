"""Quick facts (20 Dec): Ahmed asked "what's the capital of Spain" about 30 times and every answer took
the model's full few seconds. A short general-knowledge question that the local model answered once is
kept here and answered instantly next time. Only exact repeats count (after small wording changes like
"what's" or "hey Jarvis"), never a question about him, his files, his plans or anything that changes
(today, prices, news), and only short plain answers are kept, so a mistake can't spread far. A kept
answer is dropped after 30 days, and up to three wordings are kept so repeats don't always sound the same."""

import json
import os
import random
import re
import threading
import time

TTL = 30 * 86400
MAX_ITEMS = 500
_PERSONAL = re.compile(r"(?i)\b(i|me|my|mine|we|us|our|you|your|yours|jarvis'?s)\b|انا|أنا|بتاعي|عندي|ليا|انت|إنت|بتاعك")
_CHANGES = re.compile(r"(?i)\b(today|tonight|tomorrow|yesterday|now|current(ly)?|latest|newest|recent|this (week|month|"
                      r"year)|price|cost|weather|news|score|time is it|date|stock|rate|version|update)\b|النهارده|"
                      r"دلوقتي|بكره|سعر|اخبار|الجو")
_QUESTION = re.compile(r"(?i)^(what|who|where|when|which|how (many|much|far|tall|big|old|long)|define|meaning of)\b|"
                       r"\b(capital|population|currency|stands? for|abbreviation)\b|^(ايه|مين|فين|امتى|كام)|عاصمة|عاصمه")
_TASKY = re.compile(r"(?i)\b(file|folder|code|command|run|open|install|write|make|create|send|email|calendar|"
                    r"schedule|remind|github|linkedin|rya|lecture|exam|quiz|explain|compare|why|how (do|to|can))\b")
_FILLER = re.compile(r"(?i)^\s*(?:(?:hey|hi|hello|ok(?:ay)?|so|um+|uh+)[\s,]+)*(?:jarvis[\s,]+)?|\b(please|for me)\b")
_BAD_ANSWER = re.compile(r"(?i)\b(i'?m not sure|i don'?t know|not sure|can'?t|cannot|sorry|as of|check|i think|"
                         r"probably|might|your|you)\b|```|\?|http")


def key(question):
    q = (question or "").strip().lower().replace("’", "'")
    q = _FILLER.sub(" ", q)
    q = q.replace("what's", "what is").replace("whats", "what is").replace("who's", "who is")
    q = re.sub(r"[^\w\s\u0600-\u06ff]", " ", q)
    q = re.sub(r"\b(the|a|an)\b", " ", q)
    return " ".join(q.split())


def cacheable(question):
    q = (question or "").strip()
    k = key(q)
    return (bool(k) and len(k.split()) <= 10 and bool(_QUESTION.search(k)) and not _PERSONAL.search(q)
            and not _CHANGES.search(q) and not _TASKY.search(q))


def usable(answer):
    a = (answer or "").strip()
    return bool(a) and len(a) <= 240 and a.count(".") <= 3 and not _BAD_ANSWER.search(a)


class QuickFacts:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        try:
            with open(path, encoding="utf-8") as f:
                self.items = json.load(f)
            if not isinstance(self.items, dict):
                self.items = {}
        except (OSError, ValueError):
            self.items = {}

    def get(self, question, now=None):
        if not cacheable(question):
            return None
        hit = self.items.get(key(question))
        now = now or time.time()
        if not hit or now - hit.get("at", 0) > TTL or not hit.get("answers"):
            return None
        return random.choice(hit["answers"])

    def put(self, question, answer, now=None):
        if not (cacheable(question) and usable(answer)):
            return False
        k, answer = key(question), answer.strip()
        with self.lock:
            hit = self.items.get(k) or {"answers": []}
            if answer not in hit["answers"]:
                hit["answers"] = (hit["answers"] + [answer])[-3:]
            hit["at"] = now or time.time()
            self.items[k] = hit
            if len(self.items) > MAX_ITEMS:
                for old in sorted(self.items, key=lambda x: self.items[x].get("at", 0))[:len(self.items) - MAX_ITEMS]:
                    del self.items[old]
            self._save()
        return True

    def forget(self, question):
        with self.lock:
            gone = self.items.pop(key(question), None) is not None
            if gone:
                self._save()
        return gone

    def _save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
