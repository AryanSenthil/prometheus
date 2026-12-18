# Job `eyes`: what the agent is told, and the first-answer test (round 3, pick 2, instructions side)

Branch `build/eyes`, cut from `draft` (d843d57). Ports 8797 to 8799. Written 18 December 2026, evening, and kept
current while working. Status: **in progress**.

## Plan

1. Write `prometheus/tests/first_answer.py`: start the app on a port of mine, run a fresh small-model agent from the
   repository root with only the repository's instructions and a STEP path, through the command-line door, keep its
   first answer and the tools it called, check five things, read the decision log.
2. Run the "before" (today's texts, today's tools) on the housing, a round part and a tilted part. Paste the answers.
3. Write the new texts: `INSTRUCTIONS` in `prometheus/app.py` (text only), the root `CLAUDE.md` ("When the person
   names a STEP file" and "The rule"), a "Look first" section at the top of `prometheus/TOOLS.md`.
4. `run.py quick --port 8798`: 32 checks.

## Findings so far

- **Which CLI the machine has.** No `claude` on the PATH of Git Bash or PowerShell. Claude Code 2.1.352 is present as
  the desktop app's own copy (under the app's data folder in `%LOCALAPPDATA%`), and this session's environment names
  it in `CLAUDE_CODE_EXECPATH`. Codex CLI 0.178.0 is installed and signed in (ChatGPT); its config has no MCP
  servers. The repository has no `AGENTS.md`.
- **The Claude Code CLI cannot run a model from inside this session.** A one-word test (`-p "Reply with the single
  word ok." --model haiku --tools "" --max-budget-usd 0.02`) answered `api_error: no_credential`, cost 0, with
  "Programs started in a Claude app session can't use the app's sign-in, but subagents can". `claude auth status`
  says `loggedIn: false` with and without the host's messaging variables. The CLI has no login of its own on this
  machine (no credentials file). So `claude -p --model haiku` needs one human action: `claude auth login` in a
  terminal, once.
