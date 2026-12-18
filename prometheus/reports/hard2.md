# hard2: twelve parts from the owner's world, run through the engine

Twelve housings and caps, made by `swarm/hard-parts/hard-g/make_parts.py` (all valid closed solids, 25 to 100 mm). Each was run on the pull an engineer would pick and on one awkward pull: halves with ways deferred (`fast`), halves with ways, guess, each caught lump freed alone by its first offered way, and on the named pull the engineer's own decisions. 160 builds plus 11 follow-ups, each judged by the unchanged strict judge. **158 of 160 pass. 11 of 12 parts pass on every build. bayonet-ring fails.** Engine untouched. No code changed.

Seconds are measured around `engine.build()` in one long-running process with the package imported, as the app runs it. Four of these processes ran at once, and other builders were using the machine, so timings are noisy. The slow builds were timed twice (second figure in brackets).

| Part (named pull) | What the engineer wants | fast / ways / guess s | Caught on halves | Guess leaves | Strict |
|---|---|---|---|---|---|
| ribbed-box (+Z) | no-draft walls: a slider on each of 4 walls | 0.64 / 0.00 / 0.00 | 0 | 0 | 5/5 |
| groove-cap | ring groove in bore: pin + collapsing core | 0.12 / 0.68 / 1.95 | 1 lump, 265 | 0 | 6/6 |
| window-housing | window slider, boss-hole sliders, lifters | 0.10 / 0.67 / 0.81 | 5, 3552 | 0 | 11/11 |
| four-hooks | a lifter under each of 4 hooks | 0.04 / 0.10 / 0.11 | 4, 1728 | 0 | 9/9 |
| angled-bosses | pins along 3 compound-angle bosses | 0.21 / 1.96 / 4.72 | 9, 1012 | 0 | 12/12 |
| hooded-channel | channel closed behind a wall: is it hopeless? | 0.02 / 0.07 / 0.14 | 1, 5984 | 5372 | 8/8 |
| lip-box | 1.5 mm lip all round: side lifters | 0.02 / 0.10 / 0.60 | 1, 8362 | 1769 | 6/6 |
| louvre-panel | 11 overlapping 45 degree blades | 0.11 / 0.80 / 0.47 | 10, 4950 | 0 | 11/11 |
| bayonet-ring | 3 L-slots: radial slider per slot | 0.41 / 1.43 / 7.94 | 3, 328 | 46 | **5/7** |
| crossing-holes | two vent holes whose sliders cross: order | 0.06 / 0.28 / 0.41 | 2, 132 | 0 | 10/10 |
| thread-bore | 4 ring grooves in a bore: pin + core | 0.15 / 2.92 (3.72) / 7.94 (7.95) | 4, 885 | 637 (472 second run) | 8/8 |
| perfume-cap (turned in space) | thin cap, bead, outer groove, vent | 0.32 / 2.80 (4.26) / 7.94 | 2, 2995 | 715 | 6/6 |

On the awkward pulls (`<name>-odd`), all 61 results pass. Guess hit the 8 s budget on bayonet, thread-bore, perfume and window-housing. `ways=False` gave the same lumps and volumes as the default on all 24 cases. 63 of 64 offered ways freed exactly what they promised when taken as a decision.

## Failures and oddities, worst first

Commands run from the worktree root with `PY=C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. `run.py --one <case> <label>` rebuilds one result and judges it. Every folder `swarm/hard-parts/hard-g/out/<case>/<label>/` holds its `job.json`.

1. **Judge FAIL: a radial slider out of a bayonet slot loses steel.** One radial slider: fill FAIL, 2.38 mm3 missing. All three: 3.27 mm3 missing. Guess: 2.62 mm3 missing. The engine's own note calls each one "The whole lump leaves this way". The missing steel is thin slivers (0.01 to 0.16 mm3 each) along the inside of the round wall, the full height z 2 to 25, across the slider's angle. The same failure happens through `build.cmd`. Expected: pass with 0 caught. **Engine.**
   `$PY -B swarm/hard-parts/hard-g/run.py --one bayonet-ring dec-0` (also `extra.py bayonet-one-radial`, `run.py --one bayonet-ring guess`)
2. **An offered way is refused when it is taken.** angled-bosses-odd, caught-1, offers a slider freeing 183.7 mm3. Taking it gives "cavity cannot open with this decision. Move 1 bites part by 0.0265 mm." This is the quick-proof versus full-proof gap that `engine.md` predicted. The note also names the cavity, not the slider. **Engine.**
   `$PY -B swarm/hard-parts/hard-g/run.py --one angled-bosses-odd free-caught-1`
3. **No way is offered for a lump that plainly has one.** lip-box after the four side lifters: two straight 1387 mm3 strips along the long walls show `ways: []` with the note "...A short step then the pull, and splitting it, did not free it either". Guess also leaves 1769 mm3 there. A lifter at the strip along +Y with `step_mm: 2` frees 1266 of 1387. The same lifter without `step_mm` is refused. **Engine** (the lifter step search).
   `$PY -B swarm/hard-parts/hard-g/extra.py lip-strip lip-strip-auto`
4. **A plainly better way is not offered.** Each bayonet slot is offered only a sideways slider that frees 26 of 109 mm3. The obvious radial slider frees the whole lump, and the engine agrees when asked (apart from #1). **Engine.**
   `$PY -B swarm/hard-parts/hard-g/run.py --one bayonet-ring halves`
5. **Lifters are refused with a useless note, and inconsistently.** The note is "The part or remaining steel blocks the step or the following pull."
   - four-hooks, four lifters at step 1: all refused. The real reason is that a numbered lifter leaves before the cavity. With `{"kind":"order","piece":"cavity","step":1}` all four are made (`extra.py hooks-cavity-first`).
   - groove-cap, one inward lifter (also with `step_mm: 4.5`): refused. The same lifter after a bore pin is made, freeing a 109 mm3 share (`extra.py cap-lifter-stepmm cap-bore-pin-lifters-unnumbered`). thread-bore behaves the same.
   - Refused decisions come back with `id: null`, while made ones are given d1, d2 and so on.
   **Engine.**
   `$PY -B swarm/hard-parts/hard-g/run.py --one four-hooks dec-1`
6. **A piece is plainly wrong though the judge passes it: a 33 mm lifter stroke for a 1.5 mm lip.** On lip-box, the auto step is 33.0 mm. With `step_mm: 2` the same lifter frees the same 1528 mm3. "Smallest step that works" is not the smallest. **Engine.**
   `$PY -B swarm/hard-parts/hard-g/extra.py lip-short-step` against `run.py --one lip-box dec-1`
7. **Face sliders and bore pins never take caught steel, so the engineer's natural decision does half the job.**
   - perfume-cap: two outer half-sliders on the decoration groove are refused with "No steel of the cavity or the core rests on these faces". That is true, because the groove steel is caught, but the note does not say so or point to the lump.
   - angled-bosses: a bore pin that fills each hole forms only 16 to 22 mm2 of about 130 mm2. The plug in the hole stays caught and needs a second slider along the same axis (`extra.py bosses-pins-then-plugs`): two pieces for one hole.
   This is the contract's rule working as written. **Engine/contract: owner's call.**
8. **Slow.**
   - Decisions only: the perfume-cap decision build (three decisions, no guess) took the full budget twice (7.94, 7.90 s) and left "not worked out within the time budget" on its lumps. Single free-lump builds took 4.8 to 6.3 s on thread-bore-odd, window-housing-odd, perfume and bayonet-odd.
   - Ways: halves with ways took 2.7 to 4.3 s on thread-bore and perfume.
   - Guess: 8 of 24 guesses hit or neared the 8 s budget. Results bound by the budget vary from run to run: thread-bore guess left 637 mm3, then 472.
   **Engine** (noisy machine).
9. **Minor wording.**
   - window-housing's -X wall slider "forms 2000 of the 1986 mm2 asked for": the filled screw-hole outlines are counted as formed.
   - The crossing-holes order refusal says only "would run into the steel still in place". It does not name slider-1.
   **Engine.**
10. **My own part, now fixed.** The first louvre (slanted slots through a flat 3 mm plate) caught nothing on +Z. The engine was right: a straight-walled slot through a plate is not an undercut. I replaced it with overlapping blades. **Part's fault.**

## What passed cleanly

Five parts showed nothing beyond the minor wording in #9:
- **ribbed-box:** each of the four no-draft wall sliders forms its whole wall. All four at step 1 together, then the cavity at step 2: pass.
- **window-housing:** window, holes and under-boss lifters leave 0 caught. Wall-then-holes and holes-then-wall both pass.
- **crossing-holes:** A then B and B then A leave 0 caught. B ordered before A is refused, and the pair at the same step is refused with "run into each other by 1.656 mm".
- **louvre-panel:** 10 lumps, each with a whole way. Guess leaves 0.
- **hooded-channel:** no whole way; notes say what blocks; shares are honest.

## Not checked

- The app, window and MCP (port 8765 left alone).
- Ejectors, `name`, lifters with `cut` (a true collapsing core with parallel-sided segments on these parts), budgets other than 8 s, `ways()` partial or unavailable status, several parts in one file, memory.
- The strict judge itself was not audited.
- The run-everything command is `strict.run('prometheus/engine', set(), 'swarm/hard-parts/hard-g/cases.json')` from `swarm/judge`, which accepts the cases file. It writes into `prometheus/engine/out/`, so I did not run it. `run.py` does the same into `hard-g/out/`.
- The engine's own face cache (`prometheus/engine/cache/`, git-ignored) was written by `read()`.

Files: `swarm/hard-parts/hard-g/` (`make_parts.py`, `parts/*.step`, `cases.json` with 24 cases, `decisions.json`, `run.py`, `extra.py`, `summary.json`, `out/`, `log-*.txt`) and this report.
