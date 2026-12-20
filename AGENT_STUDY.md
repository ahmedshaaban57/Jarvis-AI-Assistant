# What Jarvis can learn from six open-source agents

Reviewed 14 December 2026 against Jarvis at 6fefc20. The strongest evidence comes from the 40-job run. Repairing a script failed, and a declined execution still led to a reply containing the number from the source. A real run and a prediction need separate records.

## Aider

[Aider](https://github.com/Aider-AI/aider) gives the model a better starting point for changes spanning several files. Its [repository map](https://aider.chat/docs/repomap.html) extracts symbols, links files by references and ranks what fits within the model’s input budget. It can [run project checks after edits](https://aider.chat/docs/usage/lint-test.html) and feed failures back.

Jarvis already applies search and replace blocks with backups in `core/coder.py`. The named-file and editor hints in `core/agent.py` do not show which other modules define the symbols being changed. Start with a small Python syntax tree index and prioritize the requested file and imports. Keep every edit and test behind approval.

[Apache-2.0](https://github.com/Aider-AI/aider/blob/main/LICENSE.txt). Ideas and eligible code can be reused under the conditions below.

## OpenHands

[OpenHands](https://github.com/OpenHands/OpenHands) separates the conversation from the environment running the job. Its [self-hosted setup](https://docs.openhands.dev/openhands/usage/agent-canvas/backend-setup/vm) lets the same interface connect to different backends. The repository also describes placing a workspace in a Docker sandbox.

Jarvis runs approved commands through the laptop context in `server.py`. The test workspace in `tests/real_use.py` is isolated from personal settings but does not isolate arbitrary code. A future optional disposable runner would let Ahmed try a repair in a separate working copy. For now, attach every result to the project, command and revision actually tested.

[MIT](https://github.com/OpenHands/OpenHands/blob/main/LICENSE) for the reviewed repository. Ideas and MIT files can be reused with the notice. Check any separately licensed component independently.

## Open Interpreter

[The current repository](https://github.com/openinterpreter/openinterpreter) describes a Rust implementation. Its [permissions guide](https://www.openinterpreter.com/docs/terminal/sandbox) distinguishes what the execution environment permits from actions that require consent. A user can see both constraints before work starts.

In Jarvis, `core/agent.py` checks scope and requests approval while `core/file_tools.py` handles edits and tests. A single record of the proposal, decision, actual execution and exit status would let the response checker distinguish a denied command from a failed test or a successful run.

[Current Apache-2.0 license](https://github.com/openinterpreter/openinterpreter/blob/main/LICENSE). The [older Python line](https://github.com/endolith/open-interpreter/blob/main/LICENSE) is AGPL-3.0. Use ideas only from that line. Only eligible current files qualify for code reuse under this project’s rule.

## Goose

[Goose](https://github.com/aaif-goose/goose), originally from Block, lets the user [manage permissions per extension tool](https://goose-docs.ai/docs/guides/managing-tools/tool-permissions/). That means a useful lookup can remain visible while a different operation on the same service is disabled.

Jarvis exposes registered tools in `core/mcp.py` and checks server trust. Its optional shortlist in `core/agent.py` reduces the model’s choices. A local per-tool hide setting would reduce confusion and let Ahmed disable an unwanted operation without losing a whole integration. Keep mandatory approval rules in force.

[Apache-2.0](https://github.com/aaif-goose/goose/blob/main/LICENSE). Ideas and eligible code can be reused under the conditions below.

## Letta and MemGPT

[Letta](https://github.com/letta-ai/letta) gives persistent facts distinct roles. Its [memory blocks](https://docs.letta.com/v1-sdk/memory/memory-blocks) have labels, descriptions, size limits and optional read-only protection. A short description helps the agent decide which information belongs in each block.

Jarvis already keeps personal facts, notes and lessons apart on disk. However, `core/memory.py` includes all three lists in the prompt. `core/recall.py` retrieves learned answers, and `core/agent.py` learns from some command sequences. Store corrections by task type, select the three closest at the start of a turn, and let Ahmed inspect and forget individual lessons. Keep personal facts separate from automatic advice.

[Apache-2.0](https://github.com/letta-ai/letta/blob/main/LICENSE). Ideas and eligible code can be reused under the conditions below.

## Hugging Face smolagents

[smolagents](https://github.com/huggingface/smolagents) provides [step callbacks, limits and final answer checks](https://huggingface.co/docs/smolagents/en/reference/agents). A run can check evidence before returning a final result. Its tool-calling agent is the more relevant design for Jarvis because the existing approval cards already describe individual actions.

Jarvis has loop limits and retries in `core/agent.py`, but some checks in `core/answercheck.py` only log discrepancies. A final check could replace a false execution claim with an explicit declined status and keep source text separate from observed output. Score each model on that behavior before assigning it tool-heavy work.

[Apache-2.0](https://github.com/huggingface/smolagents/blob/main/LICENSE). Ideas and eligible code can be reused under the conditions below.

## Reuse rules

This study uses ideas only. No source was copied, so there is no new code attribution in CREDITS.md. Jarvis can retain its MIT license for original work. For future imports, verify the exact file and version, record the source in CREDITS.md and retain the copyright and permission notices. For [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0), also ship the license, preserve applicable attribution and NOTICE material and mark modifications. Keep the upstream terms on imported material. Restrict imports to MIT, BSD and Apache-2.0 under Ahmed’s instructions.

## Ranked improvements

Offline assumes the model and required software are already installed. The ranking weighs the observed failures and the cost of a wrong answer.

| Rank | Improvement | Benefit to Ahmed | Size | Offline | Phase |
|---|---|---|---|---|---|
| 1 | Aider-style map and bounded repair loop | Find the right code and verify the last edit with a real test. | Large | Yes | 11 |
| 2 | Letta-style task lessons | Carry corrections into a fresh chat without clutter. | Medium | Yes | 12 |
| 3 | Compare local models by task | Pick a responsive model that passed similar requests. | Medium | Yes for local tasks | 13 |
| 4 | Check claims after denied execution | Keep predicted output separate from results after Ahmed says no. | Small | Yes | 14 |
| 5 | Rank map entries by references | Spend less time reading unrelated modules. | Medium | Yes | 11 |
| 6 | Pin verified user preferences | Prevent automatic advice from overriding Ahmed’s decisions. | Small | Yes | 12 |
| 7 | Hide unused MCP tools individually | Keep useful lookups while narrowing the available actions. | Medium | Yes | 14 |
| 8 | Track job latency and model memory | Avoid loading a slow model for quick requests. | Small | Yes | 13 |
| 9 | Offer disposable project runners | Separate unfamiliar project tests from normal working files. | Large | Yes with a local image | 11 |
| 10 | Recheck web citations against live links | Detect stale links when a source changes. | Medium | No | 14 |
