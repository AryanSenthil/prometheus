# Build round 3: the merge (`build/next`)

Job `integrate`. Worktree `.swarm\b3\next`, branch `build/next`, cut from `draft` (d843d57). Ports 8805 to 8807. Every
number below comes from a run made in this job, on this computer, with its command; nothing unrun is written as
working. The machine was shared with many other agents throughout (read at 1d75bb3: CPU 87% on 128 logical
processors, 151 Python processes; later 45% and 32 of 64 GB free), so every time here is a loaded time.

## Where it stands

Seventeen merges are in (fourteen branches, three of them twice), plus three commits of the merge's own. The full
self-check at 0ef79b6 passed 38 of 40; one of the two failures (`quick-caught`, a reference written by the old
engine) is fixed by b36d72b, and the other (`app-long-build`) is a check whose premise the merge removed: the big
housing now builds inside the 8 s budget. Final full run at b36d72b: **39 of 40 in 281.5 s**, only `app-long-build` failing. The strict judge cases all
hold (9/9, 9/9, 12/12, 12/12). The native window builds. The window's draft test, a real session from the merged app
in the built window, the long build on the big housing and the resize check all hold, except two facts of
background's long-build script that count the draft's striped lumps as caught (below). The first-answer test could not
run a model: the Claude CLI on this machine has no sign-in (it needs `claude auth login` once, by a person).

## Merge table

| branch | tip merged | merged at | conflicts | checks after |
|---|---|---|---|---|
| `build/pictures` | 3e5b7b3 | e71dc9e | none (adds files) | `python -B -m prometheus.tests.checks_quick_pictures`: pass, 11 balloons per view, 0 crossings, 1.53 s |
| `build/graze` | 1dbe875 | 8937688 | none | with the next two |
| `build/eyes` | 8246d1f | d7523f5 | none | with the next |
| `build/background` | 7f716be | 1d75bb3 | none textual; one between branches (`app-long-build`, below) | quick 32/33, full 30/33 |
| `build/background` again | 208fd3d (report) | c8908d9 | none | none needed |
| `build/pictures` again | 9685f70 (the checker's fix) | 0dd3029 | none | pictures check pass, hidden lists given |
| `build/quick` (window) | 128bd5a | a25f2ed | `native/src/state.h`, `native/src/modules/panels.cpp` | native build; `draft_window.py` 4 of 4 cases, twice |
| `build/quick-engine` | 7d99980 | dab043b | `engine/quick/pictures.py`, `tests/checks_quick_pictures.py` (add/add), `tests/run.py` | `run.py quick --only quick-*`: 5/5 in 22.7 s |
| `build/port` | 69e613b | c94af32 | `prometheus/app.py` (2 hunks), `prometheus/TOOLS.md` | quick 35/38 |
| `build/graze` again | b0248fa (the checker's report and probe) | ecfb86b | none | with the next |
| `build/quick-app` | 8bf59fb | 1862fce | `engine/quick/__init__.py`, `engine/quick/pictures.py` (add/add), `TOOLS.md`, `tests/run.py` | with the integration commit |
| `build/parts` | b807e75 | aa5ade8 | none (adds files) | exact engine on two of its parts, below |
| `build/mesh` | cce3d79 | aeba02b, then 38767ce | none; 38767ce switches `write_meshes` to `lumpmesh` | `lumpmesh_check.py` 106/106; `quick-meshes-card` pass |
| `build/resize` | 5eec810 | 1dd154a | `native/README.md` | native build; `resize_check.py` pass |
| the merge's own | - | 85c4858 | - | `merge-piece-note`, `app-draft` pass; quick 38/40 |
| `build/ways` | 2810411 | 0ef79b6 | none | full 38/40 (below) |
| the merge's own | - | b36d72b | - | `quick-caught` passes in quick and full |

Not merged, as the coordinator said: `build/freeform`, `build/features`, `build/graze-claude`.

## Conflicts and how they were resolved

- **build/quick, `native/src/state.h`**: one line, a comment's spacing. Took build/quick's file whole; it is
  byte-identical to build/quick's and already holds background's `checking, checkingStage`.
- **build/quick, `native/src/modules/panels.cpp`**, two hunks. The caught-count tooltip: build/quick's draft wording.
  `drawStatus`: background's later line (b76b634), which sets `checking = true` for its centred placement block, with
  build/quick's comment; build/quick's `status_line` report line kept (its test reads it). The merged file is
  build/quick's plus background's centring and nothing else (`git diff build/quick -- prometheus/native/src/modules/panels.cpp`).
  `result.cpp`, `app.cpp`, `overlay.cpp` auto-merged to build/quick's exact text (it had taken background's 224eb3f
  by hand); `timeline.cpp` adds background's "not did-not-build" words. No block is doubled.
- **build/quick-engine, the pictures module and its check** (both added): build/pictures' copies (9685f70), as the
  coordinator asked; quick-engine carried the older 3e5b7b3 copy, byte-identical to build/pictures' first commit.
- **`tests/run.py`** (quick-engine, then quick-app): every import and row kept. 41 checks listed at the end.
- **build/port, `prometheus/app.py`**: the usage line takes `[--port N]` and `[--budget s] [--ceiling s]`; `main`
  takes port's recorded-port default and port-taken refusal with background's `--budget`/`--ceiling` and
  `global BUDGET, CEILING`. **`TOOLS.md`**: eyes' "Look first", then port's Start line. `CLAUDE.md` merged on its own.
- **build/quick-app, `engine/quick/`**: quick-engine's folder whole and build/pictures' `pictures.py`; quick-app's
  stand-in (`__init__.py`, `quickmold.py`) dropped; `trial.py` kept. **`TOOLS.md`**: quick-app had turned the whole
  file from CRLF to LF, so it conflicted end to end. Back to CRLF, with quick-app's draft paragraph and its `open_file`,
  `look`, `try`, `caught` and `keep` rows, eyes' section and port's Start line; no later edit of background or port to
  those rows was lost (`git diff b6ce288 208fd3d -- prometheus/TOOLS.md` is empty). `app.py`, `mcp.py`, `tool.py`
  merged on their own: eyes' INSTRUCTIONS, port's start-up, background's `ended` status, quick-app's draft, `look` and
  `try` are all in, and `app.py` parses.
- **build/resize, `native/README.md`**: two new sections at the same place; both kept. `native/src/app.cpp` merged on
  its own with resize's redraw, build/quick's shutdown fix and background's checking report.

## The merge's own changes

- **38767ce**: `engine/quick/__init__.py` takes `write_meshes` from `lumpmesh` (build/mesh), as the coordinator
  asked: quick-engine's surfaces leave 9 of 106 lumps open at edge or corner contacts.
  `python -B prometheus\tests\lumpmesh_check.py`: 106 lumps on 21 parts, 106 pass, 9 repaired (152 cells added).
  `run.py quick --only quick-meshes-card`: 11 closed STLs on the housing, volumes within 0.00%. Known limit (from the
  mesh report, not rerun here): on the drafted housing 9 repaired lumps are up to 3.5% larger than their mm3, so
  quick-engine's 0.5% volume test would fail there if it were run on that part; the test is not loosened.
- **85c4858**, three things between branches:
  - `App.summary` now passes each piece's `note` and `proof`, so every door's build answer carries a half's graze note
    and an unproved half's status (the graze checker's finding).
  - `worker.py`: when the exact engine leaves mesh slivers thinner than 0.005 mm out of the mold (graze's dust
    allowance), the cavity's note says how much. Four lines in the piece assembly of `snapshot`. On the housing at +Z:
    "0.0668 mm3 of mesh slivers thinner than 0.005 mm are left out of the mold." It counts the dust graze's change
    leaves out (`Mold.omitted_dust`), not the older dust the engine dropped before graze.
  - `kinds_words`: quick-engine names a lump "snap ledge 4"; quick-app was written against the stand-in's names
    without the number, and counted every such name as an undercut. The number is now dropped before counting; the
    housing's `open_file` says "a side window, 3 side holes, 6 snap ledges and a USB-like side slot".
  - New check `merge-piece-note` (quick, in `tests/checks_merge.py`): on the housing, `try` names the snap ledges, and
    `set_pull`'s answer carries the cavity's note, the same as `mold.json`. With the old summary line put back for
    one run it fails ("the cavity in the answer has no note of the dust left out").

- **b36d72b**: quick-engine's `parts/quick/exact.json` was written by `draft`'s engine, which crashed on three tilted
  parts that graze fixed (`window-housing-tilted`, `louvre-panel-tilted`, `skew-turned-tilted`), so `quick-caught` in
  full mode found it stale, as it is meant to. Rebuilt with `python -B prometheus\tests\checks_quick.py --reference`
  (4.7 s): only those three cases change, from a crash to 3, 10 and 2 exact lumps. `quick-caught` then passes in quick
  and full: volume right on 68 of 70, count on 69, big lumps 140 of 153; the floors (65, 67, 125) are unchanged.

## Contract section 1, the real module against quick-app's calls

quick-app was written against the stand-in. Its calls match quick-engine's signatures: `from_triangles(tri,
budget=, faces=)` with `engine.read`'s face list (quick-engine's `_faces_from_app` takes exactly that), `write_meshes(res,
folder, prefix='draft')` (sets the file name; the app adds `builds/<key>/`), `card(res, name, size)` (a list of three
sizes is accepted), `pictures.draw(tri, pull, lumps, folder)`. `try` reads only `name`, `feature`, `at`, `mm3`,
`action`, `as_decision`, `pull`, `pulls`, which both give. The one difference was the names, fixed above.

## Check runs

| tree | command | result | seconds | failures |
|---|---|---|---|---|
| 1d75bb3 | `python -B prometheus\tests\run.py quick --port 8805` | 32/33 | 296.0 | `engine-ways-deferred` (partial) |
| 618142b | `run.py full --port 8805` | 30/33 | 301.5 | `app-angled-pull` (ways not all known yet), `engine-official-guess` (204.9 mm3 vs 0.0), `engine-ways-deferred`. Strict judge held: official halves 9/9 (15,348.6 mm3 = engine.md), hard halves 12/12 (23,227.5), hard guess 12/12 (1,000.0), official guess 9/9 strict |
| 618142b, faces cache moved aside | `run.py full --port 8805 --only engine-official-guess,engine-ways-deferred,app-angled-pull` | 0/3 | 106.5 | the same three; a cold cache does not clear them here |
| dab043b | `run.py quick --port 8805 --only quick-pull,quick-caught,quick-cold,quick-meshes-card,quick-pictures` | 5/5 | 22.7 | none: pull first on 42 of 44, top three on 44; volume on 65 of 67, count on 67; cold draft 1.11 s (limit 2.0) |
| c94af32 | `run.py quick --port 8805` | 35/38 | 284.7 | `app-angled-pull` (crashed: StopIteration, `checks_app.py:21`), `app-long-build` (`set_pull` answered in 10.0 s), `engine-ways-deferred` |
| 85c4858 | `run.py quick --port 8805 --only merge-piece-note,app-draft` | 2/2 | 18.7 | none |
| 85c4858 | `run.py quick --port 8805` | 38/40 | 253.8 | `app-long-build` (built in 7.65 s, inside the budget), `app-draft` (the draft of skew-sliders still being worked out at open) |
| 0ef79b6 | `run.py quick --port 8805 --only app-long-build,app-draft`, twice; `--only app-draft` once | long-build 0/2, draft 3/3 | 22.5, 22.6, 12.3 | long-build: built in 7.71 and 7.73 s; app-draft: draft in 0.15 to 0.17 s |
| 0ef79b6 | `run.py full --port 8805` | 38/40 | 283.3 | `app-long-build` (built in 7.63 s), `quick-caught` (exact.json stale on the three tilted parts graze fixed; rebuilt in b36d72b). Strict judge: official halves 9/9 (15,348.6 = engine.md), official guess 9/9 (0.0 = engine.md), hard halves 12/12 (23,227.5), hard guess 12/12 (1,000.0); `engine-ways-deferred` complete (1.6 s and 6.2 s, 5 ways replayed); `app-angled-pull` 4 pulls, median 0.53 s |
| b36d72b | `run.py quick` and `full --port 8805 --only quick-caught` | 1/1 each | 3.9, 8.0 | none |
| b36d72b (final) | `run.py full --port 8805` | 39/40 | 281.5 | `app-long-build` only (built in 7.53 s). Strict judge 9/9, 9/9 (0.0 = engine.md), 12/12, 12/12; `engine-ways-deferred`, `quick-caught` (68 of 70, 69, 140 of 153), `merge-piece-note`, `app-angled-pull` (4 pulls) and `doors-agree` pass |

## The window and the long build

- **Native build** (`prometheus\native\build.bat`): at c94af32, 162 s, exit 0; at 85c4858 (resize in), 16 s
  incremental, exit 0.
- **The draft test** (`python -B prometheus\native\tests\draft_window.py --port 8806 --out <folder>`), at c94af32, run
  twice: draft 15/15, checking 17/17, checked 9/9, stale 8/8, exit 0. In the checking shot the draft stays striped and
  numbered under background's centred "Checking: the exact build of pull +Z, 6 s so far" line: both behaviours.
- **A real session in the built window** (the coordinator's ask; a small driver in this job's scratch folder, not
  committed: the merged app on 8807, `open_file` on `prometheus\tests\parts\housing.step`, `look`, the window headless
  with `--shot --report --quit`, then `set_pull` at the draft's pull and the window again), at 85c4858: 13 of 13 facts.
  `open_file` 2.92 s; `look` 0.85 s, 4 pictures; the window read the app's own draft block, drew 11 of 11 lumps with
  lumpmesh's surfaces (12 to 198 triangles each), balloons 1 to 11, 11 arrows, "draft, not proved", no exact steel;
  after `set_pull` (2.70 s, 11 lumps, 4,587.0 mm3) the draft was `checked`, not drawn, and the 11 exact lumps were.
- **The long build** (`python -B prometheus\tests\long_build_window.py --port 8806 --part examples\housing-big.step
  --out <folder>`), at c94af32, the app's own 8 s budget: 10 of 10 facts. `set_pull` answered in 8.04 s saying
  checking; the window during the wait drew 0 caught lumps (0 red pixels); the exact result landed 10.9 s after the
  pull, cavity and core as pieces and 11 lumps, 4,485.3 mm3, none with the stock note. On background's own branch,
  before graze, the same run took 20.8 to 25 s and landed a 9,029,503 mm3 refused cavity.
- **Resize** (`python -B prometheus\native\resize_check.py --port 8806 --part incoming\parts\housing.step`), at
  85c4858: pass. 12 steps (sizes, a storm of 30, the held border twice, maximize 3840x2054, restore, minimize); every
  picture back in 0.09 s or less, none dark (worst 0.6% in the middle third); a picture asked while minimized refused
  at once with the reason.

## Graze on the parts branch's parts

`python -B <scratch>\exact_notes.py prometheus\tests\parts\families\front-shell.step ...pump-housing.step`: one
`engine.build` at +Z, ways off, 120 s, the merged engine (85c4858), one run each:

| part | triangles | seconds | halves | caught |
|---|---:|---:|---|---|
| front-shell | 41,028 | 2.7 | cavity and core as pieces, one move each | 7 lumps, 715.6 mm3 |
| pump-housing | 6,944 | 1.4 | cavity and core as pieces, one move each | 2 lumps, 9,929.6 mm3 |
| housing (for comparison) | 18,924 | 2.8 | the same | 11 lumps, 4,587.0 mm3 |

On draft the coordinator saw the whole top half caught on the first two (1.93e6 and 1.34e6 mm3). Each cavity carries
the dust note.

## `doors-agree`, five times

`python -B prometheus\tests\run.py quick --port 8805 --only doors-agree`, five times in a row at b36d72b: 5 of 5 pass,
7.6 to 7.9 s ("faces and decisions equal over HTTP, tool.py and mcp.py; 21 tools listed alike by all three"). It also
passed in every whole quick and full run of this job (7 of 7).

## The first-answer test

No model could run. `claude` is not on the PATH; the desktop app's copy (`CLAUDE_CODE_EXECPATH`) answered a one-word
test (`-p "Reply with the single word ok." --model haiku --tools "" --max-budget-usd 0.02`) with `api_error`, cost 0,
and `auth status` says `loggedIn: false`, as eyes found. Codex is out of tokens (the coordinator). So the harness ran
in its `--dry` mode only: `python -B prometheus\tests\first_answer.py --port 8806 --dry prometheus\tests\parts\housing.step
swarm\parts\ring-turned.step prometheus\tests\parts\quick\tilted\lid-45-degrees.step`, 9.6 s. App, door and log work
on the merged build: the log is empty on all three (PASS), and the door's `open_file` answer now carries the draft
("at pull +Z the quick mold finds 11 caught lumps on housing (a side window, 3 side holes, 6 snap ledges and a USB-like
side slot)"; the ring 6 lumps at its tilted pull; the 45-degree lid nothing caught at its draft pull). The four text
checks fail in `--dry` by design (the "answer" is the door's own words, not an agent's). The "after" with Haiku needs
one person's action: `claude auth login` in a terminal, then the same command without `--dry`.

## Failures and whose they are

1. **`app-long-build` fails on the merged build** (2 of 2 at 0ef79b6, and in the final quick): `set_pull` on the big
   housing now finishes in 7.7 s, inside the 8 s budget, because graze removed the refused cavity, so the check's
   first condition ("still checking") cannot hold. It passed at 1d75bb3 and 618142b only because the machine was slower
   then. Job `background`'s check: have it force the long path, for example its own app started with `--budget 2`
   (`app.py` takes it), rather than rely on the part being slow. Not changed here.
   **The same script's window run** (`long_build_window.py --port 8806 --part examples\housing-big.step --budget 2`, at
   b36d72b): 8 of 10 facts. `set_pull` answered in 2.10 s saying checking; the result landed 8.8 s after the pull, 2
   pieces, 11 lumps, 4,485.3 mm3, no stock note. The two failures ("caught lumps drawn 11", "19086 red pixels" during
   the wait) are the draft's 11 striped lumps, which contract section 3 keeps on screen under the checking line: the
   window's report names them `draft 1` to `draft 11`, `exact_lumps` 0, the list says "draft, not proved", the line
   "Checking: the halves are not proved yet". For job `background`: count only exact lumps (not `draft <n>`) as caught
   in that script.
2. **`engine-official-guess`**: 9/9 strict but 204.9 mm3 caught against engine.md's 0.0, in full at 618142b and with a
   cold faces cache; it **passed** in full at 0ef79b6 (0.0 mm3). Graze found the 204.9 on `draft` too (`graze.md`).
   Intermittent and older than this merge; a guess with a fixed time budget on a loaded machine is the likely cause,
   not proved.
3. **`engine-ways-deferred`**: partial in every run before 85c4858; passed in the final quick (85c4858). Job `ways`
   explains it (the check ran `ways()` at the 8 s budget) and its check change is now merged (0ef79b6); in full at
   0ef79b6 it passed (complete in 1.6 s and 6.2 s, 5 ways replayed).
   The ways builder proposes the app's own background ways search get its own ceiling (60 s) instead of the 8 s
   budget, since `finish_ways` keeps partial as final: not done here; a follow-up for the deadline job.
4. **`app-angled-pull`**: at c94af32 it crashed with `StopIteration` (`checks_app.py:21`): under load the box's
   `set_pull` ran past the budget, the part was checking, and since background's change a checking part has no entry
   in `mold.json`'s `parts`, which `current_part()` assumes. In full at 618142b it failed differently ("the ways out
   are not all known yet"). It passed in both final quick runs. For the app checks: `current_part()` should say "still
   checking" (and wait with `wait_build`) rather than crash.
5. **`quick-caught`** in full at 0ef79b6: the stale reference, fixed by b36d72b (above).
6. **`app-draft`** failed once (85c4858 quick: "the draft of skew-sliders is still being worked out" at open) and
   passed 3 of 3 since, including straight after `app-long-build`. Timing under load; the answer said the truth.
7. **Lump names**: quick-engine names a lump "snap ledge 4"; contract section 2 shows `"name": "snap ledge"`. The app's
   counting is fixed (85c4858), but the window's list reads "side window 1: side window, 40 by 12 mm" (the number
   twice). For quick-engine (drop the number) or quick-app (strip it in `draft_block`).
8. **Known, not rerun here**: the browser window (`prometheus/window/app.js`) still calls a checking part "did not
   build" (background's report); the drafted housing's repaired lumps up to 3.5% over their mm3 (mesh's report).

## What was not checked

- The first-answer test with a model (above). The tester's real parts (not on this machine). Any other computer, or an
  unloaded one. `build/freeform`, `build/features`, `build/graze-claude` (not merged).

## Polish (job `polish`)

The four breaks named above, fixed in f5746ff on `build/next`, nothing else. Ports 8806 to 8808; every number from a
run made in this job on this (loaded) computer, one run each unless said.

1. **`app-long-build`** (failure 1). Before: the unchanged tree (a48c086, exported to a scratch folder) with
   `run.py quick --port 8807 --only app-long-build,app-angled-pull`: 1/2, `app-long-build` failed with "caught during
   the wait: The ways out are not all known yet": the pull brought back answered at the 8 s budget and the build
   landed straight after. Fix: `harness.App` takes `extra` app options; `long_build` stops the shared app, starts its
   own on the same port with `--budget 2`, runs the same steps with every assertion (`BUDGET_S` is now 2.0, so
   `set_pull` must answer within 3.5 s), and stops it; `run.py` starts the shared app again for the next check. After:
   pass in quick and full, "landed 8.3 s after the pull was brought back, 11 lumps, 2 pieces", 15.1 to 15.9 s.
2. **`long_build_window.py`** (failure 1, second half). Before: 8 of 10 (the integrator's run above). Fix, in the
   script only: a lump counts as caught only if it is exact (`result.lumps` minus the draft lumps the report lists
   under `caught.drafts`). With draft lumps drawn, the window's report must say `exact_lumps` 0 and the list
   "draft, not proved". A red pixel cannot tell a striped draft lump from caught steel, so the red count must be 0
   when no draft is drawn and otherwise rests on that report (the docstring says so). After:
   `python -B prometheus\tests\long_build_window.py --port 8807 --part examples\housing-big.step --budget 2 --out <scratch>`:
   10 of 10. `set_pull` 2.10 s, checking; during the wait 0 exact lumps, 11 draft lumps striped, 19,086 red pixels
   (the draft's); landed 9.3 s after the pull, 2 pieces, 11 lumps, 4,485.3 mm3, no stock note. Under the old counting
   the same run fails the same two facts (`result.lumps` 11, 19,086 red pixels).
3. **`current_part()`** (failure 4). It is the checks' helper in `prometheus/tests/checks_app.py` (the crash was
   `checks_app.py:21`), not app.py: app.py's own lookups of a built entry go through `need_build`, which already refuses
   a checking part with "Call wait_build ...". Fix: a missing entry is a check failure that names the checking status
   and says to call `wait_build`, never a `StopIteration`. Proof: `app-long-build` now calls `current_part` during the
   wait and needs "still checking" and "wait_build" in its refusal; it passed in quick and full. Not reproduced: the
   load-dependent crash itself (`app-angled-pull` passed before, 1.27 s, and after, median 0.53 s over 4 pulls in full).
4. **Lump names** (failure 7). Fix at the source: `engine/quick/mold.py` names a lump `snap ledge`, not
   `snap ledge 4`; `n` carries the number, as contract section 2 shows; the card and the draft block already number by
   `n`. `lumpmesh.py`'s volume error now names the lump by number. `quick-meshes-card` asserted that no two lumps share
   a name, which the contract does not want (the window and app.py's `draft_numbers`, which refuses a shared name and
   asks for the number, were written for repeated names): it now asserts no name ends in a number and `n` runs 1 to N
   in list order. After: the housing's lumps are (1, side window), (2, side hole), (3, side hole), (4 to 9, snap
   ledge), (10, USB-like side slot), (11, side hole). The window's list rows during the long build above read "1 side
   window, 40 by 12 mm", "2 snap ledge, 10 mm wide" (the integrator saw "side window 1: side window, 40 by 12 mm"). No
   C++ changed, so the window was not rebuilt: `python -B prometheus\native\tests\draft_window.py --port 8808 --out
   <scratch>`: 4 of 4 cases (draft 15/15, checking 17/17, checked 9/9, stale 8/8); it serves its own frozen draft, so
   it shows the window unharmed, and the long-build run above shows the new names in it.

| tree | command | result | seconds | failures |
|---|---|---|---|---|
| a48c086 (before, exported) | `run.py quick --port 8807 --only app-long-build,app-angled-pull` | 1/2 | 42.0 | `app-long-build` |
| f5746ff | `run.py quick --port 8806 --only app-angled-pull,app-long-build,app-draft,merge-piece-note,quick-meshes-card` | 5/5 | 46.5 | none |
| f5746ff | `run.py quick --port 8806` | **40/40** | 205.8 | none |
| f5746ff | `run.py full --port 8806` | **40/40** | 285.3 | none. Strict judge: official halves 9/9 (15,348.6 = engine.md), official guess 9/9 (0.0 = engine.md), hard halves 12/12 (23,227.5), hard guess 12/12 (1,000.0); `quick-caught` 68 of 70, 69, 140 of 153; `engine-ways-deferred` complete in 1.6 s and 6.0 s |

Before and after, whole suites: full 39/40 (the integrator's final run at b36d72b, only `app-long-build` failing) to
40/40; the long-build window 8 of 10 to 10 of 10; the draft window 4 of 4 to 4 of 4. Not done here: failures 2, 3, 6
and 8 above (not mine; 2, 3 and 6 passed in these runs), and the first-answer test (still needs `claude auth login`).
