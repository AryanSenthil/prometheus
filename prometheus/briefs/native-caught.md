# Brief: the caught view, piece colours, name tags and showing a way, in the native window (id `native-d`)

Read `prometheus/briefs/native-common.md` first: it holds the rules, the ports and what all three jobs
share. Your files: `prometheus/native/src/modules/caught*.{cpp,h}`. Report: `prometheus/reports/native-d.md`.

You make the model itself read the way the owner approved it in the browser. Port it from
`prometheus/window/` (`app.js`, `pm-gl.js`, `style.css`); do not redesign it. Background:
`prometheus/briefs/caught.md`, `caught-colours.md`, `names.md`, `toggles.md`, `score.md`, and `look.md`.

## What to build, in this order

1. **Piece colours.** The browser's colouring rule, ported as one function: cavity blue, core teal, sliders
   along purple to pink, lifters indigo, pins and the rest as the browser has them; touching pieces never
   share a colour; red is never used for anything but caught steel. Use the `shown()` hook and
   `MeshPrs::setColour`; do not edit `scene.cpp` for this.
2. **The caught view** (the one he chose: view C with A's stripes and B's lines): the caught steel in red,
   stripes on the faces of the part that hold it, lines for what holds it along the pull, and a numbered pin
   per issue on the model. All of it follows the Issues switch (`state.issues`). Picking an issue (from the
   list, another job, through `state.highlighted` / `state.hidden`) reads on the model as in the browser,
   and the part is never lost from view without the chip saying so.
3. **Name tags** (the Labels switch): a small tag per body with a thin leader to it, as approved (he called
   the labels "friction-proof"): the name, and for a moving piece its direction in words. Tags follow the
   model while it turns, never overlap each other, stay off the panels (`state.covered`), and cost nothing
   when the camera is still. Draw them on ImGui's background draw list so panels sit above them.
4. **Hover cards** on a body: the approved card (name, kind, what it forms, direction in words, travel; for
   caught steel the size, the score and the band's word). With Ways off nothing in a card names an engine's
   way out or an axis code.
5. **Showing a way** (second priority, after 1 to 4 are solid): the `view` tool's `show_way` plays one way's
   preview on the model once or holds it until `"off"`, whatever the Ways switch says; with the Ways switch
   on, ways show as they do in the browser (green, the resting preview). This is how the agent shows an
   option during the conversation.

## Done means

- Pictures in the native window beside the browser window on the same session: the nine-part demo one part
  at a time and with All parts on, the owner's box, the end cap, and a part with caught steel (the ring, the
  lip cup) with Issues on and off, Labels on and off, a hover card on a slider and on a caught lump.
- A check, by program, that no two touching pieces got the same colour on those sessions, and that nothing
  but caught steel is red.
- Tags: turn the model through a full circle with `--spin` and show they never overlap and never sit on a
  panel; the frame times with tags on and off.
- `show_way` through the `view` tool with Ways off: request, answer and picture; then `"off"`.
- The camera and the timeline never move when a switch flips or a way is shown.
- Frame times before and after, per the common brief.
- A clean build and the quick self-check.
