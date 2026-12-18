# vocab-f report: tool list and tool server

Finished off another agent's half-done work. Files are in `swarm/vocabulary/vocab-f/`.

**Tools (12):** open_file, switch_part, set_pull, build, caught, free_lump, add_pin, undo, decisions, view, clicked, picture. Open/close, look, section and highlight are all one tool, `view`. See `TOOLS.md`.

**What works, and how I checked**
- Raw JSON-RPC over stdin/stdout (initialize, tools/list, tools/call, unknown method, call before opening a file): all answered correctly.
- All nine judge cases run through the server (open, set_pull, caught) and the saved folders are judged by `judge.py check`: 9/9 pass, 15,348.6 mm3 caught (same as the baseline). `python -B check_cases.py`.
- One bug fixed: the server rounded numeric pulls to 6 places, which made `skew-turned` fail the judge (bite 0.089 mm). Now 12 places; it passes.
- Ring conversation, undo/redo chains, switching parts, replaying a saved `session.json` (the replay said "Same as the saved record"), and bad input (zero direction, unknown lump, unknown part) all give sensible answers.
- Speed: a build is about 3 to 4 s (the engine's time); undo is instant when the build is cached; `caught` takes up to 2 s.
- Never decides: every piece and pull comes from a call; `caught` only reports.

**What does not work / not checked**
- The reference engine ignores piece decisions: `free_lump` and `add_pin` honestly report `piece_made: false`. The job file carries a `decisions` list a real engine must read. This is the biggest problem.
- Window tools (`view`, `clicked`, `picture`, and directions "view", "face", "hole") were not run against a window: `bridge.js` does not exist, so they only return "Window not connected." The hole-axis code in `geometry.py` was not tested.
- The "ways out" suggestion is not rotation-stable: `skew` finds a lifter for one lump but `skew-turned` (same part turned) finds none. A tool-side guess; the build is the proof.
- Only the first 12 lumps are described per `caught` call.

**Transcript (ring, real answers):** `swarm/vocabulary/vocab-f/ring-transcript.txt` (made by `talk.py < calls-ring.txt`). Short form: set_pull [0,0,1] gave "6 lumps caught, 3780.0 mm3"; `caught` said each lump looks free after a short step (lifter); free_lump lifter on caught-5 recorded d2, engine made no piece; "view" as a direction was refused (no window); a pin was recorded (d3); undo took back d3, undo d1 left no pull, undo of that undo brought it back; `decisions` showed what is in force.

**For the owner to decide**
1. Should the engine contract gain a `decisions` field in the job file (which lump to free, which way; pin points)? Without it these tools cannot change the mold.
2. Is it right that changing the pull sets aside piece decisions rather than deleting or re-applying them?
3. Should `view` stay one tool, or split open/close from camera?
