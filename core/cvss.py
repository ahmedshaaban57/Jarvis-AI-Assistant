"""CVSS 3.1 base score, computed exactly (FIRST.org specification, section 7), so Jarvis never guesses it.
Benchmark run, 19 Dec: the model wrote the right vector AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H but scored it 8.8
instead of 9.8."""
import math
import re

VECTOR = re.compile(r"(?:CVSS:3\.[01]/)?AV:([NALP])/AC:([LH])/PR:([NLH])/UI:([NR])/S:([UC])/C:([HLN])/I:([HLN])/A:([HLN])")
AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}
AC = {"L": 0.77, "H": 0.44}
PR_U = {"N": 0.85, "L": 0.62, "H": 0.27}
PR_C = {"N": 0.85, "L": 0.68, "H": 0.5}
UI = {"N": 0.85, "R": 0.62}
CIA = {"H": 0.56, "L": 0.22, "N": 0.0}


def roundup(x):
    """The specification's Roundup: the smallest number with one decimal that is >= x, free of float noise."""
    n = round(x * 100000)
    return n / 100000.0 if n % 10000 == 0 else (math.floor(n / 10000) + 1) / 10.0


def severity(score):
    return ("None" if score == 0 else "Low" if score < 4 else "Medium" if score < 7 else
            "High" if score < 9 else "Critical")


def base_score(vector):
    m = VECTOR.search(vector or "")
    if not m:
        return None
    av, ac, pr, ui, s, c, i, a = m.groups()
    changed = s == "C"
    iss = 1 - (1 - CIA[c]) * (1 - CIA[i]) * (1 - CIA[a])
    impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if changed else 6.42 * iss
    exploit = 8.22 * AV[av] * AC[ac] * (PR_C if changed else PR_U)[pr] * UI[ui]
    if impact <= 0:
        return 0.0
    return roundup(min((1.08 if changed else 1) * (impact + exploit), 10))


ASKED = re.compile(r"(?i)\bcvss\b")
VERSION = re.compile(r"(?i)\bcvss\s*(?:v|version\s*)?:?\s*[234]\.\d|\bversion\s+[234]\.\d")
SCORE = re.compile(r"(?<![\d.])(\d{1,2}\.\d)(?![\d.])")


def correct(question, answer):
    """If he asked about CVSS and the answer has a 3.x vector, make the score and severity in it match the vector."""
    if not ASKED.search(question or "") or not answer:
        return answer
    m = VECTOR.search(answer)
    if not m:
        return answer
    right = base_score(m.group(0))
    # "CVSS 3.1", "CVSS:3.1/" and "version 3.1" name the version, not a score: hide them first
    # (live check, 19 Dec: "3.1" was taken as the wrong score and became "CVSS 9.8").
    kept = []
    masked = VERSION.sub(lambda x: kept.append(x.group(0)) or f"\x00{len(kept) - 1}\x00", answer)
    stated = [float(x) for x in SCORE.findall(masked) if 0 <= float(x) <= 10]
    if right is None or not stated or right in stated:
        return answer
    wrong = max(set(stated), key=stated.count)
    fixed = SCORE.sub(lambda x: f"{right}" if float(x.group(1)) == wrong else x.group(1), masked)
    fixed = re.sub(r"\x00(\d+)\x00", lambda x: kept[int(x.group(1))], fixed)
    fixed = re.sub(rf"\b{severity(wrong)}\b", severity(right), fixed) if severity(wrong) != severity(right) else fixed
    if severity(right).casefold() not in fixed.casefold():
        fixed += f"\n\nSeverity: {severity(right)}."
    return fixed + f"\n\n(Score checked locally from the vector with the CVSS 3.1 formula: {right}.)"
