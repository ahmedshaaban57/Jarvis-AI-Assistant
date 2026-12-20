---
name: weekly-review-planning
description: "Weekly review: what's due, what's slipping, plan my week (exams, assignments, projects). Read-only, a draft plan."
---
Adapted for Jarvis from NousResearch/hermes-agent skills/productivity/weekly-review-planning/SKILL.md at commit fb193f6364a26650dc33ed824cda834600bebf53 (MIT). Original credit: Ben Barclay (benbarclay), Hermes Agent.

# Weekly review and plan

## Quick answer (do this)
1. Ask ONE short question first, all in one message: which week (default: the last 7 days and the next 7), and what to include (courses and exams, assignments, projects, lab work, anything else). Don't ask again later.
2. Gather only from what Jarvis can read. This is **read-only**: change nothing.
   - His notes and lecture folders: `search_my_files` with words like "deadline", "due", "exam", "quiz", "submit", "TODO".
   - Active coding projects: the `project` tool (status), and `read_file` on a project's PROJECT.md or TODO file if he names one.
   - Anything he pastes in the chat (calendar, mail, a WhatsApp list).
   - **Missing:** this skill has no calendar, mail or task-list tool. Say so in one line and ask him to paste this week's dates, or to ask "check my calendar" separately.
3. Write the review in the reply, in the "Output" shape below. Keep it on one screen.
4. Offer to save it: `write_file` to `reviews\week-YYYY-WW.md` in the working folder, only after he says yes.

## Rules
- **Evidence or nothing.** Every "due", "late" or "stalled" line names where it came from (file and page, project step, or "you said"). No source means it goes under Gaps, not into the plan.
- Never decide something is done because nothing mentions it. If unsure, list it under Waiting.
- Don't carry every open item forward as urgent. Pick at most 3-5 outcomes for the week; name what is deferred.
- Plan around real time: exams and fixed classes first. Don't fill every free hour.
- Nothing is deleted, rescheduled or sent. Follow-up messages are drafts in the reply only.

## Steps (when he wants the full review)
1. **Window:** the last 7 days and the next 7-14. If dates conflict between sources, say which one you trusted.
2. **Look back:** what got done (finished project steps, notes he wrote, things he said he finished).
3. **Look ahead:** deadlines, exams and submissions in the next 2 weeks, nearest first.
4. **Projects:** for each active one: goal, next step, deadline, blocker. A project with no next step is "stalled": propose one concrete next step.
5. **Waiting:** things he is waiting for from others (a TA, a teammate, a reply), each with a suggested follow-up date.
6. **Plan:** 3-5 outcomes for the week, each with the first small action and a rough time. Then the "deferred" list.

## Output
```
## Week of <dates>
**Done:** ...
**Due soon / at risk:** <item> (<date>) - <source>
**Waiting on others:** <item> - follow up <day>
**Stalled:** <project>: next step -> ...
**This week's 3-5 outcomes:** 1. ... (first action, ~time)
**Deferred:** ...
**Gaps:** what I couldn't see (calendar, mail ...)
```

## Check before you answer
- Both the past week and the next one are covered, or the gap is stated.
- Every risk line has a source.
- Nothing was changed; the file is saved only if he said yes.
