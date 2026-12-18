# Brief: the app side of order, steady names and fast halves (id `app-order`)

Read `prometheus/CONTRACT.md`, `prometheus/briefs/app.md`, `prometheus/TOOLS.md`, `prometheus/reports/app.md`, then `prometheus/briefs/order.md` and the section "Order, names, fast halves" in `prometheus/reports/engine.md` (the engine side, already built and checked). You own `prometheus/app.py`, `prometheus/mcp.py`, `prometheus/tool.py` and `prometheus/TOOLS.md`. Add a section "Order, steady names, fast halves" to `prometheus/reports/app.md`. Write the report early and keep it true.

Do not edit `prometheus/window/` (another builder is working there), the engine or the judge. If the window needs a change to show something, describe it exactly in the report.

The engineer talks to an agent, and the agent drives these tools. Every answer starts with one plain sentence to read aloud. The engineer decides; the app never picks a direction, a piece or an order.

Five parts, in this order. Finish a part, run its checks, write its lines, then start the next. A part left half done must break nothing.

## Part 1: a tool for the halves' step

The engine now takes `{"kind": "order", "piece": "cavity" | "core", "step": n}`. Give the agent a tool for it (suggested name `set_step`, arguments `piece` and `step`), through all three doors (`/tool/...`, `mcp.py`, `tool.py`) and in `TOOLS.md`.

- The answer says what happened in the engineer's words: "The cavity now opens at step 1, before the pin." or "The cavity cannot open at step 1: slider-4 is in its way by 1.9 mm. It still opens after the sliders." Take the facts from the engine's line; do not invent any.
- `decisions` and the session file show it like any other decision, and `undo` takes it back.
- For a piece that is not the cavity or the core, refuse in plain words and say how to do it (add the piece with a step).

## Part 2: piece names that hold

After an undo, the engine renumbers pieces that have no name, so `slider-4` can become `slider-3` and the agent points at the wrong piece. The engine now honours `"name"` on a decision.

- When a decision that makes a piece is recorded, the app gives it its name once (the next number for its kind above the highest in use on that part) and sends it to the engine as `name` on every build from then on. The name is kept in the session file, so a restart and replay give the same names.
- Pieces made by `guess` and then kept with `keep` get names the same way at the moment they are kept.
- Check: four sliders, undo the second, the other three keep their names; restart the app, replay, same names; add a fifth, it takes the next number.

## Part 3: caught lumps keep their names over a restart

`name_lumps` keeps a book of steady lump names in memory. After a restart the replay numbers them afresh, and the names differ from before.

- Save what is needed in the session file and restore it, so the names after a restart are the names before it.
- Check: the six-hook ring, free two lumps by name, restart, the four that remain have the names they had.

## Part 4: a refused decision does not stay in force

Today, when the engine answers `made: false` for a new decision, the decision still sits on the list until someone undoes it.

- A decision the engine refuses outright (nothing made) is taken off the list again in the same call. The answer still says why, and that nothing changed. A decision that is made in part stays, as today.
- Check: a wall slider pushed into the part; a cavity step that cannot work; the list afterwards.

## Part 5: halves at once, ways when asked

`engine.build(..., ways=False)` returns halves and caught lumps in about 0.3 s at any pull (2 to 3 s with ways). `engine.ways(built, lump=None, budget=...)` gets the proved ways out afterwards.

- `set_pull`, `open_file`, `switch_part` and every decision build with `ways=False` and answer at once.
- The app then gets the ways in the background and adds them to the result the window reads, as a new version of that result, so the window's usual refresh picks them up. A newer build cancels or ignores an older search.
- `caught` and `free_lump` with `way` need the ways: they wait for the search (inside the time budget) and say so plainly if a lump's ways are not known yet.
- Keep the engine's own kept-state rules in mind: `ways()` answers `unavailable` when the kept build is gone. Then build once the old way.
- Report seconds for `set_pull` on four angled pulls before and after, and how long until the ways are in the result.

## Also

- `view` read straight after a build can be one result behind. Find why and fix it, or say why not.

## Rules

- Your test copy of the app runs on port 8772 with its own `--home` folder in your scratch folder. **Port 8765 is the owner's running app: never call it and never start anything on it.**
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- No rule may look at a file name, case name or part name.
- The safety rules of the app stay exactly as they are (this machine only, own pages only, JSON only). Run the checks for them from `prometheus/briefs/app.md` again at the end.
- The session's decisions list stays append-only apart from `undo` and Part 4. Old `session.json` files must still replay.
- Say what does not work and what you did not check.
