# free-f1: read the directions off the faces, then split what cannot leave whole

**The idea.** A caught lump can only start to move in directions that push into none of the part faces it touches, so the candidate directions come straight from those faces' normals and their cross products (any angle, no rays, no grid of trial angles). Each candidate costs one whole-solid sweep, built as a few big sheets instead of one prism per triangle. A lump that cannot leave whole is split by taking away the steel that would hit something, and each piece is tried again. Finished from the files the first free-f1 left; no restart.

## Scoreboards (final code, repeat builds)

```
PASS  lid                  0.62 s  | lid: {'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0 overlap 0.0 bite 0.0
PASS  spout                0.83 s  | spout: {'slider': 1, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0016 overlap 0.0 bite 0.0016
PASS  skew                 1.08 s  | skew: {'slider': 2, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0016 overlap 0.0 bite 0.0011
PASS  ring                 0.97 s  | ring: {'cavity': 1, 'core': 1, 'lifter': 6} caught 0 (0.0 mm3) fill 0.0001 overlap 0.0 bite 0.0
PASS  lid-turned           0.58 s  | lid: {'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0286 overlap 0.0 bite 0.0
PASS  spout-turned         0.99 s  | spout: {'slider': 1, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0166 overlap 0.0 bite 0.0017
PASS  skew-turned          1.18 s  | skew: {'slider': 2, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.017 overlap 0.0 bite 0.0012
PASS  ring-turned          0.91 s  | ring: {'cavity': 1, 'core': 1, 'lifter': 6} caught 0 (0.0 mm3) fill 0.012 overlap 0.0 bite 0.0
PASS  pair                 0.94 s  | lid: {'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0 overlap 0.0 bite 0.0  | ring: {'cavity': 1, 'core': 1, 'lifter': 6} caught 0 (0.0 mm3) fill 0.0002 overlap 0.0 bite 0.0

9/9 cases pass | total still caught 0.0 mm3 | total time 8.1 s
```

Hard parts (`swarm/hard-parts/hard-f/run_engine.py`):

```
PASS  hole-15                  0.59 s
        tray   pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 156.116)  -> right
PASS  hole-45-turned           1.16 s
        tray   pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 213.258)  -> right
PASS  lip-cup                  1.90 s
        cup    pieces {'cavity': 1, 'core': 1, 'lifter': 4}  caught 0.0 mm3  (answer 0, two halves 16587.609)  -> right
PASS  groove-post              0.74 s
        post   pieces {'slider': 2, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 961.327)  -> right
PASS  snap-hook                0.55 s
        tray   pieces {'cavity': 1, 'core': 1, 'lifter': 1}  caught 0.0 mm3  (answer 0, two halves 320)  -> right
PASS  closed-pocket            0.61 s
        cube   pieces {'cavity': 1, 'core': 1}  caught 1000.0 mm3  (answer 1000.0, two halves 1000.0)  -> right
PASS  tilt-hole-square         0.86 s
        plate  pieces {'pin': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 12.703)  -> right
PASS  tilt-hole-along          0.54 s
        plate  pieces {'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 0)  -> right
PASS  t-slot                   0.57 s
        block  pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 2000)  -> right
PASS  blind-compound-turned    0.66 s
        block  pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 703.717)  -> right
PASS  thin-rib                 0.65 s
        plate  pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 0.038)  -> right
PASS  three-parts              0.80 s
        tray   pieces {'cavity': 1, 'core': 1, 'lifter': 1}  caught 0.0 mm3  (answer 0, two halves 320)  -> right
        post   pieces {'slider': 2, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 961.327)  -> right
        plate  pieces {'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 0)  -> right

12/12 cases pass the judge | 14/14 parts match the answer | caught 1000.0 mm3 | 9.6 s
```

**First build of a new part (empty cache):** official 1.96 to 2.60 s a case (20.5 s in total), hard set 1.86 to 3.17 s (24.6 s). The cache holds only the triangles of each STEP file, keyed by the file's content. It holds no results; every build works the mold out again. What it saves is loading Open CASCADE, 1.2 of the roughly 1.4 extra seconds. The owner's parts are new, so the honest figure is 2 to 3 s, not 1.

## What I changed, all general rules

- **Leftovers get a straight try.** What remained of a split lump was never tested for a plain straight move. Fixes groove-post (two sliders).
- **Spread of directions.** When the best directions all fail, the open directions furthest from them are tried. Fixes tilt-hole-square (the sliver slides along the bore).
- **Stepped share** (`stepped_share`): the biggest share of a lump that can step and then leave along the pull, found by taking away, then swept again. The rest is re-tried with the room it leaves. Fixes lip-cup: four lifters after the cavity takes the centre.
- Sliders moving exactly the same way join into one piece when the steel between can go along. A side piece nearer the pull than the parting plane is named `pin`.
- Every caught lump has a note: closed in on every side / blocked in every direction, with the least blocked one and the area / can start along (x, y, z) but runs into the part / not worked out in time.
- Faces within 1e-6 rad of parallel to a motion count as parallel (moves a surface under 0.001 mm). Turned parts otherwise grew skins of zero thickness on the core.
- An 8 second budget a part. Lumps not reached are listed as caught and the note says they may not be.
- Scratch scripts are in `scratch/`.

## What does not work

- **Pulls nobody designed for.** I built six parts with five arbitrary pulls each, judged by the real judge: 27 of 30 pass. Three fail by a hair, bites of 0.022 to 0.033 mm against the 0.02 limit (ring-turned and skew-turned pulled sideways: the core bites the part, a slider bites the cavity). Not caused by my changes (same with joining and the 1e-6 rule off). The halves are clean in memory before sliders are cut. With the judge's own slow sweep in place of the sheet sweep the one case I tried passes. Cause not found. **This is the biggest problem.**
- **Time on those pulls.** Where most of a part is undercut the build runs to the budget (9 to 10 s) and leaves lumps "not worked out". Two skew-turned builds took 45 and 53 s: the budget does not cover every stage.
- **Stricter judge (`strict.py`): 17 of 21 results pass.** The four failures are turned parts (spout-turned, skew-turned, hole-45-turned, blind-compound-turned), all on check F for bodies at rest, with overlaps of 0.000 to 0.010 mm3. I examined two: at the point it objects to, a 0.002 mm cube shares nothing with the second body. Two flush bodies rounded to STL precision overlap in a film a millionth of a mm thick, and F measures the middle of that film's degenerate triangles. I believe F misreads these, but it is my films that trigger it. No opening check failed under strict. The engine's own tests use the thickness measure with a 0.008 mm limit, so a path through a wall thinner than that would get past the engine.
- `strict.py` needs `make_parts.py`, which is not in this copy. I ran it with a stand-in (`scratch/shim/`) that uses my own mesher, so check C is not independent.

## Not checked

Parts with more than a few thousand faces. Whether the lifters' steps are practical. Files with many solids. The windows showing these results.

## Next

Find the 0.02 to 0.03 mm bite (compare the sheet sweep with the exact one on the failing slider), then verify every final piece before writing and demote to caught on a bite. Make the budget cover every stage. Keep Open CASCADE loaded in a server so a first build costs what a repeat does.

**For the owner to decide:** is 8 s the right cut-off, and should lumps cut off by time look different from truly caught ones in the window?
