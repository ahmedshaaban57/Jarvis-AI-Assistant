"""
Keep long chats inside the 8 GB context by summarizing the older turns.

A conversation can grow past what fits in the model's context. Jarvis keeps a running background
summary for plain chat and compacts older turns when an agent prompt reaches its character limit.
Neither operation changes the saved conversation.

This module is the pure logic: WHAT to summarize and WHEN. The model call that actually writes the
summary lives in server.py.
"""
from . import outside_text


KEEP_RECENT = 8        # the last N messages are always kept verbatim; only older ones get summarized
THRESHOLD = 12         # don't bother summarizing until a chat is at least this many messages
STEP = 6               # re-summarize once this many new older-messages have piled up since last time
SUMMARY_CAP = 1600     # keep the running summary itself from growing without bound (characters)
COMPACT_PREFIX = "Earlier chat summary (context only):\n"


def older_messages(history, keep=KEEP_RECENT):
    """The messages worth folding into the summary: everything except the last `keep`."""
    return history[:max(0, len(history) - keep)]


def due_for_summary(n_messages, summarized_at, threshold=THRESHOLD, step=STEP, keep=KEEP_RECENT):
    """True when enough older messages have accumulated to be worth a (re)summary.
    `summarized_at` is how many older-messages were covered by the last summary."""
    if n_messages < threshold:
        return False
    return (n_messages - keep) - summarized_at >= step


SUMMARY_PROMPT = (
    "You keep a running summary of a conversation so it fits in limited memory. Update the summary so "
    "it captures the durable facts, decisions, open questions and context someone would need to "
    "continue: names, numbers, choices, what was tried and what's still pending. Be compact and "
    "factual. No preamble, no markdown headings, no bullet symbols. Keep it under {cap} characters.\n\n"
    "Summary so far:\n{prev}\n\nNewer messages to fold in:\n{block}\n\nUpdated summary:")


def build_prompt(prev_summary, old_messages, cap=SUMMARY_CAP):
    block = "\n".join(f"{m.get('role', '?')}: {(m.get('content') or '')[:800]}" for m in old_messages)
    return SUMMARY_PROMPT.format(cap=cap, prev=(prev_summary or "(none yet)"), block=block or "(none)")


def summary_note(summary):
    """The system message prepended to the model's context to carry the earlier conversation."""
    return {"role": "system", "content": "Summary of earlier conversation so far:\n" + summary}


def _content(message):
    return message.get("content") or ""


def _compact_history(dropped, budget, summarize):
    cap = budget - len(COMPACT_PREFIX)
    if cap <= 0:
        return ""
    usable = [(m["role"], _content(m).strip()) for m in dropped if _content(m).strip()]
    if not usable:
        return ""
    summary = ""
    if summarize:
        transcript = "\n".join(f"{role}: {text[:800]}" for role, text in usable)
        if len(transcript) > 10000:
            transcript = transcript[:5000] + "\n[... transcript shortened ...]\n" + transcript[-5000:]
        prompt = SUMMARY_PROMPT.format(cap=cap, prev="(none yet)", block=transcript)
        try:
            summary = (summarize(prompt) or "").strip()
        except (OSError, RuntimeError):
            pass
    if not summary:
        line_limit = min(180, max(24, cap // len(usable)))
        summary = "\n".join(f"{role}: {text.splitlines()[0]}"[:line_limit] for role, text in usable)
    return COMPACT_PREFIX + summary[:cap].rstrip()


def compact_prompt(messages, question_at, limit, summarize=None):
    """Fit an agent prompt in place and return the new index of the unchanged question."""
    def cost(m):
        return len(_content(m)) + 1200 * len(m.get("images") or [])

    # The caller reserves space for the current attachment before allocating the text budget.
    limit += 1200 * len(messages[question_at].get("images") or [])
    size = sum(cost(m) for m in messages)
    if size <= limit:
        return question_at
    protected = sum(cost(m) for i, m in enumerate(messages)
                    if i == question_at or m["role"] == "system")
    if protected > limit:
        raise RuntimeError("The current question and its instructions are too long. Shorten the question "
                           "or send a smaller attachment.")

    latest = next((m for m in reversed(messages[question_at + 1:]) if m["role"] == "tool"), None)
    for i, message in enumerate(messages):
        if message is not latest and i != question_at and message["role"] == "tool" and len(_content(message)) > 800:
            original = _content(message)
            if original.startswith(outside_text.OPEN):
                trimmed = outside_text.trim(original, 640)
            else:
                trimmed = original[:600] + "\n[... older tool output trimmed to save memory ...]"
            size -= len(_content(message)) - len(trimmed)
            message["content"] = trimmed
            if size <= limit:
                return question_at

    # Drop whole older turns so the remaining history never begins halfway through one.
    turns = []
    for i, message in enumerate(messages[:question_at]):
        if message["role"] == "system":
            continue
        if not turns or message["role"] == "user":
            turns.append([])
        turns[-1].append(i)

    reserve = min(SUMMARY_CAP, (limit - protected) // 4) if turns else 0
    drop = []
    for turn in turns:
        if size <= limit - reserve:
            break
        drop.extend(turn)
        size -= sum(cost(messages[i]) for i in turn)

    # A long current turn can fill the budget by itself. Shorten earlier outputs
    # in that turn if needed, preserving message roles and tool call metadata.
    for message in messages[question_at + 1:]:
        if size <= limit - reserve:
            break
        if message["role"] == "system":
            continue
        text = _content(message)
        extra = min(len(text), size - (limit - reserve))
        if extra:
            message["content"] = outside_text.trim(text, len(text) - extra)
            size -= len(text) - len(message["content"])

    if size > limit:
        raise RuntimeError("Too many images for this conversation. Send fewer screenshots.")
    if drop:
        removed = set(drop)
        summary = _compact_history([messages[i] for i in drop], min(SUMMARY_CAP, limit - size), summarize)
        messages[:] = [message for i, message in enumerate(messages) if i not in removed]
        question_at -= len(drop)
        if summary:
            messages.insert(drop[0], {"role": "assistant", "content": summary})
            question_at += 1
    return question_at
