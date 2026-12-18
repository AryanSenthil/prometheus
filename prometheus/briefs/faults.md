# Brief: the engine faults the new parts found (id `faults`)

Read `prometheus/CONTRACT.md`, the last sections of `prometheus/reports/engine.md`, then `prometheus/reports/hard2.md` with `check-hard2.md`, and the engine items in `prometheus/reports/usecases.md` with `check-usecases.md`. The parts and the commands that show each fault again are in `swarm/hard-parts/hard-g/` (`run.py --one <part> <case>`, `extra.py`). You own `prometheus/engine/` and nothing else. Add a section "Faults from the second hard set" to `prometheus/reports/engine.md`. Write the report early.

Twelve new parts from the owner's world were run through the engine: 158 of 160 builds pass the strict judge. An independent checker re-ran the failures and confirmed them. Fix them in this order, and after each one run the regression checks at the end of this brief.

1. **Steel goes missing (judge FAIL).** On `bayonet-ring`, a radial slider out of a slot loses 2.4 to 3.3 mm³ (the judge's fill check) while the engine's note says the whole lump leaves. First find out whether the steel is really lost or the judge's limit sits too close to the meshing error of a curved wall, and prove which with numbers. If the engine loses it, fix the engine. If it is the judge's limit, change nothing and write down exactly what you measured: the judge is not yours to edit.
2. **A way that is offered and then refused when taken** (`angled-bosses-odd`, caught-1: "cavity cannot open … bites part by 0.0265 mm"). A way is only offered if taking it will be accepted: the proof that offers and the proof that accepts must agree.
3. **The lifter's step.** On `lip-box` a lifter with `step_mm: 2` frees 1,266 of 1,387 mm³ and the same lifter without it is refused; elsewhere the engine picks a 33 mm step for a 1.5 mm lip where 2 mm frees the same steel. When no step is given, find the shortest step that frees the most, and say in the note what it is.
4. **A way that plainly exists is not offered.** On the bayonet only a sideways share (26 of 109 mm³) is offered though the radial slider frees the whole lump. Say why the search missed it and close that gap without slowing the search (state the seconds before and after).
5. **Refusals that do not say what blocks.** "The part or remaining steel blocks …" becomes the name of what is in the way and by how much, in plain words, and never the name of a piece that does not exist. A refused decision's line carries its own `id`, not null. On `four-hooks` the real cause was the order (a numbered lifter leaving before the cavity): say so.
6. **Where a caught lump is marked.** `at` for pocket lumps can lie outside the pocket (caught-2 marked at 47° for a pocket at 36°, and at the wrong height). The window pins the issue there. `at` must be a point inside the lump's own steel.
7. **What a slider forms.** A slider asked for face 6 reports faces 7, 8, 38 and 39 as formed too. Say whether that is true steel contact or a reporting fault, and make `forms` and the area figures true ("forms 2000 of the 1986 mm² asked for" cannot be right).
8. **Guess results that change between runs** when the time budget cuts them off. Make the result the same for the same input, or say plainly in the note that the budget stopped it and what was left out.

Not in this job: a core segment the engineer chooses, sliders that take caught steel, a step for any piece. Those are new features and follow separately.

## Regression checks, after every fix

- `python -B prometheus/tests/run.py quick` (the new self-check command; it starts its own app on port 8774; one check, `doors-refusal-has-do`, fails on the code as it stands and is another builder's to fix).
- The official nine and hard twelve under the strict judge, both modes, caught totals unchanged: 15,348.6 / 0 and 23,227.5 / 1,000 mm³ (`prometheus/engine/scratch/regress.py official hard`).
- The second hard set: `swarm/hard-parts/hard-g/run.py` as its report says. Aim: 160 of 160, or each remaining failure explained with numbers.
- Speed: halves with `ways=False` no slower; say the seconds before and after on the twelve new parts.

## Rules

- Do not edit the judge, the app, the window or the tests. Run them.
- No rule may look at a file, case or part name.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Never call port 8765 or use the `mcp__prometheus__*` tools. Running `prometheus/app.py` without `--port` starts on 8765: do not. Stop only programs you started.
- Nothing unproved is written as a piece. Say what you did not fix and why.
