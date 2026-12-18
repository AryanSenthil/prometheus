# Brief: hard test parts, and breaking the judge

Your folder: `swarm/hard-parts/<your-id>/`.

Two jobs.

**1. New test parts with known answers.** Build STEP files with Open CASCADE through the `OCP` Python package (see `swarm/judge/make_cases.py` for reading, moving and writing shapes). Simple shapes made on purpose, where you can say in advance what the tooling must be. Aim for about ten, such as:

- a box with a round hole through one wall at 15 degrees to the wall (one slider at that angle);
- the same hole at 45 degrees;
- a cup with a lip around the inside of its rim (cannot leave in one piece: needs split or stepped pieces);
- a groove all the way around a post (two sliders, one from each side);
- a snap hook inside a wall (a lifter);
- a closed pocket with no way out (must stay caught, and an engine that frees it is wrong);
- a part that needs nothing at one pull and a slider at another;
- a file with three parts, each with its own pull;
- a thin, tall rib and a very small hole, to test dust handling.

Write them to your folder with a `cases.json` in the same format as `swarm/parts/cases.json`, and for each case an `answer` saying how many pieces of each kind a correct engine must produce and how much must stay caught. Check your parts are valid closed solids. Run `swarm/engines/reference/` on them through the judge code to confirm they load.

**2. Try to break the judge.** Take a result folder from the reference engine and tamper with it by hand: hide a caught lump, relabel one as a slider, shrink a piece, make two pieces overlap slightly, move a piece through another, give a piece a move that only works because the judge sweeps something wrongly. Find a cheat that passes. Report every cheat you tried and whether the judge caught it. A cheat that gets through is the most valuable thing you can deliver. Do not edit the judge: describe the fix.
