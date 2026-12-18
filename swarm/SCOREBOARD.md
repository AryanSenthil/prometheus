# Scoreboard

Every number here was measured by the coordinator with the base judge (`.swarm/base/swarm/judge/judge.py`), not taken from an agent's report. Raw output is in `.swarm/judge-logs/`.

## 1. All twelve engines as they were left at midnight (17 Dec, about 03:30)

Nine official cases. Times were taken with four engines running at once, so they are a little high.

| Engine | Made by | Cases passed | Still caught (mm3) | Seconds per case | Note |
|---|---|---|---|---|---|
| free-f1 | Claude | 9/9 | 0 | 0.7 to 1.5 | best as found |
| free-a2 | Codex | 9/9 | 0 | 1.8 to 3.1 | its own midnight file showed 2/9; it passes now as left on disk |
| free-a1 | Codex | 9/9 | 0 | 2.7 to 4.8 | |
| solids-a1 | Codex | 9/9 | 0 | 2.8 to 6.0 | |
| solids-f1 | Claude | 9/9 | 5,040 | 2.4 to 3.6 | leaves some ring hooks caught |
| rays-a1 | Codex | 9/9 | 9,679 | 2.6 to 4.1 | frees only some ring hooks |
| solids-f2 | Claude | 7/9 | 0 | 0.7 to 1.3 | a slider grazes the cavity by 0.036 mm on skew |
| solids-a2 | Codex | 7/9 | 0.2 | 2.7 to 3.9 | sliders cut 2.4 mm into the cavity on skew |
| rays-f2 | Claude | 8/9 | 7,159 | 0.8 to 1.2 | cavity bites the part on skew |
| rays-f1 | Claude | 8/9 | 12,967 | 0.7 to 4.9 | a slider grazes the cavity on skew-turned |
| rays-a2 | Codex | 6/9 | 15,348 | 2.2 to 7.4 | frees nothing, fails three turned cases |
| free-f2 | Claude | did not finish | - | - | hung in the judge; stopped after 45 minutes |

Baseline (reference engine): 9/9, 15,348 mm3 caught.

## 2. The same engines on twelve harder parts with known answers (from hard-f)

Fourteen parts in twelve cases: angled holes, a groove round a post, a snap hook, a cup with a lip inside the rim, a sealed pocket that must stay caught, a three-part file.

| Engine (as found) | Cases passing | Parts with the right answer |
|---|---|---|
| solids-f1 | 12/12 | 13/14 |
| solids-a1 | 12/12 | 11/14 |
| free-f1 | 12/12 | 10/14 |
| free-a1 | 12/12 | 10/14 |
| solids-f2 | 12/12 | 9/14 |

## 3. The two finalists after one more agent each (about 04:20)

| | free-f1 (finished by Claude Fable) | solids-a1 (finished by Codex Astra) |
|---|---|---|
| Official nine | 9/9, 0 caught | 9/9, 0 caught |
| Seconds per case, official | 0.6 to 1.2 repeat, about 2 first time (15.2 s for nine, first time) | 1.6 to 2.8 (16.9 s for nine) |
| Hard twelve | 12/12, 14/14 answers right | 12/12, 14/14 answers right |
| Sealed pocket left caught (must be) | yes, 1,000 mm3 | yes, 1,000 mm3 |
| Stricter judge (hard-f's proposal) | agent reports 17/21 pass; I did not re-run it | 12/12 hard results pass (I ran it); official nine not run |
| **24 pulls nobody designed for** | **21/24 pass** | **21/24 pass** |
| ... caught on the passing ones | 24,477 mm3 | 39,567 mm3 |
| ... time | median 2.6 s, slowest 24 s | median 4.9 s, slowest 37 s |
| Size | about 900 lines | about 470 lines |

The 24-pull test is mine (`.swarm/offpull.py`): the four example parts, each pulled along X, along Y, upside down, along the diagonal, and at two odd angles. The failures on both engines are hair-thin: a piece grazes its neighbour by 0.02 to 0.10 mm against a limit of 0.02 mm.

Caveat: both finishing agents could see the twelve hard parts and their answers while they worked. I read both for rules keyed on a part's name and found none, but the 14/14 scores are on parts they practised on. The 24-pull test is the only one neither had seen.

## Windows, tool list, hard parts

| Piece | State | Checked how |
|---|---|---|
| calm-f window (dark, Fusion-like) | all nine brief items reported working | agent in a real browser; I opened it with a freed ring and moved the timeline |
| eng-f window (light, drawing-like) | all nine reported working | agent in a real browser; I opened it with the lip cup |
| new-f window (pale, written status) | all nine reported working; pan and wheel zoom not exercised | agent in a real browser; I saw it load at 03:30 only |
| calm-a, eng-a, new-a (Codex) | empty shells: layout only, no model shown | I opened each |
| vocab-f tool list | 12 tools, server answers over standard input/output, 9/9 cases through it | agent ran it; I did not |
| vocab-a | unfinished, not continued | - |
| hard-f | 12 cases, 38 tampering attempts on the judge, 17 got through, a stricter judge proposed | agent; I used its parts and its stricter judge myself |
| hard-a | 9 parts made, unfinished, not continued | - |
