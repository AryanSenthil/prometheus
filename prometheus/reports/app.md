# Report: the app, its two doors and the window (id `app`), second pass on the real engine

**Start it:** `C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe -B prometheus\app.py --port 8765`, then open `http://127.0.0.1:8765/`, or let Claude Code start it from `prometheus/mcp.example.json`. Tools: `prometheus/TOOLS.md`. Transcript (real engine only): `reports/app-transcript.txt`. Pictures: `reports/app-picture-*.jpg`. The test engine from the first pass is deleted.

## What changed in this pass
1. **The picture no longer shifts when a piece is added or taken away.** After a rebuild the window keeps what is on screen, not the timeline number: the piece that was moving keeps its fraction in its new place in the order (a decided piece is followed by its decision id, the others by name). On a boundary, the last piece that was out stays just out. Pieces new to the order before it are then already out.
2. **Clean shading on the real engine's meshes** (`window/pm-mesh.js`). Needle triangles take the plane of a well-shaped neighbour that holds all three of their corners, and in curved walls they take their neighbours' average. A side with no partner is drawn only where a face turned the other way also holds it. Folds and same-corner twins (sheets of no thickness) are not drawn.
3. **A share is said first**: "Slider-1 frees only 108.8 of 204.9 mm³ this way; 96.1 mm³ is still caught." The engine's note is added only when it says something about the rest. A made pin says "Made ejector-1."
4. `free_lump` takes `way` (1-3) from the `caught` list; `caught` numbers its ways.
5. **Pictures are JPEG, 70-110 KB** (were 1.3-2 MB), with the marks, the way-out arrows and the line of words drawn in.
6. `add_pin` now requires `diameter_mm`: the engine failed with a bare `'diameter_mm'` note without one. It is the engineer's number, so the tool asks for it.
7. `view` returns each piece's `out` (0-1) and `offset` in mm, which is how item 1 is proved.

## Proof of item 1 (numbers from `view`, in the transcript)
- **skew-sliders**, timeline at 0.3, cavity 0.6 out (offset +52.8 mm Z). Through a slider that frees only a share (straight -Y), an undo, slider `way 1`, a second slider and two undos, the cavity stayed at 0.6 / 52.8 mm every time. The timeline number went 0.3 → 0.533 → 0.533 → 0.65 → 0.533 → 0.3, and both sliders sat fully out.
- **six-hook-ring**, timeline at 0.75, core half out (offset -31.8 mm). Through a lifter (`way 1`), a guess of 5 more lifters (8 pieces), keeping 2 of them and three undos, the core stayed at 0.5 / -31.8 mm in all 7 readings.
- **pair.step**: switching parts left the timeline at 0.5 and the eye unchanged.

## Checked with the real engine (all in the transcript)
- Ways-out arrows on a selected lump, also in the picture.
- `free_lump` with numbers, with `way`, with `view` (window turned to look along the way: made), with `hole` (axis of a clicked boss), and a direction that fails ("would run into the part"). Also a share, a lifter on the ring, and an ejector pin: refused through the floor, made running up from the same click.
- Guess, then keep some (ring) and keep all (skew-sliders).
- `clicked` names the face kind: flat, or round with its radius and axis. The skew-sliders boss came back as a cone, r 4.5, axis -Z.
- The two-part file, and MCP initialize, tools/list and tools/call returning a JPEG image block.
- **Speed:** builds take 0.8-4.3 s in the app (median 1.9 s, 20 builds, the real engine); undo reuses builds (0.003-0.006 s). The window shows a new result 0.019-0.103 s after it is written (median 0.042 s, 39 results).
- **Looks:** skew-sliders, ring and lid were checked closed and open by eye. There are no streaks on the flat faces, no black lines on the floor and no black sliders.
- **Narrow pane:** at 520 px with 8 pieces, a cell too narrow for its name shows only its icon. The line of words names the step, and the tooltip names the piece.

## What does not work, or is weak
- Builds on skew-sliders take 2-4.3 s, over the 3 s target. That time is the engine's.
- On the ring, the six lifter notches in the core show as thin triangles on its outer wall. I believe they are real geometry (the room each lifter steps into), not shading. On the ring the lifters ride out inside the cavity, so they are hidden by it when the mold is open.
- An ejector pin "up through the cavity side" was made and leaves before the cavity. That is the engine's order; I did not judge it.
- `fit` frames the whole travel, so long sliders (250 mm on skew-sliders) leave the mold small in the frame.
- A bare `undo` never re-does. To bring something back, undo the undo by id (shown in the transcript).

## Not checked
Replay of a saved session.json; Claude Code actually loading mcp.example.json; touch and wheel-zoom edge cases; meshes much larger than about 5,000 triangles; the safety checks were not re-run (the server code they test is unchanged from the first pass).

## Order, steady names, fast halves

**1. Half order.** Proposed contract: `set_step(piece, step, why?)` records an order for the cavity or core at a nonnegative integer step. The reply includes the engine verdict and the proved piece order. HTTP, CLI and MCP on port 8772 agreed. Both halves took step 1, the order appeared in decisions and session.json, and undo removed the core's step. A side-piece request explained how to add it with a step. With four walls at step 2 the cavity was refused at step 1 because it bit slider-4 by 1.8643 mm.
**2. Piece names.** Proposed contract: each recorded side piece, including each kept proposal, gets a permanent per-part `name`. Ejectors and core pins share the pin sequence. Undoing slider-2 left sliders 1, 3 and 4. A fresh server replayed those three names and made slider-5 on the vacated wall. Keeping two guessed ring lifters gave two made outcomes with matching names in session.json.
**3. Lump names.** Proposed contract: session.json may carry `lump_book`, with the pull ID, next number and known centres per part. On the six-hook ring, freeing caught-1 and caught-2 left caught-3 through caught-6. Restart and replay preserved each name and its interior point. Removing the new book and piece-name fields from a copy also replayed four remaining lumps.
**4. Refusals.** Proposed contract: an outright engine refusal returns `recorded:false`, the engine's reason and the previous mold. An inward wall slider left just the pull in the list. A blocked cavity order left the pull and four walls. Before and after each refusal the complete session, decision list and mold parts matched. The partly formed fourth wall stayed in force.
**5. Fast halves (Codex ran out of credits before writing this part up; these lines are the coordinator's own check).** `set_pull`, `open_file`, `switch_part` and decisions build with `ways=False`; a background search adds the ways to the result as a new version; `caught` and `free_lump` with `way` wait for it. Measured on port 8772 with `skew-sliders`: `set_pull` at four angled pulls took 0.43 to 0.48 s (2.2 to 3.0 s before); `caught` asked straight afterwards waited 4.7 to 7.9 s and listed ways for every lump, once with the line "The ways out are not all known yet." Parts 1 to 4 were run again independently: both halves at a step and undo; a refused wall slider and a refused cavity step left the list unchanged; after undoing the second of four sliders the others stayed slider-1, 3 and 4 and the next was slider-5, also after a restart and replay; the ring's four remaining lumps kept their names and points over a restart. Safety checks again: own JSON 200, foreign Origin 403, foreign Host 403, text/plain and form bodies 415, path escapes 404, no Access-Control header.
**Not done or not checked:** the `view` read that can be one result behind was not looked at; whether the window shows the ways when they arrive needs a look in the browser; long sessions (many kept searches) were not measured.

## Demolding score

**What changed** (`app.py`): the result the window reads (`mold.json`) carries `score` on every caught lump and on every part with caught steel, exactly as the brief's field contract gives it. A fresh build writes `value: null`. The background search (`search_ways`, `finish_ways`) now attaches the engine's scores with the ways, and the part's score is its lowest lump. `caught` lists lumps hardest first, each with its `score`, and returns the part's `score`. Its answer leads with one sentence, for example "caught-1 scores 41, hard: only this exact direction works; tilted 2° any way, the steel it frees bites." `free_lump` is unchanged. The `caught` tool description and `TOOLS.md` say what the score is and that it is a measure, not a choice. `mcp.py` and `tool.py` pass it through as they are.

**Checked on port 8772 with its own home** (`scratch/app_score.py`): every part of `prometheus/demo/assembly.step` at its pull from `assembly.json`, then the sealed pocket, then the skew box with way 1 taken. On every result: the fields as in the contract, the band matching the value, the part score equal to the lowest lump, `null` in the first result, and the `caught` rows in rising order. Scores arrived 0.1-2.2 s after `set_pull` (Spout 2.2, SkewBody 1.8, HookRing 0.9, LipCup 1.0, others 0.1-0.5). `set_pull` itself still took 0.03-0.43 s. The sealed pocket: "caught-1 scores 0, break: the part closes it in on every side". After freeing skew caught-1 by way 1, the remaining lump kept its score of 60. Safety again (`scratch/app_safety.py`): foreign Host 403, foreign Origin 403, text/plain 415, cross-site fetch 403, own JSON 200, no Access-Control header.

**Not checked:** the window showing it (builder 2's part); the MCP and command-line doors end to end with a score in the answer; a search that ends `partial` keeps `null` scores until the next build.

## Hardening (id `harden`)

Files: `prometheus/app.py` (not the `view` tool), `prometheus/TOOLS.md` (not the `view` row), `prometheus/tests/run.py`, new `prometheus/tests/checks_harden.py`. `tool.py` and `mcp.py` needed no change. Tested only on my own copy, port 8773, own `--home`. Port 8765 never called. Other builders share the machine, so every time here is noisy.

**How each check was shown to fail on the old code:** a scratch copy of the tree with `app.py` from HEAD and the new tests, the new checks run on port 8773: 12 of 12 failed (each with the fault named below), then the copy was deleted. On the new code all pass.

### Part A: safety findings
| Finding | Closed? | Change | Check (`run.py` name) |
|---|---|---|---|
| F1 network paths in `open_file` and session files | closed | `local_path`: `\\host`, `//host`, `\\?\`, `\\.\`, `\??\`, NUL bytes and device names (NUL, CON, COM1 ...) refused from the text alone, before any disk access; a session's file goes through the same check and the same STEP header check as a direct open | `safety-network-paths` (old: opened `\\localhost\C$\...` over SMB) |
| F4 request paths becoming UNC | closed | any decoded request path with `\`, `:`, `//` or a NUL byte is a 404 before a path is built | `safety-request-paths` runs the handler in-process with `Path.resolve` stubbed (old: resolved `\\localhost\C$\WINDOWS\WIN.INI`) |
| F5 tiny file, huge mesh | closed in the app | before `engine.read`, Open CASCADE's exact surface bounds and curved area (no meshing, 0.01-0.4 s, once per file per app run): refused over **1,000 mm across** or **2,000,000 mm² of curved faces**, with the part's size and the limits in the answer | `safety-big-part` (2 KB sphere R 600 mm refused in 0.02 s; all 35 example and test STEP files inside the limit, largest 130 mm and 49,331 mm²). Old: meshed it |
| F2 undo loop | closed | `open_file` refuses a list where an undo does not take back an entry above it (and duplicate ids, unknown kinds or parts); `undo`'s walk also stops on a repeat | `safety-hostile-sessions` (old: opened the loop) |
| F3 bridge taken by a page on another localhost port | closed on the app side | `/bridge/*` refused when the browser marks the request anything but `same-origin`; requests with no `Sec-Fetch-Site` (non-browser) pass | `safety-bridge`: same-site 403, same-origin 200, and the window's 31 bridge calls read from its scripts are all relative `/bridge/` addresses, which a browser sends same-origin. **No browser was run.** The reviewer's `bridge_hijack.py` on my copy: 3/3 before, 3/3 during (was 0/3) |
| F6 bad `solid` | closed | solids checked against the file before a folder is made; a failed open leaves no folder and the previous session open | `safety-hostile-sessions` |
| F6 full paths in errors | closed | engine and crash errors cut every path to its file name (`bare`); the caller's own path is still echoed in "There is no file at ..." | `safety-small-doors` |
| F6 `Content-Length: -1` | closed | negative length is a 400 | `safety-small-doors` |
| F6 Host after the colon | closed | Host must be exactly `127.0.0.1` or `localhost`, with this app's port or none | `safety-small-doors` |

**The size limit and why.** The owner's parts are 20-300 mm. 1,000 mm is over three times the largest; 2,000,000 mm² of curved face is about seven 300 mm spheres. Measured on my copy (noisy): a sphere just under the area limit (R 395 mm, 1.96 M mm²) read in 9.0 s with the app under 1 GB; R 200 mm read in 3.5 s; the reviewer's R 1,500 mm took 86 s and 5.4 GB. Normal parts read exactly as before: `engine.read` is not changed, the guard only refuses. **The engine should, later:** scale the mesh accuracy to the part's size or cap the triangle count, and run `read` in its worker under the same budget as a build.

**Defences that held, run again on my copy** with the reviewer's `probe_http.py` and `probe_body.py` (port changed to mine): every Host and Origin case as before (now also `127.0.0.1:8773@evil` and `127.0.0.1:1` refused), `cross-site` refused, only JSON POSTs (415 otherwise), OPTIONS 405, no CORS header, every path escape 404 (`/index.html::$DATA` is now a 404 too), deep nesting kills only its request, the app stays up.

### Part B: frictions
1. **Refusals without `do`**: fixed. Missing or unknown arguments are found from the schema before the call and answered "The call to set_step needs piece and step." with `do` "Send piece ("cavity" or "core") and step (a whole number from 0). Optional: why."; any refusal left without a `do` gets what to send; a refused piece or step answers `recorded: false` with a `do`; a crash answers with a `do`, no Python message. `doors-refusal-has-do` now passes.
2. **First sentences** fixed: `free_lump`, `add_slider`, `add_core_pin` no longer open "(Slider from ...)" (the outcome comes first, then "Slider from caught-1 going ..., recorded as d6."); `set_pull` no longer says "+Z (d1)"; `undo` says "Undone d6: ..." not "(d6)"; engine refusals that began in lower case ("cavity cannot open ...") start with a capital; "Wrong arguments for X" with a Python message is gone; a share is said once, in mm³ (the engine's repeated "Only a share ..." note is dropped). Check: `say-first-sentence` over 30 answers.
3. **Refused ids and ghost pieces** fixed: a refused answer carries no decision id, and the name the refused piece would have had is said as "the slider you asked for". Ids also never repeat in a list loaded from a file. Check: `refusal-names` (also the checker's missed mutation: a refused `set_step` must not say "now opens", a made one must).
4. **Order without the window** fixed: every build answer has `order` and `order_words`; `decisions` says "skew-sliders opens in this order: slider-10, then ... then core." and returns `order` and `orders`. Check: `order-in-answers`.
5. **Direction words** fixed: `+X 36° toward -Y` / `+X 36° toward +Y`; leans toward both other axes are given when both are over 0.5°; "face", "hole", "pull" (and numbers along the pull or a slider's own face normal) are said as "straight out of the face", "along the hole", "with the pull". Check: `direction-words` (400 random directions, no mirrored pair reads the same).
6. **Sessions from any folder** fixed: a session replays on the STEP file of its name beside `session.json` first, then its saved path. Check: `session-beside`. Both use-case sessions in `demo/usecases/` replay (20 and 16 decisions).

### Not closed, or not checked
- The window's XSS worry (`?result=`, unescaped hover text) is the window's, not touched.
- A link (junction) on this computer that points at a network share is followed by `resolve()` before it is refused; making one needs a local program. A mapped drive letter (Z:) to a share looks local and is allowed: the owner mapped it.
- A browser that sends no `Sec-Fetch-Site` header gets no bridge protection; current Chrome, Edge and Firefox send it (from the spec, not tested).
- A STEP file whose transfer (not its meshing) is slow is not bounded; the guard transfers each new file once more (0.01-0.4 s on the test files).
- The engine still writes its mesh cache to `prometheus/engine/cache/`; many open long polls and big bodies are not capped further.
- Use-case frictions outside this brief: core segments as lifters, `set_step` for side pieces, merged lumps, things the app chose.

### Full self-check on the final code (port 8773, noisy machine)
```
PASS  window-ids                  0.0 s  38 looked-up ids and 17 icon symbols all present in index.html
PASS  window-files                0.0 s  4 files loaded by index.html all exist and are not empty
PASS  window-scripts              0.1 s  3 scripts balanced (app.js, pm-gl.js, pm-mesh.js); a reader, not a parser
PASS  app-flow                    6.8 s  7 list rows; sliders 1-4 made, cavity step 1 set and undone
PASS  app-refusals                4.9 s  refused slider and refused step left the 5-row list as it was
PASS  app-names-after-undo        2.8 s  after undoing slider-2: 1, 3, 4; the wall again becomes slider-5
PASS  app-restart-replay         19.7 s  box 6 pieces, 2 lumps; ring 4 pieces, 4 lumps: names and points the same after restart
PASS  app-angled-pull            31.5 s  set_pull median 0.47 s (bound 2.0), slowest 1.03 s over 4 pulls; caught then listed ways for every lump
PASS  doors-agree                 3.3 s  faces and decisions equal over HTTP, tool.py and mcp.py; 17 tools listed alike by all three
PASS  doors-every-tool            4.4 s  16 listed tools answer with a sentence (undo is in the flow check); an unknown tool is refused
PASS  doors-refusal-has-do        0.0 s  11 refusals to empty calls all carry "do"
PASS  safety                      2.3 s  9 header and body rules, 7 path escapes 404, no Access-Control header, not reachable on 192.168.1.164
PASS  safety-network-paths        0.1 s  6 network and device paths given to open_file and a session file naming \\localhost\C$ are refused before any disk access
PASS  safety-request-paths        0.1 s  5 request paths with \\ or : answer 404 and none is resolved
PASS  safety-big-part             1.9 s  R 600 mm sphere (2127 bytes) refused in 0.03 s; 35 example and test files all inside the limit (largest 130 mm, 49,331 mm² curved; limits 1000 mm, 2,000,000 mm²)
PASS  safety-hostile-sessions     0.3 s  3 hostile session files refused at open with a "do"; the open session and the home folder unchanged; undo stops on a loop
PASS  safety-bridge               0.1 s  same-site bridge calls 403, same-origin 200; the window makes 31 bridge calls, all relative /bridge/ addresses
PASS  safety-small-doors          0.1 s  Content-Length -1 answered 400 at once; 3 crafted Host values 403; errors name the file, not its folder
PASS  session-beside              1.2 s  a moved session folder replays on the STEP file beside it, not on the saved path
PASS  say-first-sentence          8.2 s  30 answers each open with one plain sentence
PASS  refusal-names               4.3 s  refused wall names only existing pieces and no reused id; a made step says so, a refused one does not
PASS  order-in-answers            2.7 s  5 build answers and decisions give the order: Opens: slider-1, then slider-2, then slider-3 and slider-4 together (step 2), then cavity (step 3), then core.
PASS  direction-words             0.7 s  400 random directions: mirrored signs always read differently (+X 36° toward -Y / +X 36° toward +Y); "face" reads "straight out of the face"
PASS  engine-official-halves     15.1 s  9/9 strict pass; caught 15348.6 mm3 = engine.md 15348.6
PASS  engine-official-guess      21.3 s  9/9 strict pass; caught 0.0 mm3 = engine.md 0.0
PASS  engine-hard-halves          8.8 s  12/12 strict pass; caught 23227.5 mm3 = engine.md 23227.5
PASS  engine-hard-guess           6.2 s  12/12 strict pass; caught 1000.0 mm3 = engine.md 1000.0
PASS  engine-wall-sliders         6.6 s  1..4 sliders strict pass each; last caught 492.6 mm3; formed mm2 1960/3080/1960/2785
PASS  engine-cavity-step          8.5 s  cavity 1 strict pass; cavity 1 refused ("With cavity at step 1, cavity cannot leave in step 1. Move 1 bites ..."), order stays at 3
PASS  engine-names                5.3 s  given names hold across a left-out decision; duplicate, wrong-kind and malformed names refused
PASS  engine-ways-deferred       34.7 s  box +Z 2 lumps; box odd pull 7 lumps: same lumps, ways() complete; 5 ways taken as decisions free what they say, strict pass
full: 31/31 checks passed in 202.0 s
```
Quick (`run.py quick --port 8773`): 31/31 in 120.4 s, exit 0.
