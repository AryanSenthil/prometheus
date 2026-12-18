# Brief: section by clicking a face, and a window that moves well (id `web-w`)

This is the browser window (`prometheus/window/`). A native app is being built at the same time by someone
else; your job makes sure the owner has something better to test in the morning either way.

Your folder: `C:\Users\<user>\Documents\prometheus\.swarm\b2\web` (a git worktree, branch `build/web`). You
own `prometheus/window/` and, in `prometheus/app.py` and `prometheus/TOOLS.md`, only the arguments of the
`view` tool that the section needs. Report: a new section "Section by face, and moving" at the top of
`prometheus/reports/look.md`, pictures as `prometheus/reports/web-w-*.jpg`. Write the report early.

Read first: the top of `prometheus/reports/look.md`, `prometheus/briefs/section.md`,
`prometheus/briefs/toggles.md`, then the section and the camera code in `prometheus/window/app.js`.

## What the owner said (by voice, after using it)

> "As long as … it is not junky. Sometimes it just wouldn't work as I wanted it to. It was hard to move it
> here and there. So as long as we can move it well."
> "instead of sections just being X, Y, Z, let me be able to click on any face on any mold or any body, and
> then do the section traditionally like that."

He named SolidWorks as what "traditionally" means (the transcript said "SolidCraft"). He did not say whether
"hard to move" was the view or the cut plane. Treat both.

## Part A: section by face is the main way

- Press **Section** (and the S key). The window says in a few words that it waits for a face. Moving over
  the model lights the face under the cursor on any visible body: the part, a half, a slider, a lifter, a pin.
- Click a face: the cut lies on that face, through the clicked point, looking into the material. On a flat
  face that is the face's plane. On a curved face it is the plane touching the surface at the clicked point,
  and a small tag says so. The cut faces are filled as they are today.
- Then, without picking any other tool: drag the handle to push the cut along its direction; drag the ring
  to turn it; a flip button; double-click another face to move the cut there; Esc or Section again leaves.
  Pushing is smooth and exact: the cut follows the cursor one to one along its direction, with the distance
  shown, and typing a number sets it.
- X, Y, Z, Pull, Across, View stay as small shortcut chips. The section never moves the timeline or the
  camera. All the switches and the caught view keep working with a cut on.
- The `view` tool can do the same for the agent: a cut on a named piece's face nearest a point, or on the
  last clicked face (`clicked` already knows it), plus push, turn, flip. Keep today's arguments working.

## Part B: find what is "junky" in moving, measure it, fix it

Measure before changing anything, with the nine-part demo (`prometheus/demo/assembly.step`, pulls in
`prometheus/demo/assembly.json`) with All parts on, and with the owner's box
(`prometheus/demo/usecases/box/`):

- frame time while turning, panning and zooming (median, 95th percentile, worst), and with a cut on;
- the delay from a mouse move to the picture changing;
- what a small hand movement during a click does (is a click taken for a drag, or a drag for a click);
- where the view turns about, and whether zoom goes to the cursor;
- whether a drag that starts on a panel, a tag, a chip or the timeline moves the model, and the other way;
- what happens when the cursor leaves the window during a drag, and on a trackpad;
- how big the cut handle's target is and whether it can be lost behind the model or off screen.

List every fault you find in the report with a number, fix the ones that make it feel junky, and give the
same measurements after. Do not change what he approved: the look, colours, tags, hover cards, the parts bar,
the timeline, the globe, the switches. The 3D mouse is not part of this job.

## Checks

Pictures of: a cut by a flat face on the part, on a half, on a slider; a cut by a curved face; pushed,
turned, flipped; with the caught view on. The section through the `view` tool. The timeline position and the
camera before and after cutting (they must not move). `python -B prometheus/tests/run.py quick --port 8786`
passes. The app's safety checks still hold (own JSON 200, foreign Origin and Host 403, non-JSON 415, path
escape 404). What you did not check.

## Rules

- Your test app runs on port 8783 with its own `--home`; the self-check on 8786. Port 8765 is the owner's
  running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Always pass
  `--port` (without it the app takes 8765).
- Your own browser tab only (make a new one; never touch a tab you did not open), closed when you finish.
  Stop only programs you started.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads,
  nothing leaves this computer. No git commit, no git push. Keep CRLF line endings where a file has them.
- Draw your own artwork. Copy nothing from any CAD program's pictures or icons.
- No rule keyed on a file name, a case or a part name. Nothing unproved is written as working.
- Words on screen are plain English, short, no jargon, no dashes used as punctuation.
