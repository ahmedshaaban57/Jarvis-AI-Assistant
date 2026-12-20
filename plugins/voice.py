"""/voice - choose how Jarvis sounds: list, compare by ear, switch, or blend two voices."""
import os
import subprocess

COMMAND = "voice"
DESCRIPTION = "Change the reading-aloud voice; /voice compare plays them side by side"
USAGE = "/voice  |  /voice compare  |  /voice george  |  /voice george+lewis  |  /voice george 70 lewis 30"

SAMPLE = ("Good evening, Ahmed. Your C drive has seven hundred and sixty gigabytes free, "
          "and every system is running normally.")

# Kokoro voices (all already inside the downloaded voice file: no extra download).
KOKORO = {
    "british men": [("bm_george", "George: deep and calm"), ("bm_fable", "Fable: lighter, friendly"),
                    ("bm_lewis", "Lewis: deeper, slower"), ("bm_daniel", "Daniel: plain")],
    "british women": [("bf_emma", "Emma: warm"), ("bf_isabella", "Isabella: bright"),
                      ("bf_alice", "Alice: soft"), ("bf_lily", "Lily: young")],
    "american men": [("am_michael", "Michael: warm"), ("am_adam", "Adam: deep"), ("am_eric", "Eric: crisp"),
                     ("am_liam", "Liam: young"), ("am_onyx", "Onyx: low"), ("am_echo", "Echo: clear"),
                     ("am_fenrir", "Fenrir: strong"), ("am_puck", "Puck: playful")],
    "american women": [("af_heart", "Heart: the most natural Kokoro voice"), ("af_bella", "Bella: lively"),
                       ("af_nicole", "Nicole: whispery"), ("af_sarah", "Sarah: clear"), ("af_sky", "Sky: light"),
                       ("af_nova", "Nova: smooth"), ("af_river", "River: calm"), ("af_jessica", "Jessica"),
                       ("af_alloy", "Alloy"), ("af_aoede", "Aoede"), ("af_kore", "Kore")],
}
BLENDS = [("bm_george:60+bm_lewis:40", "George + Lewis: deeper George"),
          ("bm_george:60+bm_fable:40", "George + Fable: warmer George"),
          ("bm_george:50+am_michael:50", "George + Michael: half British, half American")]
PIPER = [("en_GB-alan-medium", "Alan (older engine, robotic)"), ("en_US-lessac-medium", "Lessac (older engine)")]
ALL = {name: label for group in KOKORO.values() for name, label in group}


def resolve(word):
    """'george' -> 'bm_george'; full names pass through."""
    word = word.strip().lower()
    if word in ALL or word in dict(PIPER):
        return word
    for name in ALL:
        if name.split("_", 1)[1] == word:
            return name
    for name, _ in PIPER:
        if name.split("-")[1].lower() == word:
            return name
    return None


def parse_blend(arg):
    """'george+lewis', 'george 70 lewis 30' or 'bm_george:70+bm_lewis:30' -> 'bm_george:70+bm_lewis:30'"""
    text = arg.replace("+", " ").replace(":", " ").replace(",", " ").split()
    parts, i = [], 0
    while i < len(text):
        name = resolve(text[i])
        if not name or name not in ALL:
            return None
        weight = 1
        if i + 1 < len(text) and text[i + 1].isdigit():
            weight, i = int(text[i + 1]), i + 1
        parts.append((name, weight))
        i += 1
    if len(parts) < 2:
        return None
    if all(w == 1 for _, w in parts):
        parts = [(n, round(100 / len(parts))) for n, _ in parts]
    return "+".join(f"{n}:{w}" for n, w in parts)


def ensure_kokoro(ctx):
    """Installs the engine and downloads its files the first time. Returns an error text or None."""
    if ctx.tts.kokoro_files_ok() and ctx.tts.kokoro_installed():
        return None
    if not ctx.tts.kokoro_installed():
        r = subprocess.run([ctx.python, "-m", "pip", "install", "--disable-pip-version-check", "kokoro-onnx"],
                           capture_output=True, text=True, timeout=900)
        if r.returncode != 0:
            return "Couldn't install the Kokoro engine. Are you online?"
    try:
        ctx.download_kokoro()
    except Exception as exc:  # noqa: BLE001
        return f"Couldn't download Kokoro's voice files: {exc}"
    if not ctx.tts.kokoro_installed():
        return "Kokoro is installed. Close Jarvis, start run.bat again, and repeat the command."
    return None


def run(arg, ctx):
    words = arg.strip().lower()

    if not words:
        lines = ["**Voices** (all Kokoro voices are already downloaded)\n"]
        for group, voices in KOKORO.items():
            lines.append(f"**{group.title()}:** " + ", ".join(f"`{n.split('_', 1)[1]}` ({l.split(': ', 1)[-1]})"
                                                           if ": " in l else f"`{n.split('_', 1)[1]}`" for n, l in voices))
        lines.append("**Blends:** " + ", ".join(f"`{b.split('+')[0].split('_')[1].split(':')[0]}+"
                                                f"{b.split('+')[1].split('_')[1].split(':')[0]}`" for b, _ in BLENDS))
        lines.append("**Older engine:** " + ", ".join(f"`{n.split('-')[1]}` ({l})" for n, l in PIPER)
                     + f" — full names {', '.join(n for n, _ in PIPER)}")
        current = ctx.tts.describe()
        lines.append(f"\nIn use: **{current}**\n\n"
                     "- `/voice compare` plays the British men one after another\n"
                     "- `/voice compare american men` (or british women, american women, blends)\n"
                     "- `/voice george` switches; `/voice george 70 lewis 30` blends two voices")
        return {"show": "\n".join(lines)}

    if words.startswith("compare"):
        problem = ensure_kokoro(ctx)
        if problem:
            return {"show": problem}
        group = words[len("compare"):].strip() or "british men"
        if group == "blends":
            items = BLENDS
        elif group == "all men":
            items = KOKORO["british men"] + KOKORO["american men"]
        else:
            items = KOKORO.get(group)
        if not items:
            return {"show": "Compare one of: british men, british women, american men, american women, blends, all men."}
        audition = [{"voice": v, "label": f"{i}. {label}", "text": SAMPLE} for i, (v, label) in enumerate(items, 1)]
        table = "\n".join(f"{i}. {label}  →  `/voice {v.split('_', 1)[1] if '+' not in v else v}`"
                          for i, (v, label) in enumerate(items, 1))
        return {"show": f"Playing {len(items)} voices, one after another. The number shows on screen as each "
                        f"one speaks.\n\n{table}", "audition": audition}

    blend = parse_blend(words) if ("+" in words or len(words.split()) > 1) else None
    name = blend or resolve(words)
    if not name:
        return {"show": f"I don't know the voice `{arg.strip()}`. Type `/voice` to see them all."}

    if name in dict(PIPER):
        if not os.path.isfile(os.path.join(ctx.voices_dir, name + ".onnx")):
            r = subprocess.run([ctx.python, "-m", "piper.download_voices", name, "--data-dir", ctx.voices_dir],
                               capture_output=True, text=True, timeout=900)
            if r.returncode != 0:
                return {"show": f"Couldn't download `{name}`. Are you online?"}
        ctx.set_voice(name)
        return {"show": f"Voice changed to {dict(PIPER)[name]}. Ask me anything to hear it.",
                "audition": [{"voice": "", "label": "New voice", "text": SAMPLE}]}

    problem = ensure_kokoro(ctx)
    if problem:
        return {"show": problem}
    ctx.set_voice(name)
    label = ALL.get(name) or " + ".join(f"{ALL[p.split(':')[0]].split(':')[0]} {p.split(':')[1]}%" for p in name.split("+"))
    return {"show": f"Voice changed to **{label}**.", "audition": [{"voice": name, "label": label, "text": SAMPLE}]}
