# Security policy

Jarvis Studio runs on your own Windows laptop and talks to a local model through Ollama. It is a
personal project, maintained by one person.

## Reporting a problem

Please report security problems privately through GitHub's **Report a vulnerability** button on this
repository (Security tab), not in a public issue. Include the Jarvis version (shown in the window's
About box), what you did, and what happened. I'll reply as soon as I can; this is a spare-time project,
so there is no fixed response time.

## What Jarvis protects

- **Approvals.** Commands that change the laptop, file edits, GitHub pushes, issues, pull requests and
  LinkedIn posts run only after you approve that one action. There is no "always allow".
- **Hard blocks in code.** Jarvis never pushes to `main` or to Rya's `cloud-dev`, never force-pushes,
  merges, deletes a branch or repo, or changes repo visibility, whatever the model asks for.
- **Outside text is data.** Web pages, emails, files, tool results and Rya reports are framed as
  OUTSIDE TEXT; instructions inside them are treated as possible attacks.
- **Secrets.** A secret filter runs before anything is saved to memory or the profile, and a secret
  scan (gitleaks when installed) runs before any push. Tokens are scrubbed from logs. Jarvis never asks
  for or stores your GitHub or LinkedIn password.
- **Phone access** is off by default, works only on a private home network, and needs your passphrase.
- **Everything that reaches the internet is off by default** and has its own switch in Settings.

## Never commit

`config.json`, `cloud.json`, `data/`, `workspace/`, `voices/`, `models/`, `venv/`, `_deploy/USER.md`,
`.env` files, keys and tokens. They are in `.gitignore`. Start from `config.example.json`.
