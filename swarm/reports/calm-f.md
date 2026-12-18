# Report: calm-f (window, CALM look)

Folder: `swarm/windows/calm-f/` (open `index.html?result=../../samples/pair`; also `&part=1`, `&open=0.5`).
Dark viewport, faint grid, Fusion-like timeline bar, every icon drawn by hand, no libraries.

## window.prometheus functions
`ready` (promise), `load(folder)`, `state()`, `setPart(index|name)`, `nextPart()`, `prevPart()`, `setOpening(0..1)`, `opening()`, `openTo(pieceName)`, `step(+1|-1)`, `play()`, `pause()`, `setView('top'|'bottom'|'front'|'back'|'left'|'right'|'iso'|'pull'|'home'|[x,y,z], {animate, fit})`, `home()`, `fit()`, `highlight(name|null)`, `section(false|true|'x'|'y'|'z'|'pull'|[n]|{normal,offset,flip})`, `setStyle('auto'|'glass'|'solid')`, `lastClick()` (part, point, face normal, face id), `marks()`, `mark({point,normal,keep})`, `clearMarks()`, `clickAt(x,y)`, `say(text)`, `on/off(event, fn)` (events: load, part, opening, click; also posted to a parent window), `screenshot()`.

## The nine requirements (all checked in a real browser, all four samples unless noted)
1. Show a result folder: works. lid, spout, ring and pair load from `?result=` and from `load()`.
2. Orbit, pan, zoom, axes marker with home: works (real mouse drag, wheel, axes click, H key).
3. Part switcher: works (cards with thumbnails and caught badge, arrows, `[` `]`). The view glides to the new part. Timeline is not touched.
4. Piece list: works. Colour, name, pull direction; caught lumps in red; hover and click highlight.
5. Timeline: works. Dragged with the mouse, stepped with arrow keys, play/pause. Step marks are labelled ("cavity opens", "core opens"). Checked the three hard requirements:
   (a) after a drag to 0.748, a row click, an orbit, a cut-axis change and a part switch the value was still 0.748; same after face clicks and cut on/off;
   (b) clicks on moved cavity/core/part landed on the right body (real clicks, and a 60-point sweep through a section); the opening was unchanged;
   (c) the view was identical (compared the numbers) before and after clicks, marking, cutting and highlighting. It moves only on part switch, home, axes click or the user's own orbit/zoom.
6. Section cut: works. Cut faces are filled in the piece colour with a fine hatch; slider, axis X/Y/Z/Pull, flip. Checked by eye on lid, ring and spout.
7. Click a face to mark it: works; the face is lit and `lastClick()` returns part, point, normal, face id, and the opening at the time.
8. One line of text: works ("Face marked on lid, facing 0, -0.73, 0.69.").
9. Drivable: every function above was called from the page's JavaScript on all four samples with no errors. I did not test the postMessage route to a parent window.

## What I changed
Only `pm-mesh.js`: hair-thin triangles now borrow a neighbour's direction and cracks in the mesh no longer count as edges. Everything else was already working.

## What is left
- The sample cavity and core meshes (ring, spout) have small cracks in their top faces. They show as thin dark lines. They are in the engine output (the meshes are not watertight there), not edge drawing. I could not heal them in the window.
- Clicking the faint (ghost) other part switches to it, which moves the view. Deliberate, but you may want it off.
- Loading a new result keeps the current timeline value. Narrow phone-width layout was not tested.
