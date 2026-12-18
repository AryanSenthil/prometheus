# Solids A1

All 21 builds finished under three seconds in the final run. Official cases averaged 2.08 s (slowest 2.82 s). Hard cases averaged 1.54 s (slowest 1.72 s). The only caught steel is the sealed 1,000 mm3 pocket.

A plane through a trapped lump gives two candidates for opposed sliders. Both groove posts clear this way. In the cup, parallel cuts let four inserts step inward and leave through the mouth after the center clears with the cavity. The post and cup also cleared after a further 37-degree rotation of each part and its pull. The skew parts use two connected sliders that withdraw in sequence through their crossing channels.

Grouping adjacent triangles into swept prisms and testing whole-piece exits before computing partial ones cut build time. The planner tries a finite set of planes, directions and strokes, so it can miss a release on an unfamiliar part.

Strict mesh checks passed on spout, skew, lip-cup, groove-post, closed-pocket and three-parts. All six runs with the job file exited with a missing `make_parts` import, leaving the independent STEP comparison unverified. Restoring that dependency is the next check. The hard runner read the original inputs and wrote its results under `hard-out/solids-a1` in the engine folder.

<details>
<summary>Official scoreboard</summary>

```text
PASS  lid                  1.50 s  | lid: {'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.025 overlap 0.0 bite 0.0
PASS  spout                2.40 s  | spout: {'slider': 1, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0002 overlap 0.0 bite 0.0037
PASS  skew                 2.26 s  | skew: {'slider': 2, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0021 overlap 0.0 bite 0.0023
PASS  ring                 1.92 s  | ring: {'cavity': 1, 'core': 1, 'lifter': 6} caught 0 (0.0 mm3) fill 0.0001 overlap 0.0 bite 0.0
PASS  lid-turned           1.31 s  | lid: {'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0384 overlap 0.0 bite 0.0
PASS  spout-turned         2.82 s  | spout: {'slider': 1, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0188 overlap 0.0 bite 0.0039
PASS  skew-turned          2.39 s  | skew: {'slider': 2, 'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.0315 overlap 0.0 bite 0.0023
PASS  ring-turned          2.12 s  | ring: {'cavity': 1, 'core': 1, 'lifter': 6} caught 0 (0.0 mm3) fill 0.0029 overlap 0.0 bite 0.0
PASS  pair                 2.02 s  | lid: {'cavity': 1, 'core': 1} caught 0 (0.0 mm3) fill 0.025 overlap 0.0 bite 0.0  | ring: {'cavity': 1, 'core': 1, 'lifter': 6} caught 0 (0.0 mm3) fill 0.0 overlap 0.0 bite 0.0

9/9 cases pass | total still caught 0.0 mm3 | total time 18.7 s
```

</details>

<details>
<summary>Hard scoreboard</summary>

```text
PASS  hole-15                  1.65 s
        tray   pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 156.116)  -> right
PASS  hole-45-turned           1.70 s
        tray   pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 213.258)  -> right
PASS  lip-cup                  1.51 s
        cup    pieces {'cavity': 1, 'core': 1, 'lifter': 4}  caught 0.0 mm3  (answer 0, two halves 16587.609)  -> right
PASS  groove-post              1.65 s
        post   pieces {'slider': 2, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 961.327)  -> right
PASS  snap-hook                1.39 s
        tray   pieces {'cavity': 1, 'core': 1, 'lifter': 1}  caught 0.0 mm3  (answer 0, two halves 320)  -> right
PASS  closed-pocket            1.39 s
        cube   pieces {'cavity': 1, 'core': 1}  caught 1000.0 mm3  (answer 1000.0, two halves 1000.0)  -> right
PASS  tilt-hole-square         1.72 s
        plate  pieces {'slider': 2, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 12.703)  -> right
PASS  tilt-hole-along          1.37 s
        plate  pieces {'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 0)  -> right
PASS  t-slot                   1.56 s
        block  pieces {'cavity': 1, 'core': 1, 'lifter': 2}  caught 0.0 mm3  (answer 0, two halves 2000)  -> right
PASS  blind-compound-turned    1.42 s
        block  pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 703.717)  -> right
PASS  thin-rib                 1.66 s
        plate  pieces {'slider': 1, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 0.038)  -> right
PASS  three-parts              1.41 s
        tray   pieces {'cavity': 1, 'core': 1, 'lifter': 1}  caught 0.0 mm3  (answer 0, two halves 320)  -> right
        post   pieces {'slider': 2, 'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 961.327)  -> right
        plate  pieces {'cavity': 1, 'core': 1}  caught 0.0 mm3  (answer 0, two halves 0)  -> right

12/12 cases pass the judge | 14/14 parts match the answer | caught 1000.0 mm3 | 18.4 s
```

</details>
