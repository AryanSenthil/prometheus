# Brief: the owner's pick for caught steel, colours that never clash, and a quieter way to turn the view (id `caught-colours`)

Read `prometheus/CONTRACT.md`, `prometheus/briefs/look.md`, `prometheus/briefs/caught.md` and `prometheus/reports/look.md` first, then the four option reports `prometheus/reports/caught-a.md` to `caught-d.md`. You own `prometheus/window/` (the main window: `index.html`, `style.css`, `app.js`, `pm-gl.js`, `pm-mesh.js`) and nothing else. Add a section "Owner's comments, second round" to `prometheus/reports/look.md`. Write the report early and keep it true as you go.

Do not edit `prometheus/app.py`, `mcp.py`, `tool.py`, the engine or the judge: another builder works there next. If the window needs something from the app, do without it and say so in the report. Leave the four option folders `prometheus/window/caught/a` to `d` as they are.

## What the owner said, after trying all four options

He mixed up the letters while talking and then corrected himself. The corrected meaning:

> "C is the one, which I do like, and I like the stripes on A."
> About C: "The reason why I like it the most is it shows the exact direction of where it is going to get the undercut. You're not shading the entire region, you're just shading that. So that with some of the lining effects from B, that would be great. … It's the most accurate, information-giving wise."
> "I also do like the numbers, the 1, 6, 1, 1, 1. It tells me exactly the number of undercuts that are there."
> "D is just white, which I don't like."
> "I don't like some of these sliders being the same colour as the caught, because it's confusing to look at. I do like that it's shaded." He was confused by slider-5, which came out red.
> "It's this famous math problem where you need at least 4 colours … where no 2 states sharing a border have the same colour. So I would decide the colours right now."
> "You got the wrong understanding when I said orbit. It was strictly a visualization thing. I use a 3D mouse. I expect this app to work fully. I don't necessarily need an orbit section. That globe-looking thing highlighting the main body, I do like. So a very small hint of that. And the centre console, I do like zoom in."

The picture he sent of the globe (the old viewer): `C:\Users\<user>\AppData\Local\Temp\claude\<id>\<session>\images\10.png`.

He still likes the tags on pieces, the hover cards, the parts bar, the timeline and the aspect of the window. Do not change those except where this brief says.

## Part A: caught steel in the main window

The main window has moved on since the option folders were copied (wall-slider marks, several marked faces, same-step brackets on the timeline). Build this into the main window as it is now; do not copy an option folder over it.

- **Base: option C.** Numbered pins on the model, the issue panel with its rows and way-out chips, the preview when resting on a chip, the same number on the timeline marker and the parts-bar row, and the count of caught lumps on each part in the parts bar.
- **From A: the stripes**, and only where the steel is held. Hatch the faces of the part that hold the lump (the undercut itself). Do not paint the whole lump as a red body. This is the point he made: "you're not shading the entire region, you're just shading that".
- **From B: the lines.** A thin line or arrow for each issue that shows the proved way out, in the engine's own direction, and B's lines for what holds it along the pull if they stay quiet. Read B's report and code and carry over the line work that gives direction. One issue's lines show strongly when it is hovered or picked; at rest they stay faint enough that a ring with six issues is still readable.
- Caught steel never looks like a piece: no tag, and its red belongs to nothing else on screen.
- Keep C's honest cases: no way out (dark square), a share freed ("frees 33%"), a speck.
- State what you dropped from each option and why.

## Part B: colours that never clash

Today `variant(COLORS[role], j)` shifts a role's colour per piece, and a slider can drift into red. Replace that.

1. **Red is caught steel only.** No piece is red, pink or red-orange, in any palette. The colour of the way-out lines also belongs to no piece.
2. **Neighbours never share a colour.** Two pieces whose steel touches must differ, the way a map is coloured. Work out which pieces touch from the meshes in the window (measure it: it must not add a visible wait on the lip cup with thirteen pieces), then colour them from a small fixed set.
3. **A piece keeps its colour.** Adding or undoing another piece must not recolour the pieces that were already there, unless rule 2 forces it. Cavity and core have the same colour on every part.
4. **Keep the shading** he likes. The colours must read on the light background and beside the part's own colour.
5. **Three palettes for him to choose from**, behind a small temporary switch like the earlier Looks switch, all obeying rules 1 to 4. Make them really different ideas, for example: colour by kind (each kind has its own family of clearly different shades); a map palette (any piece takes any of about six hues, the tag says the kind); a quiet palette (cavity and core strong, side pieces in distinct steel tints). Yours to improve. Say which you would pick and why.

Checks: the box with four wall sliders and two hole sliders (`examples/skew-sliders.step`, pull 0 0 1, the decisions in `prometheus/reports/look.md` under "Chosen sliders in the app"), the lip cup's collapsing core (thirteen pieces), and the ring with six lifters. For each, list the pairs that touch and show that no pair shares a colour and nothing is red. Undo one piece and show the others kept their colours.

## Part C: turning the view

- Remove the Orbit and Pan buttons from the navigation cluster. Keep zoom and fit. A plain drag still turns the view, Shift+drag slides it, the wheel zooms.
- **The globe, as a small hint.** A very faint wire sphere around the main body, centred where the view turns: a few great circles, thin, low contrast, so it reads as a hint of the turning centre and never competes with the part. Slightly stronger while the view is turning is fine. Look at his picture for what he means, then make it far quieter than that.

## Part D: his 3D mouse, a first try

He steers with a 3D mouse (very likely a 3Dconnexion SpaceMouse) and expects the app to work with it fully. None is connected to this machine, so this cannot be proved here. Do it last, and say plainly in the report that it is untested on a real device.

- One camera function that takes six small motions per frame (turn about three axes, slide along three axes, in the camera's own frame, turning about the globe's centre) and applies them smoothly. Expose it as `prometheus.nudge({turn: [x, y, z], slide: [x, y, z]})`. Prove it with made-up input.
- A reader for the device using WebHID (`navigator.hid` exists in this app's browser pane): one small "3D mouse" button in the navigation cluster that asks for a device from vendors 0x256F and 0x046D, reads its motion reports (translation and rotation, in one report or two depending on the model) and feeds the function above. A dead zone, and a sensible speed. Remember the device for the next visit when the browser allows it. If no device can be asked for, the button says so in a few words.
- Keep the report parser a small pure function and test it with made-up reports for both report layouts.

## Rules

- Your own copy of the app for testing runs on port 8771 with its own `--home` folder under `prometheus/window/scratch/` or your scratch folder. **Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools.**
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Draw everything yourself. Copy nothing from the reference pictures or from any CAD program.
- No rule may look at a file name, case name or part name.
- The timeline must still never reset, and the mold's state on screen must still hold across rebuilds. Prove it again after your changes (read back the playhead and a piece's position before and after adding a piece).
- Say what does not work and what you did not check. Pictures of each check go in `prometheus/reports/` as `round2b-*.jpg`.

Your final message: fifteen lines at most. What is in, what is not, what you did not check, and which palette you would pick.
