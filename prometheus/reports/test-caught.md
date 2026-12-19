# Round 4 test: the window's caught-steel module (`caught`)

Build round 4, 18 December 2026. Tester `caught`. Branch `build/t-caught` (cut from `build/next` at 6cadee6),
ports 8827 to 8830. Brief: `.swarm\b3\briefs\ROUND4.md` and the job message. Status: **in progress** (this file is
written first and kept current).

**Stopped early at the coordinator's word (token budget).** Four defects found and reproduced, **none fixed**
(no time for a fix with its before and after runs). The window test is committed; three of its cases fail today
because of these defects, so it does **not** exit 0 yet.

## Plan

1. Read every line of `prometheus/native/src/modules/caught.cpp`, `caught_geom.cpp/.h`, `caught_prs.cpp/.h`,
   `caught_state.h`, and what they lean on (`result.cpp` readers, `scene.cpp` install/hidden/highlight, the panels'
   issue list for the numbers). Keep a numbered list of every way it can fail.
2. Write `prometheus/native/tests/caught_window.py` in the pattern of `draft_window.py`: hand-made sessions served by
   a stand-in tool server, the window headless with `--shot --report --quit --timeout`, facts from the report.
   Cases by lump count (0, 1, 2, 60, 200), kind (draft, exact, no way out, mixed), mesh trouble (none, empty,
   degenerate, NaN, far away), crowding, hover near each edge of a small window, a stale index, Ways, a section, spin,
   and a red-pixel count where no caught lump is.
3. Fix genuine defects only, each in its own commit with a test that fails before and passes after.
4. One `run.py quick --port 8828` at the end.

## Read

Every line of these (line counts at 6cadee6):

| file | lines | what it does |
|---|---|---|
| `prometheus/native/src/modules/caught.cpp` | 1323 | the module: piece colours per result, the lumps' glass and their faint copies, option A's stripes and B's lines per lump, pins, tags, hover cards, the ghost of a way being played, `show_way`, the `--test caught.*` keys and the report fields |
| `caught_geom.cpp` | 667 | ported from `window/app.js`: which pieces touch (a grid of triangles), the colour rule, which part triangles hold each lump (a grid), the rays along the pull (a 2D column grid), the preview path, the words |
| `caught_geom.h` | 65 | its declarations |
| `caught_prs.cpp` | 156 | the stripes as an OpenCASCADE object with a GLSL program per look, and the catch of a program that fails |
| `caught_prs.h` | 35 | its declarations |
| `caught_state.h` | 25 | what the module shares: hover, the panels' list hover and chip, what is being played |

Read for context (not my area): `result.cpp` (how lumps, draft lumps and meshes are read; a draft lump with no mesh
gets a cube), `scene.cpp` (`install` calls `refresh` before `resultArrived`; `highlight`, `hidden`), `mesh_prs.cpp`,
`app.cpp` (frame loop, `--settle`, `--shot`, `--quit`, the report), `calls.cpp` (bridge jobs are inside a
try/catch; drawing is not), `panels.cpp` (`issueNo`, the issue list's rows and box, the corner axes), `section.cpp`
(the `section` view key), and the reports `next-build.md`, `quick-window.md`, `native-d.md`, `check-native-d.md`,
`caught-c.md`, `README.md` (Caught, The quick draft) and `NEXT.md` (the colour rules).

## Failure modes listed

1. 0 lumps: nothing caught drawn, no red in the view. Tested (`none`): passed, 8/8.
2. 1 and 2 lumps, a way and no way: pins, stripes, rows, cards, the list's words. Tested (`one` 9/9, `kinds` 6/6).
3. 60 lumps: pins 1..60 once each, every lump striped on exactly its 50 part triangles, rows as pins, the card in the
   window and off the issue list, tags clear of each other and of the pins. Tested (`sixty` 11/11).
4. Ways off: no card or tag names an axis or a way out (81 read). Tested (`sixty-off` 12/12).
5. Issues off: no pin, no stripe shown. Tested (`issues-off`): those facts hold. Its red-pixel fact was rewritten to
   count only the free view space (the panels' issue markers stay red with Issues off, as caught). The rewrite was
   not run before the stop.
6. 200 lumps with `--spin 120`: 120 frames, 10 to 11 tags, 0 overlaps, 0 on the panels; 200 of 200 lumps striped on
   exactly their 18 triangles. Tested (`many`). Its pin count read 0 in that run because the Issues switch was off
   (defect 4 below). The run that sets the switch was not repeated before the stop.
7. A lump with no mesh, a missing mesh file, an empty STL, a mesh of zero-area triangles, a mesh 1000 mm away: the
   window lives, none of them claims a face of the part, and the good lumps keep exactly their stripes. Tested
   (`trouble`, 5/6). The one miss is my test's error: lump 8 (a cube with one NaN corner) does lie against the wall,
   so its 50 stripes are right.
8. A NaN in a piece's mesh and in the part's own triangles. Tested (`nan`): **crash**, defect 2.
9. Malformed lump JSON that `result.cpp` accepts: a null in `at`, a way that is not an object, a way whose `dir` is
   not numbers, a score that is a word. Tested (`hostile`): **crash**, defect 3.
10. The result changing underneath: issue 5 picked and issue 2 playing its way 2 (held), then a result with 3 lumps
    where issue 2 has one way. Tested (`stale`): **crash**, defect 1.
11. Draft lumps: numbered by the draft's own `n` with gaps (3, 6, ... 36), some with no mesh, an empty mesh, a
    missing file, a point far away; the card with Ways off. Written (`draft`), not run before the stop.
12. Draft and exact together: `result.cpp` never draws both (a draft still marked "draft" beside an exact build is
    read, not drawn). Written (`together`), not run.
13. A section cut with lumps (a `view` call through the stand-in). Written (`section`), not run.
14. Cards near each edge of a 760 x 480 window (exact, no way out, picked, draft): inside the window, off the issue
    list, inside the free space. Written (`edges`), not run.
15. Red where no caught steel is: the corner axes' X (for the owner, below). Tested (`none`).
16. Pins of lumps under the panels, and pins and tags left for what a cut removes: already listed in `NEXT.md` as
    rough. Not a new defect.
17. Draft numbers that repeat or are below 1: `result.cpp` renumbers them so each balloon names one lump. The tools
    would then disagree, but the tool server never writes such numbers. Not a window defect. Not tested.

## Tests written

`prometheus/native/tests/caught_window.py` (window test; `python -B prometheus\native\tests\caught_window.py
--port 8827 --out <folder> [--only a,b]`). It writes hand-made sessions: a box part 80 x 60 x 30 mm (its STEP written
with OCP, its triangles a 1 mm grid), cubes against the walls, plain-box pieces. A stand-in tool server serves them,
one or two results in turn, plus `view` jobs. The window runs headless with `--shot --report --quit --timeout`, and
the script checks facts from the report and from the picture's pixels. The facts are counts, names, numbers and
boxes, never times. It needs report fields I added in `caught.cpp`, which are report only and change nothing on
screen: `caught.card_box` (the card's box, the window, the free space, the issue list's box), `caught.pins[].r`,
`caught.showing` and `caught.free`. Each run takes 4 to 15 s; the whole set about 3 to 4 minutes.

Runs on this branch: `none` 2 runs (fail once, before the corner axes were left out of the count, then pass), `one`
1, `kinds` 1, `sixty` 1, `sixty-off` 1, `issues-off` 1 (its red-pixel fact since rewritten), `many` 1, `trouble` 2
(the first stopped on my own typo), `nan` 1, `hostile` 1, `stale` 1. Not run: `draft`, `together`, `section`,
`edges`. None was run twice in its final form, so the "nothing flaky" rule is **not yet proved** for any case.

## Defects found (none fixed)

1. **A held `show_way` crashes the window when a new result gives that issue fewer ways.**
   Reproduce: `caught_window.py --port 8827 --only stale`. The window exits with 0xE06D7363 (an unhandled C++
   exception) after result B arrives. Cause (from reading): `caught.cpp` `resultArrived` keeps
   `S.caught.showing` whenever a lump of that name still exists. `placeGhost` and `drawGhostPath` then read
   `c.ways[sh.way - 1]` past the end of the array: nlohmann grows a non-const array with nulls, and `value("kind")`
   on a null throws. Nothing catches it in drawing. A likely fix, one line in `resultArrived`: also drop the showing
   when the lump is a draft or `sh.way > c.ways.size()`. Not made or run.
2. **A NaN in a mesh crashes the window (access violation).** Reproduce: `--only nan` (one NaN corner in a
   slider's STL and one in the part's own triangles). Exit 0xC0000005. Cause (from reading, not separated by a
   run): `caught_geom.cpp` `Grid::cellOf` and `column()` turn `floor(NaN)` into an int (INT_MIN), and the binning
   loops then write far out of range (`touching` for pieces, `heldBy` and `holds` for the part). A NaN in the
   first corner of a lump triangle reaches the same code in `heldBy` (`rng`). A likely fix: skip non-finite
   triangles where they are put in the grids. Not made.
3. **Malformed lump JSON crashes the window.** Reproduce: `--only hostile`. Exit 0xE06D7363. The reader
   (`result.cpp`) copies `at` and `ways` as they come. The drawing code then calls `get<double>()` on a null
   (`lumpAt`; `drawIssueLines` on `dir`) and `value()` on a way that is not an object (`wayText`, `previewOffset`),
   every frame, outside any try. The engine never writes these, so this is hostile input only. Which line threw
   was not separated.
4. **A `--test caught.issues|labels|ways` run is remembered as the user's own switch.** Reproduce: run the window
   once with `--test caught.issues=0`, then read `prometheus\native\build\prometheus-panels.json`: `"issues": false`.
   The next ordinary start has Issues off. Cause: `caught.cpp` `applyTests` sets `S.issues` and the others
   directly, and `panels.cpp` `saveIfChanged` (called from `shown`) saves them. `--all-parts` is kept out of the
   saved switches for this very reason. A likely fix (in `panels.cpp`, job globe's file): `settingsJson` writes the
   loaded value for a switch that a `--test caught.*` key forced. Not made. My runs changed my worktree's file. I put
   `issues` back to `true`, the default; its value before my runs is not known.

## For the owner

- **The corner axes' X is red** (`#e5534b`, `panels.cpp` `drawCorner`, the browser's own axes). `NEXT.md` says red
  is caught and only caught, with the draft's red the one other. Changing it is a visible change and your choice
  (and job globe's file). Seen in every picture: `none.png` top right.
- With Issues off, the panels' issue markers (parts bar rows, timeline) are still drawn red. They are caught steel,
  so the colour rule holds; whether they should follow the Issues switch is yours to say.

## Could not be tested

A real mouse on pins and cards (hover was forced with `caught.hover`); the panels' list hover and chip hooks (they
are set from a real cursor); another screen scale (this one is 1.5); `--spin` with a cut.

## Final runs

Not made: the coordinator stopped the round before the closing `run.py quick --port 8828`. The window was built with
the report fields (`native-build.sh`, exit 0, 17 s). The last test run (`--only stale,trouble,nan,hostile`, 22 s,
machine shared with other agents) gave: `stale` crash, `trouble` 5/6 (the miss is my test's), `nan` crash,
`hostile` crash. **`caught_window.py` does not exit 0 today.**
