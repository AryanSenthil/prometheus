# Brief: a new look, and a components bar (id `look`)

Read `swarm/CONTRACT.md`, `prometheus/CONTRACT.md`, `prometheus/TOOLS.md` and `prometheus/reports/app.md` first. You own `prometheus/window/`, `prometheus/app.py`, `prometheus/mcp.py`, `prometheus/tool.py` and `prometheus/TOOLS.md`. Your report goes to `prometheus/reports/look.md`.

## What the owner said, after using the current window

- "In this most updated version, I really do like it." "Love the functionality, love the aspect ratio and everything."
- "It looks very last generation. Like CAD tools." He wants "more of the futuristic vibe", "more modern in terms of pop".
- He sent two pictures and said: "the two above images are like the two extremes, and I almost wanted something in between."
- "Pretend as though there are multiple CAD models. And have that bar on the left effectively similar to Fusion, where it shows the components." He sent a picture of Fusion's browser.

The pictures (open them, they are the brief):

- `C:\Users\<user>\AppData\Local\Temp\claude\<id>\<session>\images\4.png`: one extreme. A robot tending a machine, drawn like an illustration: near-white background, flat clean shading with crisp outlines, name tags pinned on the objects, view tabs and three switches along the top, a caption chip in the corner, a rounded timeline.
- `...\images\5.png`: the other extreme. A robot cell in engineering simulation software: light grey studio floor with soft shadows and reflections, realistic solid shading, strong colour per kind of thing (yellow robots, cyan guarding, orange truck).
- `...\images\6.png`: Fusion's browser. One row per component: an eye to show or hide it, an icon, the name.

Take the feeling from these, not the artwork. Draw every icon yourself. Copy nothing from them or from any CAD program.

## What must not change

Everything the window does, and how it is laid out: the model edge to edge, the axes marker top right, the timeline along the bottom, the one written line, the section cut, face click, hover facts, ways-out arrows, the bridge, `window.prometheus`, every tool. The timeline rules hold exactly as now: nothing but the engineer's drag or a `view` call moves it, and the mold on screen holds through a rebuild. Drawing must still not depend on animation frames.

## Part A: the look

Aim for the middle between the two pictures. My reading of the middle, yours to improve:

- **Light.** A soft off-white to light grey ground, a faint floor grid that fades out, and a soft shadow under the mold so it sits on something. No reflections.
- **Solid colour with pop.** One confident colour per role: cavity, core, slider, lifter, ejector, caught (red stays red), and the part itself a calm neutral so it reads as the product. Few colours, saturated, consistent everywhere they appear (model, timeline, tags, bar).
- **Shading between the two.** Smooth shading with crisp dark-slate outlines on silhouettes and real creases. Cleaner than the studio picture, more solid than the illustration.
- **Closed mold.** Still see-through so the part shows, as tinted glass with an outline. Solid once open.
- **Chrome like the first picture.** Rounded, light, quiet: the timeline as a rounded track with a clear accent, the status line as a caption chip, switches as small pills. A clean system sans-serif.
- **Tags on the pieces.** Name and direction pinned to each piece with a short leader, for example `slider-1 · +X 20°`. A Labels switch turns them off. Tags must not pile up: hide the ones that would overlap.
- **A dial with three stops,** so the owner can choose by eye: 1 nearer the illustration, 2 the middle (default), 3 nearer the studio. Keys 1, 2, 3 and `?look=`. Build it on a handful of variables, not three style sheets.
- **Framing.** "Fit" frames the closed mold and the cavity and core at full travel. Side pieces may leave the frame. Today it frames 250 mm of slider travel and the mold sits small.

It must read as a finished small tool from this decade.

## Part B: the components bar

A slim bar on the left, one row per part in the file, like Fusion's browser but one level deep.

- A row has an eye (show or hide that part and its tooling), the part's name, and a small red mark when something on it is caught. Nothing else by default.
- Clicking a row makes that part current: its tooling shows and the view glides to it. The timeline does not move.
- **The part switcher comes back as well.** The owner, later the same day: "Do you remember that old button 15 where I can switch between different sort of models? So I want to do that." It was his favourite control in an earlier version: one small control that steps through the parts, previous and next, showing the current part's name and its place ("3 of 12"), and the whole view moves to that part's tooling. Put it in the bottom bar at the right, near Section. Keys `[` and `]`. The bar and the switcher are two ways to the same thing and always agree.
- The current part's row opens to list its pieces (colour chip, name, eye), so one piece can be hidden to look inside. Other rows stay closed.
- Parts that are not current show as plain bodies in their place in the file, quieter than the current one.
- It must hold twenty parts without crowding the model, collapse to a thin strip, and work at 800 by 600 and at 520 wide.
- Names: `engine.read()` is gaining a `name` for each solid, read from the STEP file (`None` when the file has none). Use it in `open_file` when the caller gives no names, and fall back to the file name with a number.
- The agent must be able to do what the bar does: `switch_part` exists; add showing and hiding parts and pieces to `view`.
- A demo file with several named parts is being made by another agent at `prometheus/demo/assembly.step`. Until it arrives, test with `swarm/parts/pair.step` and `swarm/hard-parts/hard-f/parts/three-parts.step`, and with `names` given by hand.

## Part C: the timeline, the way Fusion's works

The owner, with a picture of Fusion's timeline (`C:\Users\<user>\.claude\projects\C--Users-<user>-Documents-prometheus\<session>\tool-results\image-1de2387032551818785ecc55a461f002b92b679e98cbdc7180df6e7d07f3de90.webp`): "I want the timeline more like this in the bottom. I'm OK with the more free space, it's fine, but we can keep scaling the slider out, cavity, similar to how the Fusion timeline works. So let's just make that a replica."

He sent a second picture to say it again, "the timeline, I wanted more like this one": `C:\Users\<user>\AppData\Local\Temp\claude\<id>\<session>\images\7.webp`. It shows Fusion's bar with only three steps in it: the five transport controls at the far left, three small markers packed beside them, the playhead just after the last one, and the rest of the bar empty.

Today each step is a cell that stretches so the cells fill the bar. Change it to Fusion's pattern:

- **One small marker of fixed size per piece**, in leaving order, packed from the left. Empty bar to the right is fine. Adding a piece adds a marker and never resizes or shifts the meaning of the others.
- **A playhead you drag.** Dragging is continuous, not stepped: crossing one marker's width is that piece's whole travel, so he can stop anywhere and orbit. The step buttons move marker by marker.
- **Transport controls at the left end**, as in the picture: to start, step back, play or pause, step forward, to end. Small and quiet. (He earlier wanted no Play button; a replica has one, so it comes back as one of five small controls.)
- Each marker carries its role's icon and colour. Hover shows the piece's name and direction; the marker under the playhead is lit; a guessed piece looks proposed. Clicking a marker picks the piece out in the model and does not move the playhead.
- When there are more markers than fit, the row scrolls sideways.
- The written line stays near it, as the caption.
- For the agent nothing changes: `view` still takes `opening` from 0 to 1 or a piece name, and still reports each piece's position.

Replicate how it works and how it is laid out. Draw your own icons.

## Check and report

- Open in a real browser on port 8766 or above (8765 is the owner's; leave it alone). Stop what you start.
- Pictures of the ring, the skew part and the lid, closed and open, at each of the three stops, plus a multi-part file with the bar open and collapsed, at 800 by 600 and 520 wide. Save them as JPEG under `prometheus/reports/look-*.jpg`.
- Read back the timeline proof again (a piece's position before and after adding and undoing pieces) to show nothing broke.
- A picture through the `picture` tool shows the new look, tags included.
- Say what does not work and what you did not check.
