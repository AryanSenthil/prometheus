# Brief: panels, switches, issue list and timeline, in the native window (id `native-c`)

Read `prometheus/briefs/native-common.md` first: it holds the rules, the ports and what all three jobs
share. Your files: `prometheus/native/src/modules/panels*.{cpp,h}`. Report: `prometheus/reports/native-c.md`.

The skeleton draws only a thin layer (a file name, a plain slider, a status line). You replace it with the
window the owner approved in the browser (`state.panels.replacesThinLayer`). Port it from
`prometheus/window/` (`index.html`, `style.css`, `app.js`); do not redesign it. Background:
`prometheus/briefs/toggles.md`, `look.md`, `names.md`, `score.md`, `order.md`.

## What to build, in this order

1. **The frame of the window.** The top bar with the file and the part switcher (and `[` `]`), the words
   line (what the tool last said), the "what is hidden" chip ("Showing only issue 2", one click or Esc shows
   all; gone when nothing is hidden). Set `state.covered` every frame so fit, home and turning use the free
   space.
2. **The four switches** as pills with their keys, each remembered between runs (a small settings file
   beside the exe or under the user's app data, your choice; say which): Labels (L), Issues (I, on), Ways
   (W, off), All parts (A, off). They only set the shared state and call `scene->refresh()`; drawing what
   they switch belongs to the other jobs.
3. **The parts bar** (the components list): every part of the file with its bodies under it, the current one
   marked, click to switch (`App::setPart`), the eye to hide and show a body, hover lights the body on the
   model and the other way round.
4. **The timeline**, Fusion-style, as approved: one step per decision in the order the mold opens, each with
   its own drawn icon and short name, detail on hover, a playhead he can drag, the arrow keys step it, it
   never resets when a new result arrives, and the pieces follow it (`App::setOpening`, `glideTo`, `stepBy`;
   the position rule is already in `timeline.*`). Dragging it must feel exact: the playhead stays under the
   cursor.
5. **The issue list** with the demolding score: one short row per caught lump (name, size, score, the band's
   word), the meaning on hover, an opened row shows the facts. Click a row picks the lump out on the model.
   With Ways off, nothing in the list names an engine's way out or an axis code.
6. **The faint globe**: a small quiet sign of which way is up and where X, Y, Z point, turning with the
   camera; a click on an axis end looks from there. No orbit buttons.
7. Keys as in the browser for everything you own. Esc order: first close what is open, then show all.

## Done means

- Pictures of the nine-part demo, the owner's box and the end cap in the native window beside the browser
  window on the same session: the frame, the parts bar, the switches, the timeline closed, half way and
  open, the issue list closed and with a row opened, the hidden chip, the globe.
- Each switch through the `view` tool (`labels`, `issues`, `ways`, `all_parts`) and by key: state before and
  after. The timeline position and the camera never move when a switch flips.
- A new result arriving (call a tool that rebuilds) leaves the timeline where it was.
- A drag that starts on the model and crosses a panel keeps turning; a drag that starts on a panel does not
  move the model; the wheel over a list scrolls the list and over the model zooms.
- With the window at 1280 by 720 and at 2560 by 1440, and at 100% and 150% scaling, nothing overlaps or
  falls off screen.
- Frame times before and after, per the common brief.
- A clean build and the quick self-check.
