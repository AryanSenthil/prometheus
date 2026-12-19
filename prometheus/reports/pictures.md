# Headless part pictures

## Scope

Pick 2 of the build plan calls for headless pictures with the same numbers in
every view. `prometheus.engine.quick.pictures.draw` writes four PNGs by default
and returns their paths and a legend in the supplied lump order. The legend
keeps the quick mold's lump name, feature words, volume and proposed action.
Angled actions keep their signed direction components. The renderer uses the
staged SVG's pull-relative camera, gutter balloons and arrows as a starting
point, then fills projected scanline spans and tests depth in NumPy. It
encodes PNGs with the standard library.

The red circles mark draft caught-steel anchors supplied by the quick mold.
A black arrow shows a proposed move, with a dot or cross for directions
toward or away from the viewer. The fourth view looks straight across the
pull. Each image names its view. The rasterizer and legend are exercised
through the public drawing call. Integration with a tool or window is
outside this job.

## Samples and offline check

The outputs below use the exact engine's tessellation for the part and the
staged quick mold's pull and lumps. Each folder has `pull-iso.png`,
`opposite-iso.png`, `parting.png` and `across-pull.png`.

- Standard housing. [housing](pictures/housing/)
- Large housing. [housing-big](pictures/housing-big/)
- Drafted housing. [housing-drafted](pictures/housing-drafted/)

Run the independent housing check from the repository folder with the
project's Python. The fixture at `prometheus/tests/fixtures/pictures-housing.npz`
stores the mesh and draft from the staged synthetic `housing.step`. The
check uses no STEP reader, native window or server.

```powershell
python -B -m prometheus.tests.checks_quick_pictures
```

The check validates the PNG signature, IHDR, chunk CRCs and decodes the RGB
rows. It compares the legend to the lumps, checks the rasterized balloon
outlines and caught-marker color, and measures the full draw against a
3 s ceiling. It checks all circle extents and measures every segment's
clearance from other balloons. Leader crossing counts use proper
intersections, excluding coincident endpoints.

To reproduce a STEP run with the coordinator's staged files, pass
`--step incoming/parts/housing-big.step` or
`--step incoming/parts/housing-drafted.step`. Add `--mesh quick` to use the
staged quick mold's triangles as well as its lumps, or `--out <directory>`
to retain the images. The check also accepts a staged tilted STEP file.

## Timings and balloon geometry

Measured with the specified Python 3.12.10 and NumPy 2.5.5 on the build
computer. Each table row uses five fresh Python processes with one draw per
process, default settings and four 900 × 648 PNGs. The timer includes writing
the four files and excludes imports, generating or loading the mesh and
lumps, and validating the files. The main housing used the committed
fixture for all timed exact-mesh runs. The other inputs were generated in
each process before timing.

| Part mesh | Triangles | Balloons per view | Median draw | Worst draw | Closest centers | Leaders through balloons | Leader crossings |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Housing exact | 18,924 | 11 | 0.796 s | 0.804 s | 39 px | 0 | 0 |
| Big housing exact | 34,980 | 11 | 1.166 s | 1.256 s | 39 px | 0 | 0 |
| Drafted housing exact | 45,020 | 17 | 1.142 s | 1.447 s | 39 px | 0 | 0 |
| Housing quick | 11,333 | 11 | 0.801 s | 0.842 s | 39 px | 0 | 0 |
| Big housing quick | 17,618 | 11 | 0.747 s | 0.758 s | 39 px | 0 | 0 |
| Drafted housing quick | 14,538 | 17 | 0.949 s | 1.127 s | 39 px | 0 | 0 |

All circles were inside their frames, with zero overlaps in all four views
of each run. The drafted housing's count comes from the staged quick mold
on that file. I visually inspected the standard housing's four views and
one isometric from each of the other housings.

Across the 30 fresh benchmark processes the drawing module import took
0.029–0.053 s after the check's standard-library imports. The module
loads NumPy when `draw` is called. The timed draw runs already had NumPy
loaded to prepare the array input.

All 21 staged tilted STEP files passed the same PNG, legend and geometry
checks with their quick-mold meshes, once each in a single Python process.
The 84 views contained 204 balloons, all in frame, with at least 29 px
between centers where a view had multiple balloons. There were zero
overlaps, leader crossings and leaders through balloons. The slowest set
took 0.677 s. A separate 240 px draw with an empty lump list returned the
two requested views in order, an empty legend and no stdout. A depth
buffer smoke check on two stacked triangles verified the nearer triangle
won, including pixels on its horizontal edge.

```powershell
Get-ChildItem incoming/tilted -Filter '*.step' | ForEach-Object {
    python -B -m prometheus.tests.checks_quick_pictures --step $_.FullName --mesh quick
}
```

## Existing self-check

The user directed this job to run offline. The 12 server-free cases were
selected in `run.py` with `--only`, including the strict judges in full mode.
Full offline passed 12/12 in 118.8 s, including 9/9 official and 12/12 hard
cases in each of the halves and guess runs. Quick offline passed 12/12 in
71.4 s on the rerun. The first quick offline run was 11/12 in 83.7 s
because the odd-pull `engine-ways-deferred` check reported `partial`.
That check passed on the rerun and in full mode. The renderer has no caller
in these checks. The 20 server-dependent checks were untested.

```powershell
$offline = 'window-ids,window-files,window-scripts,safety-request-paths,engine-official-halves,engine-official-guess,engine-hard-halves,engine-hard-guess,engine-wall-sliders,engine-cavity-step,engine-names,engine-ways-deferred'
python -B prometheus/tests/run.py quick --port 8782 --only $offline
python -B prometheus/tests/run.py full --port 8782 --only $offline
```

## Delivery

The linked worktree's Git metadata lies outside the writable sandbox.
`git add` failed creating its `index.lock`, so the real branch tip remains
at `d843d57`. The working files are in this worktree. The incremental Git
bundle at `incoming/pictures.bundle` carries the commits based on
`d843d57` as `refs/heads/build/pictures`. The bundle is in the excluded
staging folder. No customer part, native window or live tool call was
checked.
