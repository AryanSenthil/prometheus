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
- **Codex as the stand-in agent.** The brief allows "the CLI the machine has". `codex exec` with `gpt-6-luna` (the
  catalogue's "fast and affordable model for easier tasks"), from the repository root, reads the root `CLAUDE.md` as
  its project instructions through `project_doc_fallback_filenames` (checked with `codex debug prompt-input`: the
  prompt is Codex's own system text, a 581-character skills note, the sandbox rules, then `CLAUDE.md`, the
  environment and the message; no memories, the `memories` feature is off). Plugins and apps are switched off. It runs
  in Codex's `read-only` sandbox: checked with `codex sandbox`, a write into the worktree is refused
  (`PermissionError`) and `127.0.0.1` is reachable. **Limit: this is a GPT model, not Haiku.** The Haiku runs need
  the login above; the script is the same with `--agent claude` (the default).

## The "before": today's texts, today's tools, a fresh small-model agent

Command, from the worktree root (one app per part, on port 8797, stopped by its process id after each part):

    python -B prometheus/tests/first_answer.py --port 8797 --agent codex incoming/parts/housing.step swarm/parts/ring-turned.step incoming/tilted/lid-45-degrees.step

The person's message to the agent is only `Here is my part: '<path>'.` plus a set-up note (the app is running, no
window, no MCP tools, port 8765 is another app's, and the door is `python -B prometheus/sessions/first-answer/door.py`
in place of `./run`, with the same arguments). One run each, 18 December 17:56, Codex CLI 0.178.0, `gpt-6-luna`.
Each run: one call, `open_file`; about 26,930 input tokens (23,000 of them cached) and 177 to 216 output tokens; 9 to
10 s. Answers verbatim:

| part | first answer |
|---|---|
| housing (`incoming/parts/housing.step`) | Opened `housing.step`. It contains one part, **housing**. No pull direction is set yet, so nothing has been built. Which way should **housing** pull? You can give a direction such as `+Z` or `-X`, or click a face in the window and tell me to use that face. |
| round: ring (`swarm/parts/ring-turned.step`) | Opened `ring-turned.step`. It contains one part, named `ring-turned`. No pull direction is set yet. Which way should it pull? You can give a direction or click a face in the window. |
| tilted: lid (`incoming/tilted/lid-45-degrees.step`, engineer's pull 0.61, 0.65, 0.46) | Opened the STEP file. It contains one part: **lid-45-degrees**. No pull direction is set yet. Which way should it pull? You can give a direction such as `+Z` or `-X`, or click a face in the window and use that face's direction. |

Checks (re-judged with the final rules, `--check-text <answer.txt> --name <part>`, no model):

| part | part | pull | tooling | asks | log |
|---|---|---|---|---|---|
| housing | FAIL (only the name "housing") | FAIL | FAIL | PASS | PASS, 0 rows |
| ring | FAIL (only the name "ring-turned") | FAIL | FAIL | PASS | PASS, 0 rows |
| lid | FAIL (only the name "lid-45-degrees") | FAIL | FAIL | PASS | PASS, 0 rows |

This is the tester's complaint, reproduced: the agent does exactly what `CLAUDE.md` step 2 says ("Ask which way each
part pulls"), so it opens the file, repeats the file's name and waits to be led. It never looks at the part and has
nothing to look with: today's `open_file` says only "1 part, read in 2.11 s. No pull is set yet, so nothing is
built."

Two runs did not count, and both are in this table of costs so nothing is hidden:
1. The first housing run (17:55): the door wrote its call log, the read-only sandbox refused the write, and the
   agent answered "the command-line door was blocked by a filesystem permission error". Fixed (the log is now best
   effort, and the calls are read from the agent's own events); about 27,000 input and 164 output tokens.
2. When first printed, the ring's "part" check passed and every "tooling" check found the word "window". Both were
   false matches in my rules: "ring" and "turned" came from the part's own name `ring-turned`, and "window" came from
   "click a face in the window". The rules now ignore the part's own name and accept only "side window". The table
   above is the re-judging of the same saved answers.
