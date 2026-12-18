# Brief: the app, its two doors and the window (id `app`)

Read `swarm/CONTRACT.md`, then `prometheus/CONTRACT.md`. You own everything in `prometheus/` except `engine/`, `CONTRACT.md` and `briefs/`. Your report goes to `prometheus/reports/app.md`.

Last night's pieces were built apart and never joined: the tool server called the wrong engine, no window was connected to it, and three windows named the same controls three ways. Your job is the join. One person owns both sides of every seam this time, and that person is you.

## What the owner will do with it

He is a product engineer. He talks to Claude in the desktop app, by voice. The window sits in a pane beside the chat. He says "open this file", "pull the lid at 15 degrees off Z", "what is caught?", clicks a face and says "make that a slider straight out of this face", drags the timeline to watch it open, stops halfway and orbits. Each answer should be on screen within a few seconds. He does not click buttons to build things. The mouse is for pointing and for the timeline.

## What you start from

- `swarm/vocabulary/vocab-f/` : round 1's tool list and server (`TOOLS.md`, `server.py`, `geometry.py`, report in `swarm/reports/vocab-f.md`). The list of decisions, undo, steady lump names and the direction words are worth keeping. It spoke MCP itself and ran a slow stand-in engine as a child process; both change.
- `swarm/windows/calm-f/` : the window to carry forward (report: `swarm/reports/calm-f.md`). `swarm/windows/new-f/` has the written status line the owner should also get (report: `swarm/reports/new-f.md`).
- `prometheus/engine/` : call only `read`, `build`, `save`. Right now it is a stand-in that ignores decisions, always guesses, and gives no `ways` and no `faces`. The real engine is being built behind the same three functions and is merged in when you are both done. Write to the contract, not to the stand-in: when `ways`, `decisions`, `as_decision` and `faces` are there, your tools and window must use them. Test those paths with hand-written results where the stand-in cannot produce them.
- Sample results for the window: `swarm/samples/`.

## What to build

1. **`prometheus/app.py`**, as the contract describes: one program on 127.0.0.1 that holds the session, keeps the engine imported (import it at start, off the main thread, so the first call is quick), serves the window, and answers tool calls. Follow the safety paragraph exactly.
2. **The tools.** Start from the twelve and change what the new engine makes possible:
   - `set_pull` builds halves only and says what is caught.
   - `caught` reports each lump with its note and the engine's proved ways out. Drop the tool-side guessing in `geometry.py`.
   - `free_lump` and `add_pin` record a decision, rebuild, and say whether the piece was made, how much it freed, how much is left, and what stopped it, from the engine's `decisions` report.
   - `guess` ("show me what it would take") builds with the engine's own choice on everything still caught. It is recorded as one entry that can be undone. `keep` turns named guessed pieces, or all of them, into ordinary decisions using their `as_decision`.
   - `view`, `clicked` and `picture` go through the bridge to the window. `picture` returns the image to MCP and saves a PNG.
   - Every answer starts with `say`. A refusal says what would fix it. A tool never decides.
3. **Two doors**, `prometheus/mcp.py` and `prometheus/tool.py`, both thin: they forward to the app and start it if it is not running. `mcp.py` must work when Claude Code starts it from a `.mcp.json` entry; write that entry as `prometheus/mcp.example.json` and do not install it anywhere.
4. **The window**, as the contract describes. The points most likely to go wrong:
   - The timeline and the camera survive a new result arriving. Prove it by reading the values back before and after a rebuild.
   - The pane is often hidden or small, and animation frames may not fire there. Drawing must not depend on them: draw when something changes, with a timer as fallback.
   - Solid pieces once the mold is open, see-through when it is closed so the part shows. Section cut with filled faces stays.
   - One written line says what just happened, in words ("Pull set to +Z 15°. Two lumps caught.").
   - It must read as a finished small tool, not the frame of a big CAD program. No toolbar of build buttons, no model tree.
5. **`prometheus/TOOLS.md`**: the tool list as it now is, one table, plus the names on `window.prometheus`.

Keep it small. Round 1's server was 930 lines and its window 1,700; this should not be much more than the two together.

## How to check it, and what to put in your report

- Run the app on a spare port (8766 or above; leave 8765 free) and open it in a real browser. Drive it only through `tool.py`, the way an agent will.
- A full conversation on the six-hook ring (`examples/six-hook-ring.step`, pull 0 0 1) and on the angled lid (`examples/lid-45-degrees.step`, pull 0 0.7071 0.7071): open, set the pull, ask what is caught, free a lump, undo it, guess, keep, move the timeline, section, click a face and read it back, take a picture. Save the transcript as `prometheus/reports/app-transcript.txt` and two or three pictures beside it.
- `mcp.py` answered `initialize`, `tools/list` and one `tools/call` over standard input/output.
- A request with a foreign `Origin` or `Host` is refused. Show the status codes.
- Seconds from a tool call to the answer, and from the answer to the window showing it.
- What does not work, and what you did not check.
