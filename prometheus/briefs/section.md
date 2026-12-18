# Brief: section from all angles, and five small fixes (id `section`)

Read `prometheus/CONTRACT.md`, `prometheus/briefs/look.md`, `prometheus/briefs/caught-colours.md` and the top sections of `prometheus/reports/look.md` first. You own the main window files in `prometheus/window/` and nothing else. Add a section "Section from all angles" at the top of `prometheus/reports/look.md`, pictures as `prometheus/reports/section-*.jpg`. Write the report early and keep it true.

## What the owner asked for

The first item on his list of things for later, in his words: "section analysis from all angles". Today the Section button gives one flat plane along X, Y, Z or the pull, with a depth. He wants to cut the mold and look inside from any angle. He steers with a 3D mouse and dislikes clutter: "too much information translates to slop"; high level first, detail on hover or click. He praised the name tags because they give "the information in one click, and I can look at the others as well".

## Part A: the cut

1. **Any angle.** The plane can face any direction: the three axes, along the pull, across the pull, "as I look" (the plane faces the camera where the view is now), and parallel to a face he clicks. From there he can turn it freely and push it through the mold along its own normal, and flip which side is kept.
2. **Filled cut faces.** Where the plane cuts steel, the cut is filled, so a piece reads as solid and not as a hollow shell. Each piece's cut face is in its own colour. The part's cut face is hatched like a drawing. Caught steel's cut keeps its red stripes. This is the "analysis": he must be able to read wall thickness and how the steel meets the part.
3. **It holds.** The cut works at any point of the timeline. It never moves the timeline or the camera unasked, and it holds across a rebuild like the rest of what is on screen.
4. **One quiet control**, not a panel of sliders. Say how he turns and moves the plane with a mouse, and how a 3D mouse could do it through `prometheus.nudge` later.
5. **The agent can drive it.** `window.prometheus.section(...)` keeps working for what it takes today and gains what is new. Do not edit `prometheus/app.py`; list exactly what the `view` tool would need to pass.
6. **A thickness reading**, only if you can measure it soundly: hovering a cut face shows the thickness of that wall at that point, in the plane. If it cannot be made sound and fast, leave it out and say so.

## Part B: five small fixes, same files

1. A numbered issue pin can sit on top of a name tag. Make them keep clear of each other.
2. Small dark marks show inside the cavity where a slider's slot passes through.
3. On the ring, tags pile onto the cavity because its lifters ride out inside it.
4. The floor shadow sits under the lowest point any piece travels to, not under the closed mold.
5. The pins themselves are not clickable; clicking one should open its row like clicking the lump does.

## Checks

- Cuts at six different angles on the box with six sliders (`examples/skew-sliders.step`, pull 0 0 1, decisions in `prometheus/reports/look.md` under "Chosen sliders in the app"), the ring and the lip cup's collapsing core. Every cut face filled, none hollow.
- The time to redraw while dragging the plane on the thirteen-piece lip cup.
- The timeline and a piece's position before and after turning the cut on, and after a rebuild with the cut on.
- Each of the five fixes, before and after.
- What does not work and what you did not check.

## Rules

- Your test app runs on port 8771 with its own `--home`. Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Your own browser tab only, closed when done. Stop only programs you started.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Draw everything yourself. Copy nothing from reference pictures or any CAD program. No rule may look at a file, case or part name.
- Leave alone what he has approved: tags, hover cards, the parts bar, the timeline, the colours (sliders purple to pink, lifters indigo, red only for caught steel), the issue list with its score rows, the globe.
