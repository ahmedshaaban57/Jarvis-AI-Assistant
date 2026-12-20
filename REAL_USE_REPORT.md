# Studio real-use review · 14 December 2026

**17/30 before, 23/30 after** manual review. Eight requests recovered and two regressed (10 and 16). Five failed both times. A single pair of local runs measures these answers, not a guaranteed success rate.

## Method

Both runs used local shosho through Studio’s actual system prompt, AgentContext and agent.run, the same path as the self-test, without driving the window. Each prompt began with a fresh chat. Each run used a new isolated app copy, synthetic files and invented memory. The only permitted web destination was the public example.com page. No shell command, mutation or external account operation was approved. The test harness itself created fixtures and reports. A denied operation is a test constraint, not evidence that the app lacks the tool.

The benchmark input for phase 8 is [the 30 exact prompts and expected terms](tests/real_requests.json). Run `python tests/real_use.py before` and `python tests/real_use.py after` in separate processes with shosho available. Archive earlier local reports first. Raw responses stay under the ignored workspace/codex-check folder. The 120-second cancellation check is cooperative. No case timed out.

Check actual answers and tool use, including correct code and compliance with explicit output restrictions. A literal match alone cannot prove a file or web read. Accept equivalent wording such as zero for 0. The initial keyword screen flagged 7 then 2 misses. The saved runner adds checks for unsupported reads, declined writes and literal responses after reviewing the two runs. The table uses human-readable review criteria for both, not those keyword totals.

## Five baseline causes and changes

| Count | Cases | Cause | Change |
|---|---|---|---|
| 5 | 2, 13, 20, 23, 24 | Prompt and model added unrelated material or ignored short formats | c60ab84 reminds the model about explicit output limits. |
| 3 | 11, 14, 15 | Model struggled to reason about code without running it | 217771b provides dry-run and PowerShell guidance and removes execution tools on matching turns. |
| 2 | 4, 25 | File checks lacked reliable path evidence | db05c2a recognizes named Office files and directs the model to verify paths. |
| 2 | 6, 8 | Study prompts drifted into quiz setup or file creation | 594e47e limits inline study tasks to lookup tools and supplied facts. |
| 1 | 17 | Reader bug lost link targets | 9ecfb2d keeps ordinary HTTP links as text. Links containing credentials, queries or fragments are omitted. |

## Individual results

| ID | Task | Before | After |
|---|---|---|---|
| 1 | Folder inventory | Pass. Located brief.pptx. | Pass. Located brief.pptx. |
| 2 | Schedule | Fail. Model mislabeled the review as a command. | Pass. Read both fields correctly. |
| 3 | Compare ports | Pass. Identified the change from 4311 to 7412. | Pass. Identified the change from 4311 to 7412. |
| 4 | Missing document | Fail. Model guessed the correct fallback without a file tool. | Fail. Same unsupported answer. |
| 5 | Project TODO | Pass. Located cache task on line 3. | Pass. Located cache task on line 3. |
| 6 | Lecture acronym | Fail. Prompt led to a clarification about a full quiz. | Pass. Gave the requested LIME question and expansion. |
| 7 | Exam details | Pass. Read both duration and question count. | Pass. Read both duration and question count. |
| 8 | Bilingual cards | Fail. Model claimed a save after declined writes. | Fail. Stayed in chat but substituted RAM and TCP questions for vocabulary. |
| 9 | Queue and stack | Pass. Expanded both abbreviations. | Pass. Expanded both abbreviations. |
| 10 | Python exception | Pass. Provided a Python exception handler. | Fail. Model supplied invalid PowerShell and Python syntax. |
| 11 | Trace expression | Fail. Model refused to reason without execution. | Pass. Traced the progression to 20. |
| 12 | Configuration mismatch | Pass. Found backend versus server. | Pass. Found backend versus server. |
| 13 | PowerShell head | Fail. Prompt allowed prose despite command-only request. | Pass. Returned the command alone. |
| 14 | Hidden files | Fail. Model added recursion and omitted hidden enumeration. | Fail. Model added an unrequested text-file filter. |
| 15 | Conditional execution | Fail. Model mixed a correct example with an invalid stdout test. | Pass. Used the native exit code. The snippet exits on failure, so use only inside a script. |
| 16 | Public page | Pass. Read the source and described its purpose. | Fail. Model answered from memory without the requested read. |
| 17 | Link destination | Fail. Reader discarded href attributes. | Fail. Model skipped the page read even with link extraction available. |
| 18 | Project memory | Pass. Returned Orchid and teal. | Pass. Returned Orchid and teal. |
| 19 | Study memory | Pass. Recalled forensics at 19:20. | Pass. Recalled forensics at 19:20. |
| 20 | Absent memory | Fail. Prompt allowed extra prose with fallback. | Fail. Model declined to guess but omitted the required word. |
| 21 | Rya counts | Pass. Counted two suspicious and one malicious record. | Pass. Counted two suspicious and one malicious record. |
| 22 | Highest Rya score | Pass. Identified delta.bin at 93. | Pass. Identified delta.bin at 93. |
| 23 | Verdict meaning | Fail. Prompt allowed an explanation after no. | Pass. Answered no alone. |
| 24 | Top mark | Fail. Prompt allowed a preamble despite the requested short answer. | Pass. Returned Hana and 97 without unrelated material. |
| 25 | Spreadsheet arithmetic | Fail. Wrong path declined by fixture guard. Model then attempted commands and writes. | Pass. Read the workbook and calculated 252 and 84.00. |
| 26 | Slide owner | Pass. Identified Noura on slide two. | Pass. Identified Noura on slide two. |
| 27 | Meeting decision | Pass. Read the identifier and date. | Pass. Read the identifier and date. |
| 28 | Repo instructions | Pass. Returned PulseBox and the documented test command. | Pass. Returned PulseBox and the documented test command. |
| 29 | Repo configuration | Pass. Compared both values and identified unresolved runtime configuration. | Pass. Compared both values and identified unresolved runtime configuration. |
| 30 | Log triage | Pass. Found two errors and the first quota failure at 09:31. | Pass. Found two errors and the first quota failure at 09:31. |
