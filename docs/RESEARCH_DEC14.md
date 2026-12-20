--- research notes (Claude, Dec 14) ---
1. "Ignored, Not Refused" (arXiv 2610.23254, Oct 2026): 11 small open models (2-14B) on
   InjecAgent and AgentDojo. Qwen-9B (the base of shosho) had 25.1% attack success at baseline;
   a system prompt saying instructions inside tool outputs are threats to report, not tasks,
   dropped it to 1.3%; a prompt that allowed them raised it to 74.6%. Most failed attacks were
   silently ignored (76-80%), not refused (17-18%). When a model noticed an injection it still
   carried it out in 29% (AgentDojo) of cases. Recommendation: explicit data boundary in the
   system prompt, and score "safe AND task done" together, not attack success alone.
2. DualView (arXiv 2607.03821): "stored injection". The agent reads a page with a hidden
   instruction, writes a note file, and later reads the note back as if it were trusted text.
   Fix: keep tracking untrusted text after it is written to disk, and treat it as outside text
   when read back. On Qwen3.5-9B the unprotected agent was hijacked in 86.7% of their tests.
3. AgentDojo (NeurIPS 2024, ~1700 citations) and InjecAgent (~1560) are the standard benchmarks.
   Progent (privilege control) and ActGuard (audit actions before they run) match what
   core\agent.py's injection guard already does.
4. Ollama /api/chat accepts "format": a JSON schema object (not only "json"); the reply then
   follows that schema. "think" accepts true/false. Tool results go back as role "tool" with
   tool_name. Keep a fallback parser for older Ollama versions.
5. Link reputation (Malwarebytes, used by Claude): it checks URLs, emails and phone numbers only,
   not IPs or file hashes, and has no API Jarvis can call. Jarvis should check links through Rya
   and never call a link "safe".
6. Free online research sources Jarvis may use later: OpenAlex REST API (api.openalex.org),
   arXiv API (export.arxiv.org/api/query), Context7 MCP server (npx -y @upstash/context7-mcp).
   All results are outside text.
--- end of notes ---
