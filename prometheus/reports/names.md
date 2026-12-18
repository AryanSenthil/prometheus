# names: part names from the STEP file, and a demo assembly

## What changed
- `prometheus/engine/cad.py`: new `names(step, shapes)`. Reads the file again through Open CASCADE's XCAF reader (`STEPCAFControl_Reader`, name mode on), walks the assembly tree, and gives each solid the component's own name ("M4Holder:1" in Fusion's style), else the product's name, else a sub-shape name. Solids are matched to the ones `solids_in` already returned by volume and centre, so the order and triangles are not touched. Any failure gives all `None`.
- `read` in `engine/__init__.py`: every entry now has `"name"`. Cache key is `faces-v2-` (old v1 files are never served) and names are stored in the .npz.
- Names that are only a translator's placeholder count as `None`: empty, only digits, "COMPOUND"/"SOLID"/"SHELL"/"NONE"/"UNNAMED" (any case), or starting "Open CASCADE STEP translator" or "=>[". This is a rule about junk labels, not about geometry. Consequence: every STEP file in this repo (all written by Open CASCADE) gives `None`; only files with real names give names.
- `prometheus/demo/make_assembly.py` builds `assembly.step` (9 solids, one file, Fusion-style product + "Name:1" component names) and `assembly.json`.

## Results
- Triangles: `read` on all 20 files in `examples/`, `swarm/parts/`, `swarm/hard-parts/hard-f/parts/`: same solid count, arrays identical (`np.array_equal`) to the pre-change read, `name` present on every entry. (Script: `engine/scratch/after.py`.)
- Names: a test file written with names (scratch/t.step) reads back `['M4Holder:1', 'Gasket:1']`. The demo assembly reads back its nine names in order. Not tested on a real Fusion export (none on this machine).
- Judge: `strict.py run prometheus/engine` 9/9 pass, 15348.6 mm3 caught (same as the baseline).
- Demo assembly: all 9 built with `engine.build` from `assembly.json` pulls (via the job-file route) and `strict.py check` says ok for every part. Bounding boxes are at least 5 mm apart (pitch 190 mm, 3 by 3 grid, bases on z = 0).
- Time, cold read of a new file (solids + mesh + faces, as before / names added on top, ms): examples 100-120 / +60-80; small hard parts 13-20 / +6-16; three-parts 58 / +30. So names add about 70 percent to the cold read of a new file, 0.01-0.08 s. Whole `read` cold with disk write: 0.03-0.26 s. Repeat read: under 1 ms (unchanged). Cold read of the 9-part assembly: 1.7 s (includes starting a spare worker); repeat 1 ms.

## Demo assembly (`assembly.json`; parts are only moved, never turned, so each keeps its source pull)
Solid 0 `Lid:1` pull [0, .7071, .7071]; 1 `Spout:1` Z; 2 `SkewBody:1` Z; 3 `HookRing:1` Z; 4 `LipCup:1` Z; 5 `GroovePost:1` Z; 6 `MountBlock:1` Z (from hole-15); 7 `SnapHook:1` Z; 8 `RibPlate:1` Z. Each entry also has its `source` file. Caught lumps with those pulls: Lid 0, LipCup 16582 mm3 (big, a real undercut), HookRing six of 630, others small.

## Not working / not checked
- Real Fusion file not tried; Fusion may also nest sub-assemblies or put body names only on the solid, and I only tested one level plus the sub-shape fallback (which was not exercised).
- Two solids with identical volume and centre are matched in file order; if a file is odd enough that counts differ, all names are `None`.
- I did not run `strict.py` on the demo via the app, only on engine output. LF line endings kept in the two edited files.
