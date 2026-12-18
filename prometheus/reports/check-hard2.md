# check-hard2: independent check of the hard2 report

Run from the worktree root `C:/Users/<user>/Documents/prometheus/.swarm/b2/hard`. Machine shared with other builders, so seconds are noisy. Rerunning wrote into `swarm/hard-parts/hard-g/out/` (the builder's own run folder) and the engine's git-ignored face cache; nothing else.

## The five worst, rerun with the report's commands
1. bayonet-ring dec-0 (`run.py --one bayonet-ring dec-0`): happens again. ok false, "fill: 3.272 mm3 of the block is unaccounted for", while all three notes say "The whole lump leaves this way". `guess` also fails again (2.622 mm3). The halves build passes (fill 1.93). Whose fault: mostly the engine, since its note claims a whole lump left and 3 mm3 is missing along a round wall; but the judge is a co-suspect. Its limit is a fraction of block volume and the passing halves build is already at 1.93 mm3, so the pass/fail line sits close to ordinary tessellation error on curved walls. I did not separate the two.
2. angled-bosses-odd free-caught-1: happens again. The decision comes back `made: false`, id null, "cavity cannot open with this decision. Move 1 bites part by 0.0265 mm." while a way was offered. Engine (offer and taking disagree).
3. lip-strip: confirmed with `extra.py lip-strip lip-strip-auto`. Without `step_mm` the fifth lifter is refused; with `step_mm: 2` it frees 1266 of 1387 mm3. Engine (step search).
4. bayonet only a sideways share offered: not re-run separately; the halves build rebuilt fine and a radial slider frees 109.34 mm3 whole in dec-0, so a better way exists. Consistent with the report. Engine.
5. four-hooks dec-1: four refusals with the useless note and id null, again. `extra.py hooks-cavity-first` makes all four lifters ("The whole lump leaves this way"), so the cause is order, not geometry; the note does not say so. `extra.py cap-lifter-stepmm cap-bore-pin-lifters-unnumbered`: lifter refused alone, made after a bore pin. Engine (note and behaviour).
Also confirmed #6: `extra.py lip-short-step` gives a 2.0 mm step freeing 1527.6 mm3, the same as the 33.0 mm auto step in `run.py --one lip-box dec-1`. Engine.

## STEP numbers (through `engine.read`, mesh volume, closed-edge test)
Every file is one solid with a closed mesh (0 bad edges). Bounding boxes in mm, volume mm3, faces:
angled-bosses 80x60x18.2, 16304, 25; bayonet-ring 44x44x25, 9909, 22; crossing-holes 60x40x30, 22296, 13; four-hooks 70x70x30, 25320, 31; groove-cap 40x40x24, 10369, 9; hooded-channel 60x40x30, 24604, 17; lip-box 70x45x30, 19106, 16; louvre-panel 100x60x10, 34318, 55; perfume-cap 46.8x38.2x45.6, 6589, 14; ribbed-box 90x60x35, 36299, 31; thread-bore 32x32x30, 12971, 21; window-housing 80x50x40, 33022, 21.
All are within 20 to 120 mm in their largest size and plausible as moulded housings and caps. Sizes match the one-line docstrings (90x60x35, 40 round x 24, 80x50x40, 70x45x30, 100x60x10, 44 round, 60x40x30 etc). Only the sizes and counts were checked against the descriptions; I did not inspect each feature (hook directions, blade angles, slot shapes) geometrically. Two caveats: louvre-panel is only 10 mm thick and hooded-channel's face count (17) is low for a "hinge housing"; both still read as parts.

## Whole set rerun
`python -B swarm/hard-parts/hard-g/run.py` took about 2 minutes: 158/160 pass. The two failures are bayonet-ring guess and bayonet-ring dec-0, so bayonet-ring is 11/13 over both pulls (report: 5/7 on the named pull, matches); the other eleven parts pass every build. Per-part build counts agree with the report's table. Slow builds at about 7.9 s again: all 8 guesses in the report (bayonet-odd, groove-cap-odd, perfume, perfume-odd, thread-bore, thread-bore-odd, window-housing-odd) plus perfume-cap dec-0 (7.94 s), as reported. I did not diff every number in the table, only verdicts, failures and slow cases.

## Steering by name
None found. Grep of `prometheus/engine/*.py` and `swarm/judge/*.py` finds none of the twelve part names. The harness `run.py` keys decisions.json by case name, but that is the test driver choosing data, not engine input; the engine receives only triangles, pull and decisions. Decisions use coordinates and directions.

## Not checked
Report items #7 to #9 (contract rule, notes), per-feature geometry, ways=False equality (builder's claim only), timings under a quiet machine, the judge's correctness.
