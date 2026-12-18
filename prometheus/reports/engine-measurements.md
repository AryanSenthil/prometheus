# Engine measurements

Build seconds cover the public build call, including its worker and final proof. Multi-part rows sum the individual builds. Judge wall seconds also include CLI startup, cached STEP read and STL output.

| Suite and case | Halves mm3 | Expected halves mm3 | Guess mm3 | Halves build s | Guess build s | Halves wall s | Guess wall s |
|---|---:|---:|---:|---:|---:|---:|---:|
| official / lid | 0.000 | - | 0.000 | 0.65 | 0.69 | 1.24 | 1.35 |
| official / spout | 1511.720 | - | 0.000 | 1.55 | 1.39 | 2.24 | 2.01 |
| official / skew | 492.556 | - | 0.000 | 1.83 | 2.84 | 2.38 | 3.38 |
| official / ring | 3780.002 | - | 0.000 | 1.04 | 0.99 | 1.48 | 1.44 |
| official / lid-turned | 0.000 | - | 0.000 | 0.63 | 0.55 | 1.14 | 1.02 |
| official / spout-turned | 1511.720 | - | 0.000 | 1.98 | 2.07 | 2.52 | 2.64 |
| official / skew-turned | 492.556 | - | 0.000 | 2.35 | 3.81 | 2.85 | 4.43 |
| official / ring-turned | 3780.000 | - | 0.000 | 1.05 | 1.06 | 1.58 | 1.53 |
| official / pair | 3779.997 | - | 0.000 | 1.58 | 1.52 | 2.12 | 2.05 |
| hard / hole-15 | 155.900 | 156.116 | 0.000 | 0.64 | 0.66 | 1.19 | 1.17 |
| hard / hole-45-turned | 213.039 | 213.258 | 0.000 | 1.71 | 1.44 | 2.27 | 2.00 |
| hard / lip-cup | 16582.154 | 16587.609 | 0.000 | 1.23 | 2.33 | 1.70 | 2.90 |
| hard / groove-post | 960.398 | 961.327 | 0.000 | 0.65 | 0.81 | 1.09 | 1.35 |
| hard / snap-hook | 320.000 | 320.000 | 0.000 | 0.58 | 0.51 | 1.14 | 1.04 |
| hard / closed-pocket | 1000.000 | 1000.000 | 1000.000 | 0.56 | 0.58 | 1.10 | 1.13 |
| hard / tilt-hole-square | 12.707 | 12.703 | 0.000 | 1.02 | 0.99 | 1.54 | 1.54 |
| hard / tilt-hole-along | 0.000 | 0.000 | 0.000 | 0.56 | 0.61 | 0.99 | 2.13 |
| hard / t-slot | 2000.000 | 2000.000 | 0.000 | 0.63 | 0.52 | 1.15 | 1.06 |
| hard / blind-compound-turned | 702.837 | 703.717 | 0.000 | 1.05 | 0.97 | 1.60 | 1.46 |
| hard / thin-rib | 0.038 | 0.038 | 0.000 | 0.75 | 0.64 | 1.29 | 1.24 |
| hard / three-parts | 1280.398 | 1281.327 | 0.000 | 1.96 | 1.86 | 2.52 | 2.46 |

| Odd pull | Pass | Caught mm3 | Build s | CLI s | Proof and budget notes |
|---|---|---:|---:|---:|---|
| lid-0 | PASS | 0.0 | 0.837 | 1.4 |  |
| lid-1 | PASS | 0.0 | 0.703 | 1.2 |  |
| lid-2 | PASS | 0.0 | 0.741 | 1.3 |  |
| lid-3 | PASS | 0.0 | 0.920 | 1.5 |  |
| lid-4 | PASS | 0.0 | 0.874 | 1.4 |  |
| lid-5 | PASS | 0.0 | 1.501 | 2.0 | It can start to move along (-0.96, 0.22, -0.19) but runs into the part further on. A short step then the pull, and splitting it, did not free it either. |
| spout-0 | PASS | 0.0 | 2.987 | 3.6 |  |
| spout-1 | PASS | 0.0 | 4.519 | 5.0 |  |
| spout-2 | PASS | 0.0 | 1.453 | 2.0 |  |
| spout-3 | PASS | 322.2 | 7.938 | 8.5 | Part faces above and below hold this steel along the pull. The time budget expired before this steel could be worked out. |
| spout-4 | PASS | 1788.7 | 7.948 | 8.5 | Part faces above and below hold this steel along the pull. The time budget expired before this steel could be worked out. |
| spout-5 | PASS | 81.8 | 7.937 | 8.5 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| skew-0 | PASS | 0.0 | 7.407 | 7.9 |  |
| skew-1 | PASS | 67.5 | 7.946 | 8.6 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| skew-2 | PASS | 0.0 | 2.688 | 3.1 |  |
| skew-3 | PASS | 1049.5 | 7.945 | 8.5 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| skew-4 | PASS | 699.3 | 7.937 | 8.5 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| skew-5 | PASS | 546.2 | 7.942 | 8.4 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| ring-0 | PASS | 3780.0 | 7.936 | 8.4 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| ring-1 | PASS | 3780.0 | 7.940 | 8.4 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| ring-2 | PASS | 0.0 | 0.924 | 1.5 |  |
| ring-3 | PASS | 2199.1 | 7.949 | 8.4 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| ring-4 | PASS | 12370.2 | 7.940 | 8.4 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |
| ring-5 | PASS | 2079.6 | 7.940 | 8.4 | Part faces above and below hold this steel along the pull. This steel was not worked out within the time budget. |

| Guess replay | Judge | Same caught within 1% | Every decision made | Strict guess |
|---|---|---|---|---|
| lid | True | True | True | True |
| spout | True | True | True | True |
| skew | True | True | True | True |
| ring | True | True | True | True |
| lid-turned | True | True | True | True |
| spout-turned | True | True | True | True |
| skew-turned | True | True | True | True |
| ring-turned | True | True | True | True |
| pair | True | True | True | True |
| hole-15 | True | True | True | True |
| hole-45-turned | True | True | True | True |
| lip-cup | True | True | True | True |
| groove-post | True | True | True | True |
| snap-hook | True | True | True | True |
| closed-pocket | True | True | True | True |
| tilt-hole-square | True | True | True | True |
| tilt-hole-along | True | True | True | True |
| t-slot | True | True | True | True |
| blind-compound-turned | True | True | True | True |
| thin-rib | True | True | True | True |
| three-parts | True | True | True | True |

## Stricter measurements

- halves hard passed 12/12.
- halves official passed 9/9.
- odd passed 24/24.

## Hand decisions and read timing

- offered [{'id': 'offered', 'made': True, 'piece': 'lifter-1', 'freed_mm3': 320.0, 'left_mm3': 0, 'note': 'The complete path clears the part and the steel still in place.'}] judge True
- blocked [{'id': 'blocked', 'made': False, 'piece': None, 'freed_mm3': 0.0, 'left_mm3': 320.0, 'note': 'The entire slider would run into the part in this direction.'}] judge True
- step [{'id': 'step', 'made': True, 'piece': 'lifter-1', 'freed_mm3': 320.0, 'left_mm3': 0, 'note': 'The complete path clears the part and the steel still in place.'}] judge True
- pin [{'id': 'pin', 'made': True, 'piece': 'ejector-1', 'freed_mm3': 0, 'left_mm3': 0, 'note': 'The complete path clears the part and the steel still in place.'}] judge True
- crossing [{'id': 'crossing', 'made': False, 'piece': None, 'freed_mm3': 0.0, 'left_mm3': 0.0, 'note': 'The pin crosses the part on its way to the block face.'}] judge True
- share [{'id': 'share', 'made': True, 'piece': 'slider-1', 'freed_mm3': 657.0651146492927, 'left_mm3': 303.3332859313783, 'note': 'The complete path clears the part and the steel still in place.'}] judge True

- engine import 0.041067700018174946 OCP loaded False
- cold read 1.1440529999672435 OCP loaded True
- repeat read 0.02627030003350228 same entry True
- cylinders 8

## Deadline checks

| Budget s | Elapsed s | Emitted pieces | Judge |
|---:|---:|---:|---|
| 0.001 | 0.000016 | 0 | pass |
| 0.1 | 0.000022 | 0 | pass |
| 0.3 | 0.000022 | 0 | pass |
| 0.8 | 0.749214 | 0 | pass |
| 2.0 | 1.947926 | 1 | pass |
| 8.0 | 7.949254 | 3 | pass |

## Odd pull decision replay

| Case | Judge | All decisions made | Same caught mm3 | Same order and moves | Largest piece difference (mm3) |
|---|---|---|---|---|---:|
| lid-0 | True | True | True | True | 0 |
| lid-1 | True | True | True | True | 0 |
| lid-2 | True | True | True | True | 0 |
| lid-3 | True | True | True | True | 0 |
| lid-4 | True | True | True | True | 0 |
| lid-5 | True | True | True | True | 0 |
| ring-0 | True | True | True | True | 0 |
| ring-1 | True | True | True | True | 0 |
| ring-2 | True | True | True | True | 0 |
| ring-3 | True | True | True | True | 0 |
| ring-4 | True | True | True | True | 0 |
| ring-5 | True | True | True | True | 0 |
| skew-0 | True | True | True | True | 0 |
| skew-1 | True | True | True | True | 0 |
| skew-2 | True | True | True | True | 0 |
| skew-3 | True | True | True | True | 0 |
| skew-4 | True | True | True | True | 0 |
| skew-5 | True | True | True | True | 2.52906895120008E-12 |
| spout-0 | True | True | True | True | 0 |
| spout-1 | True | True | True | True | 0 |
| spout-2 | True | True | True | True | 0 |
| spout-3 | True | True | True | True | 0 |
| spout-4 | True | True | True | True | 0 |
| spout-5 | True | True | True | True | 0 |
