# Report: the owner's two cases, end to end through the tools (id `usecases`)

I played the agent on my own copy of the app (port 8773, its own `--home`), through `POST /tool/<name>` only, with no window open. After every build I copied the session folder and ran `swarm/judge/strict.py check <folder> <job.json>`. Every step is in `prometheus/demo/usecases/box/steps.md` and `.../endcap/steps.md`, with the engineer's sentence, the call, the seconds and the app's first sentence. Other builders were using this machine at the same time, so all timings are noisy.

## Case 1: the box with no draft on its walls (`examples/skew-sliders.step`, pull +Z)

**How far:** all the way, including both orders he might ask for. Every build passed the strict judge, and the final mold has 0 caught.

| Step | Call | s | Strict |
|---|---|---:|---|
| pull +Z | `set_pull` | 0.50 | pass, 2 caught (492.6 mm³) |
| four walls, straight out (faces 0, 2, 4, 6) | `add_slider` ×4 | 0.22, 0.21, 0.20, 0.64 | pass ×4. The front wall forms 2,785 of 2,810 mm² (its bosses stand in front of the rest) |
| two angled holes, their proved way | `free_lump way 1` ×2 | 0.60, 0.47 | pass, then 0 caught |
| walls first, then the top | `set_step cavity 1` | 0.12 | pass, 0 caught |
| top first, then the walls | 6 × `undo`, then `add_slider step 2` ×4 | undo 0.13-1.39; 0.25, 0.23, 0.24, then refused 0.71 | pass on the three plain walls. The front wall at step 2 was refused: "Move 1 bites slider-10 by 1.8643 mm" |
| nearest honest version: front wall first, then the top, then the other three walls together | `add_slider` (no step), `free_lump way 1` ×2 | 0.74, 0.66, 0.73 | pass, 0 caught |

Final order: front wall, both hole sliders, top (cavity, step 1), three walls (step 2), bottom (core). I replayed `session.json` in a fresh session. It gave the same pieces, steps and moves, and the strict judge passed.

## Case 2: the end cap with a collapsing core (`demo/usecases/endcap/`)

**The part** (`make_endcap.py`, Open CASCADE): a round cap, R20 × 30 mm, closed at the top and open at the bottom, with a bore of R16. A port window at 0° is 8 × 8 mm at z 12-20. Ten detent pockets sit at the open end, one per segment, every 36°: 1.5 mm deep, 5 mm wide, z 2-6. It reads back as one valid, closed solid. I left out the drawing's outside flutes and the ridges at 90° and 270°.

| Drawing step | Call | s | Strict |
|---|---|---:|---|
| 1 closed: pull +Z | `set_pull` | 0.70 | pass, 10 lumps, 577 mm³ |
| 2 side core out of the window at 0° | `free_lump caught-1 slider +X` | 0.34 | pass. Only a share was freed (259 of 291 mm³): the 0° pocket had been merged into the window's lump |
| 3 halves A and B open sideways, split on the plane through 90°/270° | `add_slider` on face 0, ±X, `cut` x=0, `step 1` ×2 | 0.33, 0.99 | pass ×2 |
| 4 centre pin out down the axis | `add_core_pin at [0,0,10], 12 mm, -Z, step 2` | 0.29 | pass |
| 5 five narrow segments collapse in and withdraw | `free_lump lifter, inward, step 3`: **refused** (0.60 s): "The part or remaining steel blocks the step or the following pull." | | |
| stand-in (my choice, not his): the rest of the core leaves with the pin | `set_step core 2` | 0.15 | pass |
| 5 again: narrow set, lumps at 0°, 72°, 144°, 216°, 288° | `free_lump lifter step 3` ×5 | 0.37-0.44 | pass ×5 |
| 6 wide set, lumps at 36°, 108°, ... | `free_lump lifter step 4` ×5 | 0.32-0.45 | pass ×5, 0 caught |
| the drawing's real order: the support ring holds until both sets are out | `set_step core 5`: **refused** (0.15 s): "With core at step 5, lifter-1 cannot leave in step 3. Move 1 bites core by 0.9596 mm." | | |

**Where the tools stop following him: step 5.** His segments are wedges of the core. The tools can make a lifter only from *caught* steel, so each "segment" here is just the 32 mm³ of steel in its pocket, and the core body has to leave first. The order he drew, with the support ring holding the cap while the segments collapse, cannot be expressed. The session replays identically, and the strict judge passes on the replay.

## Frictions, worst first

1. **A core segment cannot be asked for.** What happened: there is no tool for "this wedge of the core, between these two planes, steps inward and then withdraws". A lifter comes only from a caught lump, so the faithful order is refused and the stand-in gives pocket-sized lifters. What he would expect: ten wedge segments around the pin. Smallest fix: let a lifter be chosen on faces, the way `add_slider` already is (faces, `cut` planes, inward direction, `step`), with its steel carved from the core.
2. **A recorded piece cannot be given a step.** What happened: `set_step` takes only the cavity or the core ("Only the cavity and core can be reordered here. Add the side piece with its step."). To try "top first" I undid 6 decisions and added them again. His sliders changed name from slider-1…6 to slider-7…12, and his decisions from d2…d7 to d15…d20. What he would expect: "walls at step 2" to be one sentence. Smallest fix: `set_step` accepts any piece name and records an order decision, as it does for the halves.
3. **Refusals do not say what is in the way, or what to do.** What happened: the lifter refusal says only "The part or remaining steel blocks the step or the following pull." It never names the core, although the `set_step` refusal does. The top-first refusal starts in lower case ("cavity cannot open…") and names slider-10, which was never made. What he would expect: the blocking piece named, plus a way forward. Smallest fix: the same note as `set_step` gives, naming the body and the step (and for a piece that was not made, "the front-wall slider you just asked for"), plus a `do`.
4. **The order cannot be read without the window.** What happened: "In what order does it open?" → `view` answered "The window is not connected." The `set_step` answer, "The cavity now opens at step 1, before core.", leaves out the six sliders that leave before it. What he would expect: one spoken line giving the whole order. Smallest fix: every build answer carries an `order` line, e.g. "Opens: front wall and both holes; then the top; then three walls together; then the bottom."
5. **Direction words lose a sign.** What happened: "+X 36°" was used for both (0.81, -0.59, 0) and (0.81, 0.59, 0), and "+X 20°" for (0.94, -0.34, 0). He cannot tell the two 144°/216° segments apart. What he would expect: words that pick out one direction. Smallest fix: "+X 36° toward -Y".
6. **`free_lump` sentences are hard to read aloud.** What happened: the answer opens with a parenthesis, "(Slider from caught-1 going +X 20°, recorded as d6.)". A share is said twice, in mixed units: "frees only 258.9 of 290.6 mm³ … Only a share can leave this way: 259 of 291 mm3". Smallest fix: lead with the outcome, as `add_slider` does; drop the repeated engine note; use one unit.
7. **Lumps merge, and names change under him.** What happened: the window plug and the 0° pocket (not touching in the part) came out as one lump, caught-1. After the side core, the pocket left behind was renamed caught-11. Smallest fix: keep the leftover share's name, and split lumps that touch only along a sheet.
8. **The app chose things he did not.** These were never asked for:
   - the lifter step of 1.71 mm;
   - slider-4 forming the boss faces 7, 8, 38 and 39 (reported, but never asked);
   - lifters saying `leaves_with: core` when the core left at step 2;
   - the cap top staying with the cavity, because halves A and B cannot wrap over the top (a sideways slider on the top face runs parallel to it).

   The `faces` hint lists face 19 (the box's inside floor) among the "outer walls, top, bottom". The box's vertical corner rounds (faces 1, 3, 5…) are in no wall slider, so they stay with the cavity, which raises the draft question again. My own choices are listed under "What I did not check".
9. **"The side core travels with half A" cannot be said.** There is no "rides on" link between pieces. I left the side core unnumbered, so it leaves first.
10. **Small things.** A refused call shows an id (d6) that the next decision then reuses. "67 mm3 … stays with the cavity or the core" does not say which.

Speed was never the problem. Every build answered in 0.12-1.39 s; the strict judge itself takes 2.2-4.4 s a check.

**Suspect, not proven:** the `at` points of the pocket lumps are not inside them. Caught-2's `at` is r 16.0, z 9.7, but the pocket is at z 2-6. The lumps' meshes also reach z 0-27 along the bore, though their volumes are right (31.9 mm³) and the judge passes. I freed lumps by name only, so I did not check whether a decision given by `at` (contract: "nearest within 2 mm") would still find them.

## What I did not check

- The window, pictures, clicks (`clicked`, `"face"` and `"view"` directions), `guess` and `keep`. I did not open the window (no browser), and I used no MCP door.
- The owner's real Inhale/Exhale end cap. It is not on this machine, so mine is an approximation without flutes.
- Choices that were mine, not his:
  - the pin's 12 mm diameter;
  - which set is narrow (I put the narrow ones at 0°, 72°, …);
  - the halves' split plane x = 0, taken from note 4 of the drawing;
  - in the box, which order the hole sliders take;
  - leaving the corner rounds out of the wall sliders.
- Steps not judged: undos, and the calls that only read (`faces`, `caught`, `decisions`).
- Memory over long sessions.
