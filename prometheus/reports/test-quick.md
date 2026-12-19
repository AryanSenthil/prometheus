# Round 4 quick-mold tests

Tester `quick`, branch `build/t-quick-sol`, base `6cadee6`. The coordinator commits the worktree changes. This test pass uses the project Python with `-B` and runs offline.

## Read

Read the round briefs in order (`COMMON.md`, `ROUND4.md`, `CONTRACT.md`), followed by `prometheus/reports/next-build.md`, `quick-engine.md`, `mesh.md`, `pictures.md`, and `check-pictures.md`. Read all seven engine files at `6cadee6`.

| Source | Lines | Role |
| --- | ---: | --- |
| `prometheus/engine/quick/__init__.py` | 19 | Public entry points |
| `prometheus/engine/quick/mold.py` | 840 | STEP routing, grids, pull ranking, caught voxels, actions and metadata |
| `prometheus/engine/quick/stepmesh.py` | 301 | Fast B-rep parser and analytic tessellation |
| `prometheus/engine/quick/lumpmesh.py` | 399 | Contact repair, surface checks, and exported STL writer |
| `prometheus/engine/quick/meshes.py` | 89 | Earlier voxel and box writer, still importable |
| `prometheus/engine/quick/card.py` | 142 | Draft text, dimensions, and numbering |
| `prometheus/engine/quick/pictures.py` | 427 | Projection, depth buffer, annotations, and PNGs |

## Failure modes listed

1. **Tested**. `r4-quick-step-fast` verifies the fast housing path and cache, including curved patches. `r4-quick-step-padding` guards against a stall before the DATA section. `r4-quick-step-fallback` verifies actual fallback calls for a B-spline loft, a cone part and a torus part. `r4-quick-sphere` checks spherical area. `r4-quick-step-solid` opens both solids of a Unicode-named copy of the assembly and rejects invalid indices and a missing path.
2. **Tested**. `r4-quick-scales` covers a 0.1 mm cube, 100 × 1 × 1 and 2,000 × 1 × 1 mm stock, and a 2,000 × 1,000 × 600 mm box. Each has zero catches at +Z, and the description's volume agrees within 3% with the known volume.
3. **Tested**. `r4-quick-grid-budget` checks the 0.13 mm floor, the pitch on either side of the 90 mm resolution threshold, bit transitions at 64 and 128 cells, and queries below and above the logical extent. `r4-quick-scales` also covers the fine grid at the large span.
4. **Tested**. `r4-quick-grid-budget` calls the specified and ranked paths with budgets of 0, 0.001 and 1e9 s. It holds fixed-pull geometry and accounting stable while allowing the action search to stop early. `r4-quick-timing` verifies that the reported total includes the description.
5. **Tested**. `r4-quick-triangles` covers `faces=None`, an empty list and an empty NumPy array, a valid face list with triangle indices, no triangles, NaN and infinity, an all-collinear input, and a valid mesh with a distant zero-area triangle. See the generic-name wording discrepancy under **For the owner**.
6. **Tested**. `r4-quick-grid-budget` rejects zero, non-finite and malformed pulls and normalizes a vector of length 70. `r4-quick-picture-pull` holds the same bytes for four equivalent pulls spanning 1e-300 through 1e300. `r4-quick-picture-bounds` also rejects zero.
7. **Tested**. `r4-quick-scales` checks zero caught lumps, `r4-quick-triangles` checks one hole, and `r4-quick-many-lumps` checks one distinct anchor per hole in the 100- and 121-hole solids. Their volume tolerance is 25% of 27 mm³ per hole. The same test checks the card's first-18-lumps limit and remainder count. See **For the owner** for red geometry added by STL contact repair.
8. **Tested**. `r4-quick-mesh-output` checks nested folder creation, a file in place of a folder, zero-lump output, the voxel and box STL paths, and a simulated denied write. `r4-quick-mesh-denied` checks the failed lump's fields in both writers. `r4-quick-mesh-cache` checks unrelated processes with identical local draft order. `r4-quick-contacts` verifies edge and corner contacts stay separate in the caught grid and checks outward, watertight surfaces after the documented repair inside a lump.
9. **Tested**. `r4-quick-numbering` passes a name with Unicode, punctuation and spaces, both a scalar size and a list, and checks the closing draft qualifier. `r4-quick-scales` checks sub-mm³ plastic volume formatting. `r4-quick-sphere` checks that the card calls a sphere round.
10. **Tested**. `r4-quick-picture-bounds` checks the default four views, subset and order, and refusal of unknown or duplicate views. It decodes the zero-lump PNGs and checks that every pixel is grayscale. It measures layout for 60 balloons at requested widths of 180, 900 and 4,000 px, checks zero proper leader crossings, and checks that no leader passes through another balloon or leaves any balloon clipped. **Not a defect**. A 16 px request raises `ValueError` at the existing 180 px minimum. Dense gutters may enlarge the output as documented.
11. **Tested**. `r4-quick-numbering` compares 4 card entries, rendered numerical labels, PNG legend entries, STL filenames and rows in the real `Session.draft_block` method. The session's decision log stays empty.

## Tests written

`prometheus/tests/checks_r4_quick.py` can run all checks or accept space-separated check names. The `# round 4: quick` block in `prometheus/tests/run.py` registers 17 offline checks, 12 in quick mode and 5 full only (padding, STEP fallback, many lumps, mesh cache and picture bounds). Each check's coverage is listed above. The STEP loft and sphere are generated in scratch folders by the test. No part assets are needed outside the repository and installed project dependencies. Run times and results are recorded below.

## Defects found

All paths here are repository-relative. For each row run `python -B prometheus/tests/checks_r4_quick.py <check>` from the repository root. The before times are individual checks in one baseline runner invocation against `6cadee6` engine files. The after times are from the first complete fixed runner. Engine changes are left as independent hunks for the coordinator to commit.

| Check | Cause and fix | Before | After |
| --- | --- | --- | --- |
| `r4-quick-scales` | `mold.py:760` counted whole voxels for the description even when the sample was thinner than the grid or the volume exceeded the box. `card.py:64` rounded plastic volume to whole mm³. Use the oriented triangle volume for unresolved or physically impossible descriptions, and retain small-volume precision. | Fail, 0.00 s. The 0.1 mm cube reported 0 mm³ (expected 0.001) and 220% fill (physical limit 100%). Exploratory runs at fixed +Z also found 0 mm³ for the 2,000 × 1 × 1 mm stock (expected 2,000) and 101.1% fill for the 2 m box (limit 100%). | Pass, 0.05 s. All four fills 100% and volumes within 3% of their analytic values. The tiny card shows 0.001 mm³. |
| `r4-quick-step-padding` | `stepmesh.py:17` could start the entity match at each blank line and scan across the same remaining lines. Restrict leading indentation to the current line. | Fail, child exceeds the 30 s ceiling (30.03 s check), on the housing with 200,000 blank lines inserted before DATA. | Pass, 1.70 s. Same 11,333 fast triangles and 11 caught lumps as the unpadded fixture. |
| `r4-quick-sphere`, `r4-quick-step-fast` | Both STEP readers left the spherical face outside the round-area count. Record its kind and radius with no privileged axis (`stepmesh.py:278`, `mold.py:118`) and include it in `_describe` (`mold.py:765`). | Sphere fail, 0.06 s. The sphere reports 0% round, expected 100%. Fast housing fail, 0.86 s with `6cadee6`'s `stepmesh.py` loaded in memory. Its 12 spherical patches came out as `other`. | Sphere pass, 0.07 s. The 10 mm radius sphere reports exactly 100% round and zero catches. Fast housing pass, 1.09 s in the final standalone run. Spherical faces have positive radii and no axis. |
| `r4-quick-triangles` | `mold.py:274` used container truthiness for optional faces. Bounds and gridding also included zero-area triangles. Validate finite, nonempty geometry, remove zero-area triangles before measuring, and carry the original face ownership mask through filtering. | Fail, 0.02 s. NumPy rejects truth-testing the empty face array. A separate probe accepted an all-collinear input as a draft, and one distant line changed a 10 × 8 × 6 mm box's apparent span to over 100 mm. | Pass, 0.09 s. All 3 empty face forms agree, bad geometry is rejected, and the same valid geometry retains its measurements with and without the distant line, including when face metadata is present. |
| `r4-quick-timing` | `mold.py:826` sampled the return time before computing `_describe`. Include description and cache bookkeeping in the total while keeping the lump timer on the lump work. | Fail, check under 0.01 s. Fake clock shows 0 s reported with 2 s of description work. | Pass, check under 0.01 s. Exactly 2 s reported for the simulated 2 s. |
| `r4-quick-mesh-denied` | `lumpmesh.py:307` and `meshes.py:71` assigned `mesh_kind` before opening the STL. Set each lump's STL fields only once its write succeeds. | Fail, 0.02 s. Denied public writer advertises `mesh_kind: voxels` without any file. | Pass, 0.04 s. Both writers preserve the denied lump's complete metadata and leave 0 files when the simulated open fails. |
| `r4-quick-mesh-cache` | `mold.py:827` used process-local sequence numbers as cache keys. The first draft from each process could refer to the other's cells when the lump counts matched. Generate an independent UUID per draft. | Fail, 2.88 s. The translated draft had one lump near (83.04, 9.97, 7.95) mm but got the cached STL centered near (3.04, -0.03, 2.95) mm. | Pass, 2.70 s, with a 30 s ceiling per child. The box is centered within 0.0001 mm of the foreign draft's box center. |
| `r4-quick-picture-pull` | `pictures.py:37` divided by a norm that underflowed or overflowed for valid finite directions. Scale components before taking the norm. | Fail, 0.02 s. The 1e-300 pull divides by zero. Under normal NumPy warning behavior, the exploratory run hit invalid pixel indices for both 1e-300 and 1e300 pulls. | Pass, 0.04 s. Four equivalent pulls produce byte-identical PNGs, including both extremes. |

Suggested commit scopes match the rows. The sphere change also touches the fast STEP metadata, the triangle change preserves `faces` ownership, and the denied-write change applies to both the exported and earlier mesh writer.

## For the owner

- **The watertight repair adds red outside the measured catch.** `lumpmesh._repair` intentionally adds voxels to resolve certain edge and corner contacts. In one `quick()` call on `prometheus/tests/parts/quick/housing-drafted.step`, pull +Z, budget 30 s, the retained grid had 17 lumps at 0.68085 mm pitch. Lump 12 had 57 measured cells and the repair added 2 (+3.51% STL volume). Sampling the actual grid at those 2 additional indices found 0 caught cells and 1 part cell. To reproduce, compare the mask before and after `lumpmesh._repair` for `mold.CELLS[result['cells_key']]['cells'][11]`, add `_mask`'s origin, and sample `grid.words` and `grid.caught()` at those indices. The contact test verifies the current watertightness constraints. Changing the surface or its display in these cases requires a decision about the repair and what the window shows.
- **The generic name wording conflicts.** One `from_triangles(perforated(1, 1), pull=[0, 0, 1], faces=None)` had the name `undercut`, `feature=None` and `n=1`. `CONTRACT.md` section 1 and the function docstring give `undercut 1`, while round 3 polish moved balloon numbers into `n` to avoid duplicated visible numbers. The final regression checks check the separate number and no invented feature for this case. Confirm the owner-facing wording before changing names.
- **Coincident picture anchors are still ambiguous.** The existing picture checker report describes arrows from different lumps overprinting when their projected anchors coincide. The round 4 dense fixture checks balloon and leader geometry with a seeded spread of anchors. Reading order for overprinted arrows is unverified. The camera and callout design stays with the owner.

## Could not be tested

- This worktree cannot start a local server. The existing selected checks and every new check run offline. The draft-block test calls the real serializer directly, without exercising HTTP, background publication or the native window.
- An OS-level read-only directory ACL was not set. The denial tests inject `PermissionError` at the real STL open call and check filesystem and result state.
- No claim is made about every possible STEP exporter, a customer file, cold timing on an idle machine, or picture layout for arbitrary anchor clusters. The application's existing face reader does not identify spheres in the metadata it passes to `from_triangles`. The round-area fix covers the quick mold's two STEP readers.

## Final runs

Baseline, before source changes, using the project Python with `-B`:

- `prometheus/tests/run.py quick --port 8847 --only quick-pull,quick-caught,quick-cold,quick-meshes-card,quick-pictures` passed 5/5 in 15.7 s. Pull first 42/44 and top three 44/44 (floors 42 and 44). Caught volume 68/70, count 69/70, big lumps 140/153 (floors 65, 67, 125). Best fresh housing draft 0.70 s out of 3 processes (2.0 s limit, 0.36 s import reported separately). Housing: 11 closed STLs, volume difference reported as 0.00% (0.5% limit), card 25 lines (40 maximum), four pictures drawn in 0.83 s (3 s limit).
- `prometheus/tests/checks_r4_quick.py` with the 16-check baseline set passed 8/16 in 43.76 s. The 8 failures are listed above. The separate two-solid check was registered after that run, following a direct probe that read 708 and 1,414 triangles for the two solids at +Z.

After the fixes, `python -B prometheus/tests/checks_r4_quick.py` passed 17/17 in 15.54 s and again in 16.75 s, both from fresh interpreters. Machine samples near the starts measured 11.0% and 9.6% total CPU, respectively. The first sample also saw 30 Python processes. These are spot readings on a shared computer.

| New check | Standalone first / final (s) | Selected full (s) |
| --- | ---: | ---: |
| `r4-quick-scales` | 0.05 / 0.06 | 0.0 |
| `r4-quick-step-fast` | 1.11 / 1.09 | 0.8 |
| `r4-quick-step-solid` | 2.08 / 2.37 | 0.8 |
| `r4-quick-step-padding` | 1.70 / 1.67 | 1.5 |
| `r4-quick-step-fallback` | 2.59 / 2.76 | 2.4 |
| `r4-quick-sphere` | 0.07 / 0.07 | 0.1 |
| `r4-quick-triangles` | 0.09 / 0.10 | 0.1 |
| `r4-quick-timing` | 0.00 / 0.00 | 0.0 |
| `r4-quick-grid-budget` | 0.14 / 0.14 | 0.1 |
| `r4-quick-many-lumps` | 0.74 / 0.84 | 0.8 |
| `r4-quick-contacts` | 0.01 / 0.01 | 0.0 |
| `r4-quick-mesh-output` | 0.05 / 0.06 | 0.1 |
| `r4-quick-mesh-denied` | 0.04 / 0.04 | 0.0 |
| `r4-quick-mesh-cache` | 2.70 / 2.92 | 2.7 |
| `r4-quick-picture-bounds` | 3.83 / 4.25 | 3.9 |
| `r4-quick-picture-pull` | 0.04 / 0.04 | 0.0 |
| `r4-quick-numbering` | 0.30 / 0.32 | 0.3 |

All entries passed. The subprocess ceiling is 30 s for the padding child and each foreign-cache child. Other new checks assert behavior, with timing measurements for reference. The fast STEP spherical-kind assertion was tightened after the first standalone and full-selected runs, then checked against the old fast reader, the final standalone run and quick mode.

Harness runs on port 8847, engine only:

- `quick --only quick-pull,quick-caught,quick-cold,quick-meshes-card,quick-pictures` passed **5/5 in 18.0 s**. Housing cold draft 0.84 s best of 3 (2.0 s ceiling, 0.67 s import separately), four housing pictures in 1.16 s (3 s ceiling).
- `full --only` those five names and all 17 `r4-quick-*` names passed **22/22 in 44.7 s**. The exact reference rebuilt and matched. Housing cold draft 0.93 s best of 3 (2.0 s ceiling, 0.53 s import separately), four housing pictures in 0.94 s (3 s ceiling). The full check compared `from_triangles` on the app's housing triangles with the STEP draft and matched the pull and names (0.68 s for the triangle path, no timing assertion on that path).
- Both runs kept pull first 42/44 and top three 44/44 (floors 42 and 44). Both kept caught volume 68/70, count 69/70 and big lumps 140/153 (floors 65, 67 and 125). The 11 housing STLs remained closed with the volume difference reported as 0.00% (0.5% limit), and the housing card stayed at 25 lines (40 maximum).
- `quick --only` the 12 `r4-quick-*` names marked `quick and full` by `run.py --list` passed **12/12 in 4.4 s** after the final test edit. The 60-balloon check in the standalone runs used image widths of 1,180, 1,197 and 4,000 px, with every circle in frame and 0 proper leader crossings or balloon hits for the selected views.
- `python -B prometheus/tests/lumpmesh_check.py --only housing-drafted --runs 5` passed **17/17**. All 17 STLs were closed and accepted by manifold3d. The slowest first call was 3.03 ms, and the slowest best-of-five call was 2.35 ms (20 ms limit). The check also passed 300/300 random cell sets in the existing range of 2–8 cells per side and 20–80% fill. This check's volume target includes any added cells, as discussed under **For the owner**.

To select the matching sets of checks in PowerShell:

```powershell
$existing = 'quick-pull,quick-caught,quick-cold,quick-meshes-card,quick-pictures'
$rows = python -B prometheus/tests/run.py --list
$allNew = ($rows | ForEach-Object { if ($_ -match '^(r4-quick-\S+)') { $Matches[1] } }) -join ','
$newQuick = ($rows | ForEach-Object { if ($_ -match '^(r4-quick-\S+)\s+quick and full$') { $Matches[1] } }) -join ','
python -B prometheus/tests/run.py quick --port 8847 --only $existing
python -B prometheus/tests/run.py full --port 8847 --only "$existing,$allNew"
python -B prometheus/tests/run.py quick --port 8847 --only $newQuick
```
