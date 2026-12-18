# Report: the self-check (id `selfcheck`)

**Run it:** `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe -B prometheus/tests/run.py quick|full` (also `--port N`, `--only name[,name]`, `--list`). It prints one line per check (PASS/FAIL, seconds, what held or the one fact that failed), a total, and exits 0 only when every check passed. It starts its own app on port 8774 with a fresh `--home` in a temporary folder, stops exactly that process at the end, refuses to run on 8765, and removes its temporary folders. Plain standard library; the engine checks need the project's Python (numpy, manifold3d, OCP).

Files: `prometheus/tests/run.py` (the list and the table), `harness.py` (the app on a spare port, `Fail`), `checks_engine.py`, `checks_app.py`, `checks_window.py`.

## Result on the code as it stands (this worktree, other builders running, so timings are noisy)

quick: 19/20 passed in 91.9 s. full: 19/20 passed in 155.3 s. Both fail on the same one check, `doors-refusal-has-do`, a real fault (below).

```
full: PASS/FAIL  check                    seconds  what held
PASS  window-ids                  0.0 s  38 looked-up ids and 17 icon symbols all present in index.html
PASS  window-files                0.0 s  4 files loaded by index.html all exist and are not empty
PASS  window-scripts              0.0 s  3 scripts balanced (app.js, pm-gl.js, pm-mesh.js); a reader, not a parser
PASS  app-flow                    6.3 s  7 list rows; sliders 1-4 made, cavity step 1 set and undone
PASS  app-refusals                4.5 s  refused slider and refused step left the 5-row list as it was
PASS  app-names-after-undo        4.5 s  after undoing slider-2: 1, 3, 4; the wall again becomes slider-5
PASS  app-restart-replay         10.7 s  box 6 pieces, 2 lumps; ring 4 pieces, 4 lumps: names and points the same after restart
PASS  app-angled-pull            28.6 s  set_pull median 0.53 s (bound 2.0), slowest 1.07 s over 4 pulls; caught then listed ways for every lump
PASS  doors-agree                 3.2 s  faces and decisions equal over HTTP, tool.py and mcp.py; 17 tools listed alike by all three
PASS  doors-every-tool            4.5 s  16 listed tools answer with a sentence (undo is in the flow check); an unknown tool is refused
FAIL  doors-refusal-has-do        0.0 s  8 of 11 refusals have no "do": set_step, open_file, switch_part, set_pull, free_lump, add_slider, add_core_pin, add_pin; e.g. Tools.set_step() missing 2 required positional arguments: 'piece' and 'step'
PASS  safety                      2.2 s  9 header and body rules, 7 path escapes 404, no Access-Control header, not reachable on 192.168.1.164
PASS  engine-official-halves     12.2 s  9/9 strict pass; caught 15348.6 mm3 = engine.md 15348.6
PASS  engine-official-guess      24.5 s  9/9 strict pass; caught 0.0 mm3 = engine.md 0.0
PASS  engine-hard-halves          5.7 s  12/12 strict pass; caught 23227.5 mm3 = engine.md 23227.5
PASS  engine-hard-guess           6.6 s  12/12 strict pass; caught 1000.0 mm3 = engine.md 1000.0
PASS  engine-wall-sliders         4.7 s  1..4 sliders strict pass each; last caught 492.6 mm3; formed mm2 1960/3080/1960/2785
PASS  engine-cavity-step          7.2 s  cavity 1 strict pass; cavity 1 refused (... bites slider-4 by 1.8643 mm), order stays at 3
PASS  engine-names                3.5 s  given names hold across a left-out decision; duplicate, wrong-kind and malformed names refused
PASS  engine-ways-deferred       26.2 s  box +Z 2 lumps; box odd pull 7 lumps: same lumps, ways() complete; 5 ways taken as decisions free what they say, strict pass
full: 19/20 checks passed in 155.3 s  FAILED: doors-refusal-has-do
```

```
quick (same 20 checks, smaller): 19/20 in 91.9 s
  differences: the four case checks run the first 3 cases of each set and do not compare totals (3 cases pass strict:
  official halves 2004.3 mm3, official guess 0.0, hard halves 16951.1, hard guess 0.0); app-angled-pull tries 1 pull
  (1.17 s) instead of 4; engine-ways-deferred replays 1 way (+Z box) instead of 5 and does not replay the odd pull.
  Seconds: app-flow 6.7, refusals 4.6, names 4.6, restart 11.8, angled 7.9, doors 2.9 + 5.0, safety 2.3, official halves 3.5,
  official guess 9.9, hard halves 2.2, hard guess 3.1, wall sliders 5.1, cavity step 7.3, names 4.1, ways 10.7.
```

## The one real fault found

`doors-refusal-has-do` (contract: "A refusal also has `error` and `do`"). Called with no arguments, 8 of 11 refusing tools (`set_step`, `open_file`, `switch_part`, `set_pull`, `free_lump`, `add_slider`, `add_core_pin`, `add_pin`) answer `{"say": "Wrong arguments for X.", "error": "Tools.X() missing N required positional arguments: ..."}` with no `do`, and the `error` is a Python message. Nothing is wrong with the engine. This check fails until the app gives a `do` there; I did not edit the app. Also noted, not failed: on the box's odd pull (0.2, -0.5, 0.84) `engine.ways()` returns a lifter way next to each slider way that the default (ways-on) build does not list, so the two are not identical; the check asks only that `ways()` contains every way the default build offers and that each frees what it says.

## What each check catches (each can fail)

I proved each family can fail by breaking a copy of the project (a scratch copy, deleted) and running the one check: renaming `id="tl-head"` in index.html (window-ids failed: "tl-head (app.js)"); renaming a script in index.html (window-files); cutting the last `})();` from app.js (window-scripts: "{ is never closed"); turning the Origin guard off in app.py (safety: "foreign Origin: HTTP 200, expected 403"); asking for ways in `set_pull`'s build (app-angled-pull: 2.96 s against 2.0); dropping a field in tool.py (doors-agree: "differently from HTTP in: ['part']"); making `engine.ways()` return nothing (engine-ways-deferred); making the engine never build (official-halves and wall-sliders: "0 cavities, exactly one is needed"). The other checks were not broken by hand; their breakage list is below and rests on reading the pass rule.

- **window-ids**: an element id any script looks up (`$('x')`, `getElementById`, `querySelector('#x')`) is missing from index.html, or a `<use href="#">` / `icon('x')` symbol is not defined. Not seen: ids built at run time from variables, and ids a script looks up only on a path that runs later.
- **window-files**: index.html loads a script, stylesheet or image that is missing or empty.
- **window-scripts**: a script cut short, an unclosed string, comment, regex, template or bracket, a merge marker. There is no JavaScript engine on this machine (no node, and the Windows script host is ES3), so this is a reader of strings, comments, regexes, templates and bracket nesting, not a parser. It does not catch a misspelt word, a wrong argument or a runtime error.
- **app-flow**: open, pull, four sliders (pieces `slider-1..4, cavity, core`, window result agrees with the answer), `set_step` cavity 1 applied and listed, undo removes it, `session.json` written.
- **app-refusals**: a slider pushed into the part and a cavity step 1 before walls at step 2 are refused, with a sentence, leave the list and the pieces exactly as they were.
- **app-names-after-undo**: undoing slider-2 leaves 1, 3, 4; the same wall again is `slider-5` and forms that wall.
- **app-restart-replay**: restart, reopen the saved `session.json`: same piece names on the box (after an undo) and on the ring (two lumps freed), same caught-lump names and points; freed lumps are gone, the others keep their names.
- **app-angled-pull**: `set_pull` at an angle answers with the median of the pulls under **2.0 s** (measured 0.43-0.48 s on a quiet machine, 0.5-1.3 s with other builders running, 2.2-3.0 s when ways are searched first: 2.0 s sits under the slow path but over a loaded machine), straight afterwards `ways_status` is still `pending` (a signal that does not depend on speed), and `caught` then waits and returns every lump with at least one way (and a final status of complete or partial, never pending). On the box every lump has a way; a part with a lump that truly has none would need this rule changed.
- **doors-agree**: `faces` and `decisions` equal over `POST /tool/...`, `tool.py` and `mcp.py` over stdio once timing fields are removed; the MCP text block equals its structured answer; `tools/list`, `tool.py --list` and `/tools` name the same tools in the same order.
- **doors-every-tool**: every listed tool, called with no arguments, answers JSON with a sentence in `say`, no crash and no HTTP 500; an unknown tool is refused with a sentence (`undo` is left out; the flow check runs it).
- **doors-refusal-has-do**: see above.
- **safety**: own JSON call 200; own Origin 200; foreign Origin 403 (POST and GET); foreign Host 403 (POST and GET); `text/plain`, form and multipart bodies 415; seven path escapes (`/../../app.py`, encoded dots, `%2f`, `%5c`, `/window/../`) all 404 and none returns source; no `Access-Control-*` header on POST, GET, `/` or an OPTIONS preflight; not reachable on the machine's own network address (found with `gethostbyname_ex` and a UDP connect that sends nothing; if the machine has only 127.0.0.1 the line says so and the part is not tried).
- **engine-official-* / engine-hard-***: the nine official and twelve hard cases, halves and guess (`PROMETHEUS_GUESS=1`), each built by `python -m prometheus.engine` in its own process (as the judge's scoreboard does) and judged by `swarm/judge/strict.py`; in full mode the caught total must equal the number in `prometheus/reports/engine.md` (read from its first table by row name, within 1 mm3; built-in copy of the same four numbers if the table is gone, and the line says which was used). Quick runs the first 3 cases of each set and compares no totals.
- **engine-wall-sliders**: one chosen slider on each of the four outer walls (found from geometry alone), added one at a time, each build judged strict, each formed to at least 90% of the asked area.
- **engine-cavity-step**: cavity step 1 proves and passes strict; with the walls at step 2, cavity 3 proves, then cavity 1 is refused with a reason, the cavity stays at step 3, and the mold still passes strict.
- **engine-names**: given names `slider-3`, `slider-1` hold, the rest take the lowest free numbers; leaving a decision out does not move a given name; a name taken twice, a wrong kind (`lifter-1` on a slider) and `slider-01` are refused.
- **engine-ways-deferred**: `ways=False` gives the same lumps (names, volumes, points) as the default and carries no ways, on +Z and on an odd pull; `ways()` is complete and contains every way the default build offers; each way taken as a decision (all on +Z, the first three lumps' first way on the odd pull, full mode only) is made, frees at least what it says (0.5 mm3 slack) and passes strict.

## What the suite does not cover

- Any browser behaviour: drawing, clicking, the timeline, `window.prometheus`, whether the window shows ways when they arrive, the `view` and `picture` tools (they need the window and are only called with no arguments).
- JavaScript correctness beyond structure (no engine to run it), and CSS.
- The caught-lump demolding score and whatever the other builders add after this was written; only tools that exist today are called.
- Tools given real arguments beyond those in the checks: `add_pin`, `add_core_pin`, `guess`, `keep`, `switch_part`, a pulls-by-word (`view`, `face`, `hole`), the two-part example (`demo/assembly.step`), `cut`, `step` on sliders other than the walls case.
- Odd pulls under guess (the engine report's 24 odd guesses), job-file `"ways": false`, long sessions and memory, concurrent callers, the owner's port 8765 (never touched), Claude Code loading `mcp.example.json`.
- Strict judging of app results: the app checks look at its answers, not at the judge. The engine checks judge the engine, not what the app saved.
- Exact timing: bounds are loose (set_pull 2.0 s, ways wait 90 s, 300 s a case), so only a gross slowdown fails.
- `quick` compares no caught totals (only `full` does) and skips the odd-pull replay and three of the four angled pulls.
