# Job `eyes`: what the agent is told, and the first-answer test (round 3, pick 2, instructions side)

Branch `build/eyes`, cut from `draft` (d843d57). Ports 8797 to 8799. Written 18 December 2026, evening, and kept
current while working. Status: **done, except the Haiku runs**, which need a sign-in this machine does not have
(see "Which CLI the machine has"); the "before" was run with Codex's small model instead.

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

## The three texts, old beside new

Written to be read once by an agent and to sound plain if read out; I read them through as written, nothing more. Not
read aloud with a voice, and not yet read by an agent with `look` and `try` present: that is the "after", at the
merge.

### `INSTRUCTIONS` in `prometheus/app.py` (what an MCP client is told on connect): 60 words, now 139

Old:

> Prometheus turns a pull direction into a tooling concept and shows what is caught. Decisions belong to the engineer: never choose a pull, slider, lifter or pin yourself. Report what is caught and the proved ways out, and ask. Use guess only when the engineer asks what it would take. Every answer starts with "say": one sentence to read aloud.

New:

> Prometheus turns a plastic part into an injection-mold concept and shows what is caught. Look before you speak: open_file answers with each part's draft mold and the current part's card, and look gives the card again with numbered pictures; read them. In your first answer say what the part is in two sentences, propose a pull and the sliders, lifters or pins it needs, with your reasons and the alternative you weighed, then ask. When two options are close, try each first: try answers in about a second and records nothing. The engineer decides: record a pull or a piece only when they have agreed to it. A draft is not proved until the exact build has checked it. Use guess only when they ask what it would take. Every answer starts with "say": one sentence to read aloud.

### Root `CLAUDE.md` (the tester's Claude), "When the person names a STEP file" and "The rule": 177 words, now 485

The setup, window, tools and comments sections are unchanged; the intro's last sentence now reads "You drive the app
with its tools, look at the part and say what you would do; the person looks, points and decides."

Old:

> ## When the person names a STEP file
>
> 1. Open it (`open_file` with its full path) and say what is in it: the parts, by name.
> 2. Ask which way each part pulls. A face they click can be the direction: `clicked` shows which face it was, then
>    `set_pull` with `face` (or `-face`). Use the direction they give, in their words.
> 3. Building comes with the pull: say what is caught (`caught`: each lump, its score and the proved ways out, best
>    first), and ask which way out they want before `free_lump`, `add_slider`, `add_pin` or `add_core_pin`.
> 4. `view` turns, opens and cuts the model while you talk; `picture` shows you what the window shows. After a part's
>    first build, `view look_from=fit` brings the whole mold into the window.
>
> ## The rule
>
> Decisions belong to the engineer. Never choose a pull, slider, lifter or pin yourself; report what is caught and the
> proved ways out, and ask. Use `guess` only when they ask what it would take. Every tool answer starts with `say`: give
> the person that sentence.

New:

> ## When the person names a STEP file
>
> Look first, then give your opinion, then ask. The person wants a discussion with someone who has seen the part, not
> to lead you by the hand.
>
> 1. Open it (`open_file` with its full path). For each part the answer carries a draft mold made from the part itself:
>    a pull, the other pulls ranked with what each catches, and the caught lumps numbered, each with its name and a
>    proposed way out. For the current part it also carries the card, one screen of words and numbers. When a part's
>    draft is still coming, `look` returns it.
> 2. Look. `look` gives the card again and three or four pictures with the lumps numbered as in the card
>    (`pictures`: PNG files; read each one). Read the card and look at the pictures before you say anything.
> 3. Say what the part is, in two sentences: what kind of part, how big, its main features.
> 4. Propose the pull and the tooling. Say which way it pulls and why, what that leaves caught, by number ("lump 2, the
>    snap ledge under the rim"), and a slider, lifter or pin for each, with the way it moves. Name the pull or the
>    piece you weighed against it and why it came second. When two options are close, `try` each first (a pull, or a
>    lump with a way out): it answers in about a second and records nothing.
> 5. Ask, in one question they can answer with a word: "Shall I build it on +Z?", "Slider or lifter for lump 3?"
>
> When they agree, record their word: `set_pull` with that direction builds the exact halves, and `keep` with a
> lump's number or name records its proposed way out and builds it. When they choose otherwise, `free_lump`,
> `add_slider`, `add_pin` and `add_core_pin` record what they chose; a face they click can be the direction
> (`clicked`, then `face` or `-face`). After the exact build, `caught` says what is really caught and the proved ways
> out, best first; that replaces the draft. `view` turns, opens and cuts the model while you talk, and `picture`
> shows you the window. After a part's first build, `view look_from=fit` brings the whole mold into the window.
>
> ## The rule
>
> You propose; the engineer decides. Give your opinion with its reasons, then ask. Record a pull, a slider, a lifter
> or a pin only when they have agreed to it, in their own words or with a yes to yours: `open_file`, `look` and `try`
> record nothing, and nothing you propose is recorded until then. Say plainly what is a draft and what is proved: the
> draft comes from a coarse grid and is not proved until the exact build has checked it. Use `guess` only when they ask
> what it would take; it goes into the log. Every tool answer starts with `say`: give the person that sentence.

### `prometheus/TOOLS.md`: a new "Look first" section at the top

There was none: the file began with how to start the app and the tool table. The new section names `open_file`'s
`draft` and `card`, `look` and `try` with the arguments contract section 4 gives them, says what to put in the first
answer, and that only the engineer's word records anything. The tool entries for `look` and `try` are `quick-app`'s.

## `prometheus/tests/first_answer.py`

    python -B prometheus/tests/first_answer.py --port 8797 PART.step [PART.step ...]               the Claude agent (Haiku)
    python -B prometheus/tests/first_answer.py --port 8797 --agent codex PART.step [...]           the Codex agent
    python -B prometheus/tests/first_answer.py --port 8797 --dry PART.step                         no model: app, door, log
    python -B prometheus/tests/first_answer.py --check-text answer.txt --name housing              no model, no app

Per part: starts its own app on `--port` with its session home under `prometheus/sessions/first-answer/<time>/<part>/`
(git-ignored), writes the door, runs one agent from the repository root, reads the decision list from the app over
HTTP, stops the app by its process id, and writes `answer.txt`, `events.jsonl` (the agent's own event stream),
`door-calls.jsonl` and `verdict.json` beside the session. Prints each answer, each check with the words it matched,
and "N of M first answers pass all five checks". Exit 0 when all pass, 1 when any fails, 2 when it cannot set up.

**The five checks.** `part`: a kind of part (housing, ring, lid, cap...) and a size in mm or a shape word, not
counting the file name or the part's own name. `pull`: one sentence with a direction (`+Z`, `X axis`, a vector), a
pull word and a proposing word, with a reason word in it or in the next sentence; a bare question ("Which way should
it pull, +Z or -Z?") does not count. `tooling`: an undercut word (undercut, caught, snap, hook, side hole, lump,
balloon 3...) and a way-out word (slider, lifter, pin...). `asks`: a sentence ending in "?". `log`: the app's
decision list has no rows after the run. **These are keyword rules, not understanding**: they catch an agent that
waits, not one with a wrong opinion. Tried on the three real "before" answers (all fail part, pull and tooling) and
on two answers I wrote, one that waits and one that proposes (the first fails the same three, the second passes
all four text checks); nothing more.

**Port 8765 is never used.** The script refuses `--port 8765`, and refuses a port that already answers. The door it
writes deletes any `--port` the agent adds and sets `PROMETHEUS_PORT` to the test's: checked under Codex's sandbox
with `--port 8765` appended, the answer came from the test's app. The Claude agent can run only the door (`--tools
Bash,Read,Glob,Grep`, `--allowedTools` the door's command line, `--permission-mode dontAsk`), has no MCP servers
(`--strict-mcp-config`; its first event lists `"mcp_servers":[]`), no user settings (`--setting-sources
project,local`), no skills or slash commands (`--disable-slash-commands`; first event `"slash_commands":[]`), and a
cost cap (`--max-budget-usd 0.50`). The Claude session variables that would make it not fresh are removed:
`CLAUDE_CODE_SIMPLE` (this session has it, and it skips `CLAUDE.md`), `CLAUDECODE`, the session id, effort and the
like. **The Codex agent is held less tightly**: it can run any command its read-only sandbox allows and reach any
port on `127.0.0.1`; the set-up note tells it port 8765 is another app's, and the script flags any command that names
8765 (none did in the three runs: each made one call, `open_file` through the door).

**Limits.** `Read` is allowed for the Claude agent without a folder limit, so it can read the pictures `look` writes;
it could also read other files. Auto-memory is switched off for the Claude agent (`CLAUDE_CODE_DISABLE_AUTO_MEMORY`,
`autoMemoryEnabled: false`) but that was not seen working, because no Claude run got past the sign-in. The Codex
prompt was inspected with `codex debug prompt-input` and the same switches, not inside the `exec` run itself.

## Not checked

- **Haiku.** Every Claude run on this machine stops at the sign-in (`no_credential`, cost $0). Needs `claude auth
  login` once, in a terminal, by the owner. Then the same command without `--agent codex`.
- **The "after".** `look`, `try` and the draft in `open_file` are on `build/quick-app` and `build/quick-engine`, not
  here. After the merge: `python -B prometheus/tests/first_answer.py --port 8797 incoming/parts/housing.step
  swarm/parts/ring-turned.step incoming/tilted/lid-45-degrees.step` (and with `--agent codex`). What I expect on the
  housing, if the card is as contract section 1 says: "a [boxy] housing about N mm across with side holes and snap
  ledges", a proposed pull with "it catches the fewest / N lumps", the lumps by number with a slider or lifter each,
  and a question. That is an expectation, not a result.
- Whether the new texts make a Haiku or a GPT agent propose with today's tools alone. Not run: it would cost runs, and
  the texts name `look` and `try`, which only exist after the merge.

## Self-check

`python -B prometheus/tests/run.py quick --port 8798`, run twice, about 186 s each: **31 of 32**, both times. The one
failure is `engine-ways-deferred`, "box odd pull: ways() status is partial". It is not this job's:

- The check calls the engine only (`engine().build`, `engine().ways`); it never loads `app.py`. Since `draft`
  (d843d57) this branch changes five files, none under `prometheus/engine/`, and not `checks_engine.py` or
  `harness.py` (`git diff d843d57 --stat`).
- Run alone (`--only engine-ways-deferred`) it failed twice more, 24.7 s and 24.8 s, the same way.
- **On an untouched copy of `draft`** (`git archive d843d57` without the package folder, port 8799) it fails the
  same way, 24.1 s.
- The machine was loaded: CPU 54% across 128 logical cores, 42 Python processes, the other builders of this round.
  `ways()` reports "partial" when its search runs out of its time budget. Two earlier checkers recorded the same
  failure under load (`check-native-b.md`, `check-share-comment.md`; the second also on a copy of its base).

The other 31 pass, among them `say-first-sentence` (31 answers each open with one plain sentence) and
`doors-every-tool`.

## Done when, as the brief puts it

| | state | how checked |
|---|---|---|
| The three texts written, side by side with the old | yes | sections above; `git diff d843d57 -- CLAUDE.md prometheus/TOOLS.md prometheus/app.py` |
| Read well aloud | read through as written; not read with a voice | |
| `first_answer.py` runs end to end, three parts, answers pasted, verdicts | yes, with `--agent codex` (`gpt-6-luna`); with the default Claude agent it runs to the model and stops at the sign-in (`no_credential`, $0) | commands above |
| It never uses port 8765 | refuses it; the door overrides any `--port`; no command named it in the runs | `verdict.json` `owner_port_named: false` for all three |
| No tool code changed | yes: in `app.py` only the `INSTRUCTIONS` string | `git diff d843d57 -U0 -- prometheus/app.py` |
| `run.py quick --port 8798` passes 32 | 31 of 32; the one failure fails the same on `draft` on this machine today | above |
