# Report: window "new-f" (new, AI-era look)

Files: `swarm/windows/new-f/` (index.html, window.js, style.css, demo/). Open with `index.html?result=../../samples/pair`.
Extra address options: `open=0.6` (start opening), `cut=1`, `part=ring`, `watch=1`, `raf=timer` (test browsers that fire no animation frames).

## window.prometheus
load(url,{part,fit,quiet}), reload, watch(on), parts(), setPart(nameOrIndex), nextPart, prevPart,
opening(), setOpening(t,{glide}), steps(), goToStep(indexOrName), play, pause, playing,
setView(dir|'home'|'pull'|'side'|'top'|'front'..., up, {instant,fit}), home, view(),
highlight(name|null), section(true|false|{normal,offset,point}) / section() to read,
lastClick(), marks(), clearMarks(), point([x,y,z],label,normal) / point(null), say(text), glass('auto'|'all'|'none'),
state(), on(event,fn), off, pickAt(x,y), clickAt(x,y), refresh(), whereIs([x,y,z]).
Also answers postMessage calls: `{prometheus:'setOpening', args:[0.5], id:1}`.

## The nine requirements (all checked in the built-in browser unless noted)
1. Show a result folder: works. Loaded lid, spout, ring, pair; a bad path gives a readable line and keeps the old model. Checked.
2. Orbit, pan, zoom, axes marker with home: orbit by mouse drag and home/axes ticks checked; pan and wheel zoom are coded but I did not exercise them.
3. Part switcher: works (thumbnail strip, arrows, keys [ ] and 1-9, API). The opening stays where it was and the view moves to the new part. Checked with pair.
4. Piece list: works, colour, name, direction arrow drawn from the current viewpoint, caught lumps in red; hover/click outlines the piece. Checked.
5. Timeline: drag, step buttons, step marks ("cavity out", "core out"), play checked. Requirement (a): dragged to 0.20, then clicked the list, the part, a moved piece, orbited, switched part, toggled the cut: the opening never changed (API read-back). (b): clicks on moved pieces land correctly (clicked a moved cavity and got cavity with correct moved and closed-position points); clicks on the cut face report the piece. (c): the view is not touched by timeline, clicks or cut (compared view() before and after); fit includes every piece's full travel. Checked.
6. Section cut: works, filled in piece colour (part hatched white, caught red), outline drawn from real intersection, depth slider, API normal/offset/point. Checked visually on lid/pair/spout/ring.
7. Click a face to mark it: works (letter pin, face patch tinted, click again unmarks); lastClick() gives part, point, normal, face, angle to pull. Checked.
8. One line of text: works for loading, parts, marks, pieces, timeline stops.
9. window.prometheus: every function above was called from the page script; all returned sensibly.

## What I changed this session
Added the `raf=timer` test switch; goToStep and setOpening now update the sentence; the cut plane is nudged 0.0137 mm so it never lies exactly on a flat face (that left stray lines on the spout).

## Left / not checked
- Animation frames never fire in the built-in browser, so I tested play/steps with `raf=timer`; in a normal browser they use the usual frame callback (not seen by me).
- Pan, wheel zoom, touch pinch, and keyboard shortcuts were not exercised.
- The cut plane snaps to the axis nearest the viewer on switch-on; it does not follow later orbiting (by design).
- Ghost of the other part is not clipped by the cut.
- Only tried an 800x600 pane; larger sizes not looked at.
