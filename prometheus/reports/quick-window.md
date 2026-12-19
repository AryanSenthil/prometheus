# Job `quick-window`: the window shows the quick draft (pick 1, window side)

Build round 3, 18 December 2026. Brief: `.swarm\b3\briefs\quick-window.md`; contract sections 2 and 3
(`.swarm\b3\briefs\CONTRACT.md`). Branch `build/quick`. Ports 8781 to 8783. Code changed only in `prometheus/native/`.

Status: **done for the brief's "Done when", against a hand-made result.** The tool server on this branch does not
write a `draft` block yet (job `quick-app` adds it), so nothing here has met the real app's draft. Every number
below is from runs in this job on this computer, with the command that gives it.

## What was there, and what I kept

The stopped builder left about 220 lines uncommitted in `prometheus/native/src/*` and `NEXT.md`. Kept: draft lumps
as caught lumps with `Lump::draft`, never the darker "no way out" red, the draft's pull kept apart from the decided
pull, dashed amber arrows for proposed moves, the `state` call listing draft lumps apart. Changed: it read a
top-level `drafts` array with `number`; the contract puts a `draft` block on each part's entry with `status` and
`n`, so the reader was rewritten (`result.cpp` `readDraft`). Dropped: a dashed pill across the top and a tag per lump
(both repeated "draft"; the contract says it once, in the panel). Its edits had also turned four CRLF files into LF
(the repository keeps line endings as they are, `* -text`); they are CRLF again, so the diff holds only real changes.

## How it was tested

`prometheus\native\tests\draft_window.py --port 8781` (committed). It writes a session folder by hand by the
contract, serves it with a small stand-in for the tool server (answers `/tools`, `/bridge/next`, `/bridge/*`,
`/result/<file>`, and records what the window posts), and runs `build\Prometheus.exe --port 8781 --home <out>
--shot <case>.png --report <case>.json --size 1600x900 --settle 2 --quit --timeout 90` once per case, then checks the
report. The part is the synthetic housing (`housing.step`, read by the window from the STEP file named in the hand-made
`session.json`, the body STL made with `engine.cad` at 0.02 mm as the engine does). The draft is
`prometheus\native\tests\housing-draft.json`: Codex Sol's `quickmold.quick` run once on the housing (0.95 s) and
frozen, 11 lumps, pull +Z, each lump named by its feature's first words ("snap ledge", "side hole"). Each lump's mesh
is a cube of its volume at its point (the contract's stand-in). Cases:

| case | what the hand-made `mold.json` holds | facts checked |
|---|---|---|
| draft | no exact build; draft `status: "draft"` | 15 |
| checking | `file_parts` entry has `checking` (words, stage) and an older exact build with 2 caught lumps; draft `"draft"` | 17 |
| checked | an exact build with 2 caught lumps; draft `"checked"` | 9 |
| stale | no exact build; draft `"stale"` | 8 |

Port 8783 was not usable: a mock server left by the stopped builder (started 17:26, from another session's scratch
folder) still listens there. I did not start it, so I did not stop it; the window joined it in my first run and
showed nothing. The script now refuses a port something already answers on.

## What works

Runs were made on the job's successive builds (7 builds). On the final code the four cases ran in 4 rounds (the last
on the final binary) plus 10 runs of the draft case with `--fast-next`; every one passed every fact and exited 0. A
window run took 5.3 to 6.0 s, and 14 to 35 s in the last round while the machine was busy.

- **A hand-made result with 11 draft lumps shows them striped red, numbered, with arrows and the panel words.**
  `draft_window.py --port 8781`, draft case: 15/15 facts in each of the 4 rounds and the 10 fast runs on the final
  code. The report shows 11 of 11 draft lumps drawn, each with its
  mesh object and its own 12 stripe triangles, 11 stripe objects shown, balloons numbered 1 to 11 (`caught.pins`),
  11 of 11 arrows drawn, the issue list saying "draft, not proved" once in its header, 11 rows numbered as the
  balloons, each naming its lump, and no exact caught steel drawn. Picture: `prometheus\reports\quick-window-draft.png`
  (Ways on; on this computer only: `prometheus/.gitignore` keeps `reports/*.png` out of git, so it is not committed;
  `draft_window.py` makes it again in `prometheus\native\build\draft-window\`).
- **The draft look** (now in `NEXT.md`, "The colour rules"): a draft lump is the caught red, never the darker red;
  the caught stripes are on the draft lump's own mesh, not on the part's faces (a draft lump is only roughly where
  the steel is, and the held-face search needs a lump touching the part within about 0.02 mm, which a draft box
  does not reliably do); one thin dashed amber arrow per proposed move (`#b7791f`, already the window's "proposed by
  the engine" colour); no new colour.
- **A part still checking keeps the draft under the checking line**: 17/17 in each of 4 rounds. Status line "Checking:
  the exact build of pull +Z, 6 s so far"; the older exact build's 2 caught lumps are not drawn (red means caught;
  job `background`'s rule, commit 224eb3f, whose window side is taken in here by hand: `app.cpp`, `overlay.cpp`,
  `panels.cpp`, `result.cpp`, `state.h`). Picture: `prometheus\reports\quick-window-checking.png`.
- **A `checked` draft shows nothing of the draft**: 9/9 in each of 4 rounds; the 2 exact lumps are drawn as before
  (balloons 1 and 2, "Issue 1", "Issue 2"), no draft balloon, no arrow, the list does not say "draft".
- **A `stale` draft shows nothing**: 8/8 in each of 4 rounds; no issue list at all.
- **Ways off** (`--test caught.ways=0`, one run, on a build before the last two small changes): rows keep the names
  without their axis pieces ("side hole, 6 mm
  across; joined to snap ledge, 13 mm wide"), arrows read "slider?" and "lifter?". The hover card on draft 2
  (`--test "caught.hover=draft 2"`): "Draft 2 about 429 mm³, draft, not proved", "proposed slider, sideways, tilted
  27° toward the pull", "which frees about 91% of it, by the draft", the two hold lines, the name. A first version of
  the card ran past its edge; fixed and seen in the picture.
- **Agents** (bridge jobs through the stand-in, `--job`, one run): `state` lists the 11 draft lumps under the part's
  `draft` (`status: "draft"`, `shown: true`, `proved: false`) and `caught` is empty; `view {"show_way": {"issue": 3}}`
  is refused: "Draft 3 is from the quick draft: it proposes a slider, which is not a proved way out." with a `do`.
- **A click on a draft lump's balloon** (`--section-test` scripted click, two runs, same earlier build) sends the click with `draft: true`,
  `n` and `draft_name`, and the words "Draft 3 (side hole, 6 mm across, in the +Y wall; ...) is caught steel in the
  quick draft, not proved; it proposes a slider."
- **Build**: `prometheus\native\build.bat` builds with no error (7 builds in this job).
- **Self-check**: `run.py quick --port 8782` 31/32 on this branch (227 s; none of its checks runs the native window,
  so it says the Python side and the browser window's files still hold): the window checks (`window-ids`,
  `window-files`, `window-scripts`) and 28 others pass. `engine-ways-deferred` fails ("box odd pull: ways() status is
  partial"), and failed the same way in a baseline run before any change of mine (31/32, 196 s) and alone
  (`--only engine-ways-deferred`, 39.5 s): 3 of 3 runs. It is engine code this job does not touch (the branch has
  no change outside `prometheus/native` and this report). Whether it is the machine's load (seven other builders
  ran meanwhile) or a real fault on `draft`, I cannot tell from here. Not bent.

## A crash on leaving, and the fix kept

One window run of 21 crashed as it quit (0xC0000005, after its report and picture were written). Symbolized with
the build's PDB (Windows' `dbghelp`): `Bridge::pollLoop`, `bridge.cpp` line 83, reading `running_` after a call to
the server returned: the Bridge had been freed (its threads are detached at shutdown and `~App` frees it). The race
is in the core and older than this job; my stand-in made it likelier because it answers `/bridge/next` every second
where the tool server waits about 20 s. Fix: `App::shutdown()` keeps the Bridge for its threads (`release()`); the
process is ending anyway. After it: 12 runs and 10 more with the stand-in answering at once (`--fast-next`), no
crash. **Not proved by a difference**: the same 10 fast runs without the fix did not crash either. The fix rests on
the symbolized line, not on the counts.

## What does not, or is rough

- **Arrow labels can crowd** on a busy part: on the housing, labels of lumps 2 and 3 sit near each other and near the
  hold lines; nothing moves a label out of another's way (tags and pins do keep clear of them).
- **The hold lines of a draft lump** (the caught view's lines along the pull) are measured from the draft's box, so
  they are as rough as the box. The card says "along the draft pull" when no pull is decided.
- The draft's `pulls`, `grid_mm` and `pictures` are read or passed over but not shown in the window; the card text is
  the tools' business.
- With All parts on, only the current part shows its caught steel (an older rule of the window), so other parts'
  drafts do not show then.

## Not checked

- **The real tool server's draft.** Where `quick-app` puts the block: the contract says "each part's entry"; its plan
  says "beside its checking field", which is the `file_parts` entry. The window reads `file_parts` first, then the
  `parts` entry. Field names read: `status`, `pull`, `grid_mm`, `lumps[].n`, `name`, `feature`, `at`, `mm3`, `mesh`,
  `action.kind`, `action.dir`, `action.frees` (a share 0..1 or `true`/`false`). A lump without a mesh gets a cube of
  its volume at its point; one without a point and a mesh is left out with a problem line.
- `quick-engine`'s real lump meshes (merged voxel boxes); only cubes were drawn.
- A click on a draft lump's body away from its balloon (both scripted clicks landed on the balloon, so the scene's
  own click path for a draft lump ran in no test).
- Narrow windows (the list at 210 px), other screen scales, a section cut or `--spin` with a draft on screen.
