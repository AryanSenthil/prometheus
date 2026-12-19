# Job `quick-app`: the draft on open, `look`, `try`, accepting a draft (round 3, picks 1 and 2, app side)

Builder: Claude (Opus), worktree `.swarm\b3\quick-app`, branch `build/quick-app`, ports 8794 to 8796.
Brief: `.swarm\b3\briefs\quick-app.md`; contract sections 1, 2 and 4.

The quick mold is Codex Sol's voxel-column prototype (`quickmold.py`, `stepmesh.py`), here only as the stand-in the
contract names until job `quick-engine` lands its module; the pictures module is Codex Sol's `pictures.py`, copied
in byte for byte. Credit for the algorithm and the pictures is Sol's.

## What was done, in short

- `build/background` (commits 18a8b9d, 224eb3f, b6ce288) is merged into this branch (64f375b), so the draft is
  written beside its `checking` field and both are tested together; the merge was clean.
- `prometheus/engine/quick/`: the stand-in, as CONTRACT.md section 1 allows: Sol's two files (one import made
  package-relative), `pictures.py` unchanged, and an `__init__.py` with `quick`, `from_triangles`, `write_meshes`
  (a cube of the lump's volume at its anchor), `card` (a plain listing). `from_triangles` is real, not a re-read: it
  turns the engine's face list (kind, axis, point, radius, first/count) into Sol's face rows, so feature names work
  from the triangles the app already has. The coordinator replaces this folder at the merge.
- `prometheus/app.py`: every part gets a `Draft` in the session (never in the decision list) worked out on the
  session's own two threads when the file opens; `open_file` waits up to 2 s (`DRAFT_WAIT`); `mold.json` carries
  `draft` in each `file_parts` entry beside `checking`, status `draft` / `checked` / `stale`; new tools `look` and
  `try`; `keep` takes draft lump numbers; `caught`, `view`, `picture`, `switch_part` say what the draft shows.
- `prometheus/trial.py`: `try` with one slider or lifter for one draft lump. The contract's module has no function
  for that, so this is self-contained (numpy, scipy.ndimage) and survives the folder swap. Same method as Sol's.
- `prometheus/mcp.py`: `look`'s PNGs also go out as MCP image blocks. `tool.py` needed nothing: it is generic.
- `prometheus/TOOLS.md`: rows for `look` and `try`, `open_file`, `caught`, `keep` extended, a paragraph "The draft".
- `prometheus/tests/checks_draft.py` (`app-draft`, in quick) and `prometheus/tests/draft_times.py` (the timings).

## Decisions made here, for the owner to overrule

- **`keep 3` with no pull set is refused**: "Draft lump 3 is a slider for the draft's pull, +Z, and housing has no
  pull yet", do: "If the engineer agrees with that pull, call set_pull with [0, 0, 1] first, then keep the lump."
  Recording the pull as part of `keep` would make a pull decision the engineer did not give. So after `keep 3` the
  session holds two decisions (the pull and the kept slider), not one; the brief's "after keep 3 it has one" is
  read as "one entry for the lump".
- A kept draft lump is one `keep` entry, `from: "draft"`, one item `{kind, dir, at, piece: "draft lump 3 (side
  hole)"}`, named like any piece (slider-1). The engine gets it like a kept guess (id `d2-1`). A pull that differs
  from the draft's by more than 1 degree is refused too ("its lumps do not apply").
- The draft is not saved in `session.json` (it is worked out again on every open, also of a saved session), so a
  session file replays exactly as before.
- `caught` before any pull now answers instead of refusing: "Nothing is proved yet on housing: it has no pull, so
  nothing is built. The draft lists 11 lumps at pull +Z, not proved; look gives the card and pictures." with
  `lumps: []`, `proved: false`, `draft_lumps`, and a `do`.
- `try` takes `pull`, or `lump` + `piece` + `direction` (the words `free_lump` uses, and easy from `./run`), or the
  contract's `action` `{kind, lump, dir}`.

## What works, with the numbers

### open_file answers with the draft (cold, one fresh app process per file, one run each)

Command: `python -B prometheus/tests/draft_times.py --port 8796` (starts a fresh app with a new `--home` per file,
calls over HTTP, stops it). Machine shared with seven other builders while measured. "Engine read" is the part of
`open_file` that was there before this job (STEP read and meshing at 0.02 mm, the size check); "draft wait" is
what this job adds: `open_file`'s wait for the drafts after the read (`draft_s` in the answer).

| file | triangles | `open_file` call | engine read | draft wait | pull | lumps | lump names |
|---|---:|---:|---:|---:|---|---:|---|
| `incoming/parts/housing.step` | 18,924 | 3.72 s | 2.92 s | 0.74 s | +Z | 11 | side window, side hole, snap ledge, USB-like side slot |
| `incoming/parts/housing-big.step` | 34,980 | 4.60 s | 3.62 s | 0.96 s | +Z | 11 | same |
| `incoming/parts/housing-drafted.step` | 45,020 | 4.37 s | 3.03 s | 1.32 s | +Z | 14 | same and recess |
| `examples/skew-sliders.step` (the checks' box) | | 2.00 s | 1.83 s | 0.17 s | +Z | 2 | curved undercut |
| `examples/six-hook-ring.step` | | 2.20 s | 1.97 s | 0.22 s | +Z | 6 | snap ledge, recess, side window |
| `swarm/parts/ring-turned.step` (tilted ring) | | 2.37 s | 2.09 s | 0.25 s | [-0.527, -0.345, 0.777] | 6 | same |

On all six the draft (pull, ranked pulls, numbered named lumps each with the quick mold's proposal, the card) was
in the first answer; none was "coming". So the draft adds 0.17 to 1.32 s to `open_file`, inside the 2 s window;
the whole first answer takes 2.0 to 4.6 s because the engine's own read takes 1.8 to 3.6 s, which this job did not
change. Triangle counts are the engine's read, from an earlier probe in this job (one fresh process per file); in
that probe `from_triangles` alone took 0.66, 1.23 and 1.60 s on the three housings.

A second run of the same command near the end (the script by then also times a second `look` and an `mcp.py`
session), same machine, busier:

| file | `open_file` | engine read | draft wait | in first answer | first `look` | `look` again | `try` pull | `try` move | `mcp.py` look images |
|---|---:|---:|---:|---|---:|---:|---|---|---:|
| housing | 3.40 s | 2.53 s | 0.76 s | yes, 11 lumps | 1.06 s | 0.030 s | 1.35 / 0.00 s | 0.27 / 0.02 s | 4 |
| housing-big | 5.54 s | 4.15 s | 1.36 s | yes, 11 | 1.28 s | 0.028 s | 1.50 / 0.03 s | 0.26 / 0.02 s | 4 |
| housing-drafted | 8.23 s | 3.88 s | 4.35 s | **no**: `drafts_coming` | 8.04 s (gave up) | 7.69 s (gave up) | 11.24 / 0.00 s | not run | 4 |
| skew-sliders | 3.21 s | 2.97 s | 0.23 s | yes, 2 | 0.78 s | 0.012 s | 1.19 / 0.00 s | 0.31 / 0.01 s | 4 |
| six-hook-ring | 3.25 s | 2.97 s | 0.27 s | yes, 6 | 0.74 s | 0.024 s | 0.31 / 0.00 s | 0.10 / 0.00 s | 4 |
| ring-turned | 3.44 s | 3.08 s | 0.35 s | yes, 6 | 0.77 s | 0.031 s | 0.36 / 0.00 s | 0.09 / 0.00 s | 4 |

The drafted housing missed the 2 s window in that run: the answer said its draft was still being worked out,
`look` waited its 8 s twice and answered "still being worked out", and `tool.py look` took 97.8 s, which I cannot
explain from the code (the app gives up waiting after 8 s; the door's own start-up was the rest, not measured).
Run again alone right after, on a quiet machine (1% CPU), in a fresh app: draft 1.80 s and 1.98 s (two opens),
`look` 1.52 and 1.53 s, both drafts in the first answer. So this part's draft takes 1.3 to 2.0 s over four runs,
right at the window, and misses it when the machine is busy; the app then says so, as designed.

The 9-part demo (`prometheus/demo/assembly.step`, one cold run): first answer 6.03 s (engine read 3.89 s, draft
wait 2.07 s), 4 of 9 drafts in it and the other 5 named in `drafts_coming`; 3 s later `mold.json` carried all 9
drafts with pictures. The draft's lid pull, +Y 45° toward +Z, is the pull in the demo's own session.

### The decision list stays empty until the engineer's word

Shown by `app-draft` (in `run.py quick`) and by hand on the housing (port 8795, this job): `session.json` after
`open_file` alone has `"decisions": []` and the same keys as before (`current, decisions, file, format, lump_book,
parts`); `keep` of a draft lump before any pull is refused and leaves it empty; after `set_pull` with the draft's
pull and `keep 1` it holds two entries, the pull and one `keep` with `from: "draft"`. Pasted below.

The box (`examples/skew-sliders.step`), one cold run, fresh app on port 8796:

    open_file:  "Opened skew-sliders.step: 1 part, read in 3.73 s. Draft, not proved: at pull +Z the quick mold finds 2
                 caught lumps on skew-sliders (2 curved undercuts); look gives the card and pictures. No pull is set yet,
                 so nothing is built."
    session.json decisions after open_file:  []
    keep 1:     "Draft lump 1 is a slider for the draft's pull, +Z, and skew-sliders has no pull yet. If the engineer
                 agrees with that pull, call set_pull with [0.0, 0.0, 1.0] first, then keep the lump."   (refused; still [])
    set_pull:   "Pull for skew-sliders set to +Z, recorded as d1. Built in 1.05 s. 2 lumps caught, 492.6 mm³."
    keep 1:     "Made slider-1, which frees all 287.7 mm³. Kept draft lump 1 (curved undercut) as a slider going +X 20°
                 toward -Y, recorded as d2. Built in 2.02 s. 1 lump caught, 204.9 mm³."
    session.json decisions after set_pull and keep 1 (times and the pull's result cut):
      {"id": "d1", "part": "skew-sliders", "kind": "pull", "dir": [0.0, 0.0, 1.0], "from": "numbers",
       "why": "engineer agrees with the draft pull", ...}
      {"id": "d2", "part": "skew-sliders", "kind": "keep", "under": "d1",
       "items": [{"kind": "slider", "dir": [0.939693, -0.34202, 0.0], "at": [-30.0168, -40.1741, 16.9558],
                  "piece": "draft lump 1 (curved undercut)", "name": "slider-1"}],
       "why": "engineer: take the draft slider for lump 1", "from": "draft",
       "result": {"built": true, "caught": 1, "caught_mm3": 204.9, "made": 1, "of": 1}}
    mold.json draft status after that: "checked"

The draft said 2 lumps, 491.6 mm³ (288.5 and 203.1); the exact engine then found 2 lumps, 492.6 mm³, and the kept
slider freed 287.7 mm³ of the 288.5 the draft gave lump 1.

The `draft` block of that `file_parts` entry in `mold.json` right after `open_file` (the four ranked pulls after the
second cut for length; nothing else changed):

    {"status": "draft", "pull": [0.0, 0.0, 1.0], "pull_words": "+Z",
     "pulls": [{"dir": [0.0, 0.0, 1.0], "words": "+Z", "caught_mm3": 491.6, "lumps": 2,
                "note": "Coarse estimate of steel blocked along this pull."},
               {"dir": [0.0261, 0.0717, 0.9971], "words": "+Z 2° toward +X, 4° toward +Y", "caught_mm3": 2026.9, "lumps": 17,
                "note": "Coarse estimate of steel blocked along this pull."}, ...4 more],
     "grid_mm": 0.511,
     "lumps": [{"n": 1, "name": "curved undercut", "feature": "curved undercut", "at": [-30.02, -40.17, 16.96], "mm3": 288.5,
                "mesh": "builds/6decb0938d8c/draft-1.stl",
                "action": {"kind": "slider", "dir": [0.9397, -0.342, 0.0], "frees": 0.99, "words": "+X 20° toward -Y"}},
               {"n": 2, "name": "curved undercut", "feature": "curved undercut", "at": [30.75, -42.22, 16.96], "mm3": 203.1,
                "mesh": "builds/6decb0938d8c/draft-2.stl",
                "action": {"kind": "slider", "dir": [0.342, -0.9397, 0.0], "frees": 0.99, "words": "-Y 20° toward +X"}}]}

It has no `pictures` yet because they were still being drawn when it was read; the app writes `mold.json` again
when they are done. On the housing, read by hand a few seconds after `open_file`, the block ended with
`"pictures": ["look/housing/pull-iso.png", "look/housing/opposite-iso.png", "look/housing/parting.png",
"look/housing/across-pull.png"]`. The same entry also has `name`, `mesh`, `built`, `pull`, `faces` as before, and
`checking` while an exact build runs.

### look, try, through both doors

From the same six cold runs: the first `look` right after `open_file` waits for the pictures, 0.47 to 1.29 s
(`seconds.pictures` 0.47 to 1.29 s for four 900 x 648 PNGs); once they are drawn, `look` answered in 0.007 s
(housing, by hand, a few seconds after `open_file`) and 0.025 s (a part of the 9-part demo).
`try` with a pull: 0.25 to 1.62 s the first time on a part, 0.00 to 0.02 s asked again (kept per part). `try`
with a move: 0.07 to 0.28 s cold, 0.00 to 0.02 s again. Through `tool.py` (a new Python process per call) `look`
and `try` took 0.42 to 0.52 s each, all answered. `app-draft` checks `look` through `mcp.py` (four PNG image blocks
and the same card as over HTTP) and `try` through `mcp.py` and through `tool.py try lump=1 piece=slider
direction=+X`.

`try` with a move agrees with the quick mold's own figure for the move it proposed: on the housing's 11 lumps,
`trial.move` gave 0.94, 0.94, 0.94, 0.83, 0.91, 0.97, 1.0, 0.82, 1.0, 1.0, 1.0 where Sol's code gave 1.0, 0.95,
0.95, 0.78, 0.84, 0.94, 1.0, 0.77, 1.0, 0.99, 1.0; the reversed directions gave 0 to 0.16. Example answer: "A slider
for draft lump 4 (snap ledge) going +Y would free about 6% of its 364.5 mm³; about 342.3 mm³ would stay caught.
The draft proposed a slider going +Y 20° toward +Z, freeing about 78%, at the draft's pull +Z." (Straight +Y runs
into the opposite wall; the tilt clears it.)

### Status in mold.json: draft, checked, stale

`app-draft` checks `draft` after open, `checked` after `set_pull` with the draft's pull and its build, `stale`
after another pull. By hand on the housing: after `set_pull` +Z the exact build was still checking at 8 s and the
part's `file_parts` entry held both `checking` and `draft` with status `draft` (the draft stays on screen under
the checking line); after it landed, `checked`. Once checked, the status stays checked for that pull, also while a
later decision's build is checking (so the window does not bring back draft lumps that ignore the new piece).

### view and picture while only the draft exists

The app's own web window (`prometheus/window`, served by the app) opened in a browser on a test app (port 8796,
the box open, no pull): `view` answered in 0.014 s and `picture` in 0.127 s inside the app (the calls waited for
the window to show the result first; the machine was loaded by the full suite then). Both answers carried the
draft line. The picture showed the bare box: the web window does not draw drafts. So the line first said "The
window shows the draft of ...", which is false for the web window; it now reads "The draft of skew-sliders, not
proved, has 2 lumps at pull +Z; look gives the card and numbered pictures." (true whatever the window draws). The
pull-side picture from `look` on the box was looked at: balloons 1 and 2 sit on the two skew bosses with their
proposed slider arrows, as the card numbers them.

### The self-check

- `run.py quick --port 8795`, run twice on this branch (before and after the `app-draft` check was added): 32 of
  33, then 33 of 34. Passing every time: 31 of the 32 checks of round 2 (with `app-restart-replay`, `doors-agree` with 21
  tools listed alike by HTTP, `tool.py` and `mcp.py`, `doors-every-tool` with `look` and `try` answering an empty
  call, `say-first-sentence` over 34 answers), background's `app-long-build`, and `app-draft`. The 32nd,
  `engine-ways-deferred`, failed both times; it fails the same way on the base commit (below). The run on the final commit is under "Final run".
- `run.py full --port 8795` once on this branch: 27 of 34, on a machine so loaded (my own window check on port 8796
  ran at the same time) that the app took over 40 s to start in three checks and 200 s to read the box. The seven
  failures rerun alone in full mode: `app-restart-replay`, `app-long-build`, `app-draft`, `order-in-answers` pass;
  `app-angled-pull`, `engine-official-guess`, `engine-ways-deferred` fail exactly as on the base commit.
- Final run, `run.py quick --port 8795` on commit 7879dea (the code as delivered; every later commit is report text):
  31 of 34 in 396 s. `refusal-names` and `order-in-answers` failed because a box build ran past 8 s into "Still
  checking" (busy machine); run again alone at once, both passed (15.1 s and 11.0 s). `engine-ways-deferred`
  failed as on the base commit. `app-draft` passed (14.0 s).
- `app-draft` (about 11 to 20 s): the draft in the first answer (`draft_s` 0.19 to 0.28 s on the box), numbered
  lumps with names and actions, a card that says nothing is proved, `decisions: []` after `open_file`, the block in
  `mold.json` with its meshes served, `look` with four PNGs and a legend for every lump, `look` through `mcp.py`
  (four PNG image blocks, the same card), `try` over HTTP, `mcp.py` and `tool.py try lump=1 piece=slider
  direction=+X`, `caught` before a pull, `keep` refused without a pull and nothing recorded, status `checked`
  after `set_pull` at the draft's pull, `keep` of a draft lump recording exactly one entry, that session replayed
  after an app restart with the same decisions and pieces, status `stale` after another pull.

## What does not work, or is not right yet

- On the housing the exact engine refused the draft's slider for lump 3 ("would run into caught-12 by 4.41 mm and
  the part by 0.43 mm"). That exact build reported 12 lumps and 3.1 million mm³ caught, which matches the graze fault
  the plan describes on these housings (the cavity refused, so the block counts as caught; job `graze`); I did not
  check caught-12 further. The entry stayed with `made: 0` (job background's rule for a build that lands late). On
  the box, `keep 1` was made.
- Three checks fail, each the same way on plain exports (`git archive`) of the base `d843d57` and of
  `build/background` run on this machine today, so not caused by this branch: `engine-ways-deferred` (quick and
  full: "box odd pull: ways() status is partial"), and in full mode only `app-angled-pull` ("caught after the pull
  [-0.6, 0.3, 0.74] returned lumps with no ways: ['caught-7']") and `engine-official-guess` ("9 cases pass strict but
  caught 204.9 mm3, engine.md says 0.0 mm3"). The first two report a ways search that did not finish (status
  `partial`, "not all known yet"); why the third differs from engine.md was not looked into. The machine was at 72%
  CPU on 64 threads with 52 Python processes of the other builders when I measured it.
- The stand-in's lump meshes are cubes of the lump's volume at its anchor, and its card is a plain listing; both
  are the contract's stand-in and go when `quick-engine`'s module lands.
- The drafted housing gives 14 lumps from the engine's triangles and 17 from Sol's own reader; which is nearer the
  exact engine is for `quick-engine` to measure.

## Not checked

- The window drawing the draft (job `quick-window`); only that `mold.json` carries the block the window reads.
- `view` and `picture` with the native window: not run here (no exe is built in this worktree; the window is job
  `quick-window`'s). Checked with the app's web window instead, see above.
- A single part whose own draft takes over 2 s: the "still being worked out" answer and `drafts_coming` were seen
  only on the 9-part demo, where five parts were still coming.
- The tilted test set beyond `ring-turned`, B-spline parts, the tester's big parts (38,224 and 75,136 triangles; not
  on this machine), and customer parts.
- How the new `INSTRUCTIONS` (job `eyes`) and the agent use `look` and `try`.

## For the merge

- Take `prometheus/trial.py` with this branch: `try` with a move needs it, and it does not depend on the quick
  mold's private names.
- `quick-engine`'s `from_triangles(tri, pull, budget, faces)` is called with `faces` = the engine's own face list
  for the solid (`solids[i]['faces']`: kind, area, point, axis, radius, normal, first, count). If its module wants
  another form, only `draft_job` and `try_` in `app.py` call it.
- The app reads `result['grid_mm']` when the module gives it, else uses Sol's grid rule.
- `build/background` is already merged into this branch (64f375b, clean). `prometheus/tests/run.py` gained one
  import and one line (`app-draft`, quick and full), beside background's own change to it.
- For job `eyes`: `keep` of a draft lump needs the draft's pull in force first (`set_pull`, on the engineer's word);
  `try` takes `pull`, or `lump` + `piece` + `direction`, or `action`; `caught` before a pull answers with the draft's
  lump count instead of refusing.
