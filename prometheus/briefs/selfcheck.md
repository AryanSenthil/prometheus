# Brief: one command that proves the build still works (id `selfcheck`)

Read `prometheus/CONTRACT.md`, `prometheus/TOOLS.md` and the last sections of `prometheus/reports/engine.md` and `app.md` first. You write only `prometheus/tests/` (new) and `prometheus/reports/selfcheck.md` (new). You change no other code. Write the report early and keep it true.

## Why

Several builders change this project at once, and one coordinator checks their work by hand with throwaway scripts. That does not scale. Build the check once, so that after any change one command says whether the things the owner relies on still hold.

    python -B prometheus/tests/run.py quick      under 2 minutes
    python -B prometheus/tests/run.py full       under 8 minutes

It prints one line per check (name, pass or fail, seconds, and on a fail the one fact that failed), a total, and exits with 0 only when everything passed. No test framework: plain Python, nothing to install. It starts and stops its own copy of the app on a spare port (default 8774, `--port` to change) with a fresh `--home` in a temporary folder, and never touches port 8765.

## What it must cover

Take the coordinator's throwaway scripts as a starting list, then make them proper checks with clear pass rules. They are in `C:\Users\<user>\AppData\Local\Temp\claude\s\<id>\scratchpad\`: `order_check.py`, `cold_fast.py`, `box_check.py`, `app_check.py`, `app_check2.py`, `app_safety_mine.py`, `win_check.py`.

1. **Engine, under the strict judge** (`swarm/judge/strict.py`): the official nine and the hard twelve (`swarm/hard-parts/hard-f/cases.json`), halves mode and guess mode, with the caught totals compared with the numbers in `prometheus/reports/engine.md` (full mode; quick runs three cases of each).
2. **Engine decisions:** four wall sliders on the box, each judged; a cavity step that works and one that is refused with the last proved order kept; names given on decisions hold; `ways=False` gives the same lumps as the default and `ways()` then gives ways that free what they say.
3. **The app, through its HTTP door:** open, set a pull, four sliders, `set_step`, undo; a refused decision is not left on the list; piece names after undoing a middle slider; restart, reopen the saved `session.json`, same piece names and same caught-lump names and points; an angled pull answers fast (state the bound you chose and why) and `caught` then waits for the ways.
4. **Three doors agree:** one call through `POST /tool/...`, `prometheus/tool.py` and `prometheus/mcp.py` (over stdio) gives the same answer, and every tool the app lists is callable.
5. **Safety:** own JSON call 200; foreign `Origin` 403; foreign `Host` 403; `text/plain` and form bodies 415; path escapes 404; no `Access-Control-Allow-Origin` header; not reachable on the machine's network address.
6. **The window, without a browser:** every element id that `window/app.js` looks up exists in `window/index.html`; every file `index.html` loads exists; `app.js` and the other scripts parse (find a way that needs no install, or say that you could not).

Each check must be able to fail. A check that cannot fail is worse than none: for every check, say in the report what breakage it catches.

## Rules

- Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Stop only programs you started.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- No check may depend on a file, case or part name beyond naming the example it opens.
- Other builders share this machine, so timings are noisy: choose time bounds with room, and say what they are.
- Say what the suite does not cover.
