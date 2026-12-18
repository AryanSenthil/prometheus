# Prometheus tools (vocab-f)

Twelve tools, spoken over MCP on standard input/output: `python -B server.py [--engine <folder>] [--home <folder>] [--window-port <port>]`.
Standard library only. Builds by running the engine's `build.cmd` (default `swarm/engines/reference`).

Rules that hold for every tool
- **A tool never decides.** Every pull, slider, lifter and pin comes from a call the engineer's agent makes with a direction the engineer chose. `caught` reports and suggests nothing is recorded.
- Every answer starts with `say`: one sentence safe to read aloud. A refusal is `{error, do}` with `isError: true`; `do` says what would fix it.
- **A direction** is `[x,y,z]` (any length, file axes) or a word: `"view"` (from the part toward the eye), `"face"` (straight out of the clicked face), `"hole"` (along the clicked hole/boss), `"pull"` (current part's pull). A `-` in front reverses it (`"-pull"`). **A point** is `[x,y,z]` mm, `"clicked"`, or a caught lump's name.
- `view`, `face`, `hole`, `clicked` need the window; without it the answer is `Window not connected.` and everything else keeps working.

| tool | for | takes | returns |
|---|---|---|---|
| `open_file` | Open a STEP file and list parts, or reopen a saved `session.json` to replay. Builds nothing. | `path`, optional `names[]` | parts (name, solid, pull), session path |
| `switch_part` | Make another part current; all other tools act on it. | `part` | pull, caught summary if built |
| `set_pull` | Record the pull and build. | `direction`, optional `why` | decision id, pieces in leaving order, caught lumps with mm3, seconds |
| `build` | Build every part that has a pull (needed after replay). | none | one row per part; says if it matches the saved record |
| `caught` | What is caught: per lump the size, where, how much part holds it, which moves look free. | optional `lump` | lumps with `held` and `frees` (piece kind, direction, step mm, room mm) |
| `free_lump` | Record a slider or lifter from a lump, and build. | `lump`, `piece` (slider/lifter), `direction`, `why` | decision id, new caught totals, `piece_made` |
| `add_pin` | Record an ejector pin and build. | `point`, `direction`, optional `diameter_mm`, `why` | as above |
| `undo` | Take back a decision (latest, or by id); undoing an undo brings it back. | optional `decision` | what changed, `in_force` ids |
| `decisions` | The list of decisions, per entry: what, why, result, whether in force. | none | rows, path to `session.json` and `decisions.md` |
| `view` | One tool for the window: timeline (open/close the mold), look direction, section, highlight. Only named things change. No arguments reads the state. | `opening` (0-1 or piece name), `look_from`, `section` (+ `section_through`), `highlight` | timeline position, steps, look, section |
| `clicked` | The face the engineer last clicked. | none | part, point, normal |
| `picture` | PNG of the window, saved under the session. | none | file path and the image |

## The list of decisions
Append-only. Each entry: `id` (d1, d2...), `part`, `kind` (pull, slider, lifter, pin, undo), the numbers, `from` (where a direction came from: numbers, view, face, hole), `why` (engineer's words), `under` (id of the pull a piece was decided under), `result` (what the build gave when it was made), `time`. Nothing is deleted: undo adds an entry that says `undoes dN`; undoing the undo brings it back. Changing a pull sets aside pieces decided under the old one (they return if that pull change is undone). It is saved on every change as `session.json` (replayable: give it to `open_file`, then `build`; the replay says whether the numbers match the record) and `decisions.md` (a table to show a team).

## Worked example (the ring; the full real transcript is in `ring-transcript.txt`)
```
set_pull {"direction":[0,0,1],"why":"the flat face goes down on the core"}
 -> "Pull set for ring. Built in 3.9 s. 6 lumps caught, 3780.0 mm3."
caught {"lump":"caught-5"}
 -> "1 lump caught on ring, 630.0 mm3. ... 1 after a short step" frees: lifter along [-1,0,0], step 3.6 mm
free_lump {"lump":"caught-5","piece":"lifter","direction":[-1,0,0]}   (engineer chose this)
undo {"decision":"d1"}   -> "Undone: pull ring along [0,0,1] (d1)."
```

## Known limits
- The reference engine ignores piece decisions, so `free_lump` and `add_pin` answer `piece_made: false` and the mold is unchanged. A real engine must read `decisions` in the job file.
- `bridge.js` (the window side) is not written; window tools were not tested against a window.
- `caught` ways-out are sampled against the part only; a build is the proof.
