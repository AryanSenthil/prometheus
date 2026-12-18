# eng-f: the window, engineering look

Files: `swarm/windows/eng-f/` (index.html, app.js, gl.js, mesh.js, style.css). Open `index.html?result=../../samples/pair`. The previous agent's files were continued, not restarted. This pass tested every requirement in a real browser and made two small text fixes.

## window.prometheus
`load(folder)`, `part(n|name)`, `next()`, `previous()`, `opening(t, [part])`, `step(n)`, `play()`, `pause()`, `view(dir|'home'|'top'|'front'|'pull'...)`, `home()`, `highlight(name|null)`, `section(true|false|'x'|'y'|'z'|'pull'|{normal,offset,point,depth,flip})`, `steel('auto'|'solid'|'glass')`, `lastClick()`, `marks()`, `clearMarks()`, `say(text)`, `state()`, `on(event, fn)`. The same calls also work through `postMessage` from a frame. Events: click, opening, part, play, load. Every function was called from the page console and returned sensible values.

## The nine requirements (all checked in a browser, samples lid, spout, ring, pair)
1. Show a result folder: works. All four samples load, there were no console errors, and a missing mesh is reported in the text line.
2. Orbit, pan, zoom, axes marker, home: works. I tested orbit by dragging, the home button and the axes marker. I did not test pan or the wheel by hand.
3. Part switcher: works. Chips with thumbnails, arrows, keys `[` `]` and 1 to 9. Each part keeps its own opening. The view direction stays and only the framing moves over to the new part.
4. Piece list: works. Colour, name, pull arrow that follows the view, caught lumps in red. Hover and click highlight the piece.
5. Timeline: works. Step marks with labels, dragging, click on a step, previous and next step, play. After a drag, a piece click, a face click, a list click, toggling the section, changing the steel mode, home and orbit, the opening was unchanged (0.75 stayed 0.75, 0.187 stayed 0.187). Clicks on moved pieces return the point in the STEP file's own coordinates (checked: the shown position minus the piece's offset matches the move). The view never changed by itself, apart from the flight when switching parts.
6. Section cut: works. The cut faces are filled in each piece's colour with hatching, on moved pieces too. It follows the opening, and clicking a cut face reports the piece with `onSection: true`.
7. Click a face to mark it: works. A numbered pin, a second click removes it, and `lastClick()` returns part, point, normal, face and opening.
8. One line of text: works.
9. Drivable from outside: works, see the list above.

## Changed in this pass
Normals and directions now read "0, 0.71, 0.71" instead of "0 .71 .71". The line for a clicked piece no longer says "cavity: cavity".

## What is left
- Pan by drag and the mouse wheel were not exercised by hand, only read in the code.
- `view('pull')` looks along the negative pull (from the cavity side). That is my reading of "look along"; the owner may prefer the opposite.
- The cut face of the plastic part is a dim olive grey, not very bright. Only the steel pieces are in a vivid colour.
- Picking uses a simple raycast against the triangles. I did not test it on a very large mesh.
- Not checked: touch gestures, or a window smaller than 800 px wide.
