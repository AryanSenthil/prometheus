# Prometheus, round 2: one path end to end

Round 1 raced many attempts against each other. Round 2 does not. Three builders each own one piece, and the pieces must fit: the engineer talks to an agent, the agent calls a tool, the tool runs the engine, and the window beside the chat shows the result within seconds.

Read `swarm/CONTRACT.md` first for what Prometheus is and what the owner cares about (speed, any angle, truth, not perfection, the person decides). Its hard rules still hold, with these changes for this round:

- Your folder is the one named in your brief, not a folder under `swarm/`. Write only there.
- No special cases by file, case or part name. No downloads, no installs. No `git commit`, no `git push`.
- Finish with a report at `prometheus/reports/<your-id>.md`: what works, what does not, what you did not check, each with how you checked it. Under one page, plain words.

## Layout

```
prometheus/
  CONTRACT.md      this page (do not edit; if it is wrong, say so in your report)
  engine/          the engine as a Python package            owner: engine
  app.py           the one long-running program              owner: app
  mcp.py           door 1: MCP over standard input/output    owner: app
  tool.py          door 2: one tool call from the command line  owner: app
  window/          the page the app serves                   owner: app
  reports/
swarm/judge/       the judge                                 owner: judge
swarm/             everything else from round 1, read only
```

Python: `C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe` (numpy, scipy, manifold3d 4.0, OCP). Standard library otherwise. The page is plain HTML, CSS and JavaScript, no libraries, no build step.

## The change that matters most: the person decides

In round 1 the engines chose every slider and lifter themselves. That is wrong for this product. The rule now:

1. **A pull gives two halves and nothing else.** Whatever cannot leave with the cavity or the core is shown as caught, with the ways out the engine can prove.
2. **A side piece exists only because of a decision**: "slider from this lump, this way", "lifter here, stepping this way", "ejector pin here". The engine does exactly what was asked, proves it or says what stops it, and never changes the direction it was given.
3. **A guess is something the engineer asks for.** "Show me what it would take" runs the engine's own choice (what round 1 did) on everything still caught. Guessed pieces are marked as guesses, and each one says which decision would reproduce it.

## The engine (package `prometheus.engine`)

```python
from prometheus import engine

solids = engine.read(step_path)
# -> list, one per solid in file order:
#    {"tri": float array (n, 3, 3), outward facing, mm, file axes,
#     "faces": [{"kind": "plane"|"cylinder"|"cone"|"other", "area": mm2,
#                "point": [x,y,z], "axis": [x,y,z], "radius": mm}, ...]}   axis and radius for cylinders and cones
#    Remembered by file content, so a second read costs nothing.

built = engine.build(solids[i]["tri"], pull, decisions=[], guess=False, budget=8.0)
# -> an object the caller treats as opaque, and never raises for a decision that cannot be made

entry = engine.save(built, folder, name)
# writes the STL files under folder/name/ and returns the part entry below
```

`python -B -m prometheus.engine <job.json> <out-folder>` and `prometheus/engine/build.cmd <job.json> <out-folder>` do the same from a job file, so the judge can run it. The job file is round 1's, and a part may also carry `"decisions": [...]` and `"guess": true`.

A decision, as the engine receives it:

```json
{"id": "d3", "kind": "slider", "at": [x, y, z], "dir": [x, y, z]}
{"id": "d4", "kind": "lifter", "at": [x, y, z], "dir": [x, y, z], "step_mm": 3.5}
{"id": "d5", "kind": "ejector", "at": [x, y, z], "dir": [x, y, z], "diameter_mm": 4}
```

- `at` is a point in file axes. For a slider or lifter it picks the caught lump that holds the point, or the nearest one within 2 mm. For an ejector it is the point on the part where the pin touches.
- `slider`: the lump leaves in one straight move along `dir`, taking the steel in its way. If only a share of it can, that share becomes the piece and the rest stays caught.
- `lifter`: a short step along `dir` (the smallest that works, or `step_mm`), then out along the pull axis. Try leaving with the core (against the pull) first, since that is how a real lifter works, then with the cavity. The piece says which.
- `ejector`: a round pin of steel from `at` running along `dir` (away from the part) to the face of the block. `dir` is usually against the pull. If the pin would pass through the part again it is not made.
- Decisions are applied in the order given. Each is independent of the ones after it.

The part entry in `mold.json` (`"format": "prometheus-mold-3"`). Everything in round 1's entry stays (`name`, `pull`, `part`, `block`, `pieces` in leaving order with `name`, `role`, `mesh`, `moves`, and `caught`, `seconds`). New:

```json
"pieces": [{"name": "slider-1", "role": "slider", "mesh": "...", "moves": [{"dir": [..], "mm": 12.0}],
            "by": "d3",
            "as_decision": {"kind": "slider", "at": [..], "dir": [..]}}],
"caught": [{"name": "caught-1", "mesh": "...", "mm3": 630.0, "at": [x, y, z], "note": "...",
            "ways": [{"kind": "slider", "dir": [..], "frees_mm3": 630.0, "whole": true},
                     {"kind": "lifter", "dir": [..], "step_mm": 3.6, "leaves_with": "core", "frees_mm3": 630.0, "whole": true}]}],
"decisions": [{"id": "d3", "made": true, "piece": "slider-1", "freed_mm3": 287.7, "left_mm3": 0.0, "note": "..."}]
```

- Roles: `cavity`, `core`, `slider`, `lifter`, `ejector`. (Round 1's `pin` for a steep slider is gone: a steep slider is a slider.)
- `by`: `"pull"` for the two halves, a decision id, or `"guess"`. `as_decision` is on every side piece: fed back as a decision with `guess` off, it gives the same piece.
- `at` on a caught lump is a point inside it, so `{"kind": ..., "at": lump.at, "dir": way.dir}` is a valid decision.
- `ways`: at most three per lump, best first, each one proved by sweeping in the mold as it stands. Empty when there is none, and then `note` says what blocks it.
- A decision that could not be made has `"made": false` and a `note` that says what it runs into, in words an engineer can repeat to a toolmaker.

Truth and speed, in this order:

- **Nothing unproved is written as a piece.** Before a piece goes into the result, sweep it along its whole path with the judge's own `sweep` and `bite` (in `swarm/judge/solids.py`) at the judge's limits. A piece that bites is not written as a piece: its steel is listed as caught, with a note.
- **Three seconds for an ordinary part**, counted with the package already imported. `budget` is a hard ceiling that covers every stage. What it cuts off is listed as caught with a note saying it was not worked out.
- Importing the package must be cheap. Open CASCADE is loaded only when a file has not been read before.

## The app (`prometheus/app.py`)

One program, started once, listening on `127.0.0.1` only: `python -B prometheus/app.py --port 8765 [--home <folder>]`. It holds the session (file, parts, the list of decisions, the latest build of each part), keeps the engine imported so builds stay fast, and serves the window.

| Address | What |
|---|---|
| `GET /` and other files | the window, from `prometheus/window/` |
| `GET /tools` | the tool list with JSON schemas |
| `POST /tool/<name>` | one tool call, JSON arguments in, JSON answer out |
| `GET /result/...` | the current result folder (`mold.json` and its STL files) |
| `GET /bridge/next` | the window waits here (up to 20 s) for something to do |
| `POST /bridge/done` | the window's answer to a call |
| `POST /bridge/click` | the window reports a click on a face |

Safety: bind to 127.0.0.1, send no `Access-Control-Allow-Origin` header, refuse a request whose `Host` is not `127.0.0.1` or `localhost` or whose `Origin` (when sent) is another site, and accept `POST` only as `application/json`. A page on the internet must not be able to drive this program.

The two doors both forward to the app and start it if it is not running:

- `python -B prometheus/mcp.py` speaks MCP on standard input/output (for Claude Code).
- `python -B prometheus/tool.py <tool> ['<json arguments>']` makes one call and prints the answer.

Tools start from round 1's list (`swarm/vocabulary/vocab-f/TOOLS.md`): `open_file`, `switch_part`, `set_pull`, `caught`, `free_lump`, `add_pin` (an ejector), `undo`, `decisions`, `view`, `clicked`, `picture`, and new `guess`. Every answer starts with `say`, one sentence fit to be read aloud. A tool never decides. Directions are numbers or the words `view`, `face`, `hole`, `pull`.

## The window (`prometheus/window/`)

Round 1's calm window (`swarm/windows/calm-f/`) is the starting point, with the written status line from `swarm/windows/new-f/`. It sits in a pane beside the chat, so it must work at about 800 by 600 and narrower.

- **The timeline never resets.** A new result arriving, a click, a part switch: none of them moves it or the camera. Only the engineer's own drag, or a `view` call, does.
- **No Play button.** The timeline is dragged. (Keep `play()` callable.)
- A new result is picked up by itself within a second of the build finishing.
- Caught lumps are red. Selecting one shows its note and draws its ways out as arrows. Guessed pieces look proposed, not decided.
- Each piece shows which way it goes as the nearest axis and the angle off it, for example `+Z` or `+Y 15°`.
- Small facts appear on the piece on hover or click. No face counts, no tables.
- `window.prometheus` is the one object the app drives through the bridge. Its names are listed in the app's report.
