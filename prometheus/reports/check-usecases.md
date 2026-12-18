# Check of the `usecases` job

Checked on my own copy of the app (port 8773, fresh `--home` chk/home, stopped when I finished). Doors used: `POST /tool/<name>` only. Other builders share this machine, so every timing here is noisy.

## Replay and judge

- box `session.json`: `open_file` replayed 20 decisions (8 in force), 1 part built, 3.1 s. `strict.py check` on the result folder: ok, caught 0, pieces 6 sliders + cavity + core, fill 0.005 mm3, bite 0.001 mm.
- endcap `session.json`: replayed 16 decisions (all in force), 4.3 s. Strict: ok, caught 0, pieces 4 sliders + 10 lifters + cavity + core, 26 moves checked.
- I wrote the job.json files myself (the builder's were not kept); they name the STEP file, solid 0 and pull +Z.
- Both session.json files point at absolute paths inside the builder's working folder (examples/skew-sliders.step, demo/usecases/endcap/endcap.step). They replay here only because those paths exist; a copy moved elsewhere would not open.

## Frictions reproduced

1. No tool for a core segment: real. The tool list has set_pull, free_lump (caught steel only), add_slider (faces), add_core_pin (round pin), add_pin, guess, keep; nothing cuts a wedge from the core.
2. `set_step` takes only cavity or core: real. `set_step slider-1` answers "Only the cavity and core can be reordered here. Add the side piece with its step." The renaming on undo and re-add is by design of undo, not rechecked.
3. Refusals do not say what blocks: real. `free_lump caught-2 step 3` with the pin at step 2 and the core unnumbered answered only "The part or remaining steel blocks the step or the following pull. Nothing changed." with no `do`. (That one took 5.6 s here, not the 0.6 s reported, probably because of load.) The box refusal is also real: with the cavity at step 1 and three walls at step 2, the front wall at step 2 gave "cavity cannot open with this decision. Move 1 bites slider-4 by 1.8643 mm." It starts in lower case and names slider-4, a piece that was not made (the builder saw slider-10 because the names had moved on).
4. Order cannot be read without the window: real. `view` answered "The window is not connected." and `set_step cavity 3` answered only "The cavity now opens at step 3, before core."
5. Direction words lose a sign: real. caught-8 (0.809, -0.588, 0) and caught-9 (0.809, 0.588, 0) are both "+X 36°"; caught-2 and caught-3 are both "-X 36°".
6. `free_lump` answers open with a parenthesis: real ("(Lifter from caught-2 going -X 36°, recorded as d3.) Made lifter-1 ...").
7. Refused call shows an id the next decision reuses: real. The refused free_lump showed d3, and the next successful lifter was recorded as d3.
8. Suspected pocket `at` points outside the pockets: now confirmed in the caught list. caught-2 `at` is (10.85, 11.75, 9.67): radius 16.0 and 47 degrees, z 9.7. Its pocket is at 36 degrees (about 27 to 45), z 2 to 6. So the point is outside the lump in angle and in height.
9. Slider-4 took faces 7, 8, 38, 39 as well as the asked face 6: real (`forms [6,7,8,38,39]` in the box mold.json; the answer said so, but nobody asked).
10. The faces hint lists 19, 40 and 42 with the walls (0, 2, 4, 6): the listing is real; I did not check that 19 is the inside floor.
11. The timings 0.12-1.39 s: the same order of size here (0.07-2.1 s), but noisy.

Not reproduced: the "undone by d14" detail in decisions, and the merging of the window plug with the 0 degree pocket, only that caught-1 is 290.6 mm3 and frees 180.2 of it (consistent with the report, not proven to be a pocket).

## End cap against the drawing

Partly matches. I read the drawing and make_endcap.py.

- Matches: a round cap with a closed top, a bore, a window at 0 degrees for the side core, ten detent pockets at the open end (one per segment, every 36 degrees), a centre pin out downwards, narrow set then wide set of five, a split plane x = 0 for halves A and B. The step order 1 to 4 and 6 follows the drawing in the saved mold: side core (unnumbered, leaves first), halves at step 1, pin at step 2, lifters at 3 and 4.
- Differs: the outer flutes and ridges at 90 and 270 degrees are not modelled, so the outside is a plain cylinder. That means halves A and B are not needed by this part; they are recorded but nothing forces them. So step 3 is not really tested. The segments are only the 32 mm3 of steel in each pocket, not wedges of core, and the core leaves with the pin at step 2, whereas the drawing keeps the support ring and core until both segment sets are out. The drawing's halves wrap over the top; here the cavity keeps the top. The builder says all of this, except that the halves are not forced.
- Volume check: part 15,403 mm3 is consistent with R20 x 30, bore R16, a window and ten pockets.

## Did the app choose something the engineer should have chosen?

Yes, in four places the builder reports and one it only half reports:

- lifter step length (1.71 mm, the engine's own);
- slider-4 forming faces 7, 8, 38, 39 beyond face 6;
- the "leaves_with core" of every lifter;
- unnumbered pieces leave before the cavity and core, by default;
- `way 1` is the engine's listing, but the engineer picked it ("the proved way"), so that one is his.

The builder's own choices are marked as such (pin 12 mm, which set is narrow, front wall first after the top-first refusal, hole slider order, corner rounds left out). The top-first request was changed to front wall first by the builder, and the builder says so.

## One thing of mine

My first command used `app.py --help`, which has no help flag and started a second app on port 8765 (the owner's port). I did not call it. I stopped it by its process id within about two minutes; the owner's own app on 8765 was untouched and still listening.

## Verdict

holds for the main claims (both sessions replay and pass the strict judge; the frictions are real; the end cap follows the drawing as far as step 4 and 6 with honest stand-ins). Weaker than the report says: the end cap's halves are decorative, and the session files are not portable.

## Not checked

- The window, pictures, clicks, guess, keep, the MCP door, and the owner's real end cap.
- Every call's timing at the builder's load; the builder's strict result at each step (I judged only the final state of each case).
- Whether freeing a lump by `at` finds the pocket lumps (free_lump takes a name only, so not testable).
- The faces 19 claim and the "undone by d14" detail.
