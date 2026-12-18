# Brief: the window

Your folder: `swarm/windows/<look>-<your-id>/`. Deliver `index.html` with plain CSS and JavaScript beside it. No libraries, no build step, nothing loaded from the internet. WebGL2 is fine.

The window is not an app someone operates. The engineer talks to an AI agent. The window shows the tooling concept and lets both sides point. It should look like a finished product by promising very little: the model fills it and everything else stays quiet.

It must do these things:

1. **Show a result folder.** Load `mold.json` and its STL meshes (format in `swarm/CONTRACT.md`). Samples are in `swarm/samples/` (`lid`, `spout`, `ring`, and `pair`, which holds two parts). Read the folder from the address, for example `index.html?result=../../samples/pair`.
2. **Orbit, pan, zoom, and an axes marker** in a corner that shows which way is up and has a home button.
3. **A part switcher.** A file can hold several parts. Stepping to the next part moves the whole view to that part and its tooling. The owner's favourite control. Make it good.
4. **A short list of the current part's pieces**: a colour, a name, and which way it pulls. Caught lumps are in the same list, in red. No folders and no tree.
5. **A timeline for the opening.** This is the main control, in the spirit of the timeline in Autodesk Fusion. The engineer drags it and the pieces leave in the listed order along their moves. Mark each step on it (for example "slider 1 out", "cavity opens") so they can go piece by piece. Play is only the timeline moving by itself. Three hard requirements from the owner: (a) the timeline stays exactly where it was put, and nothing else the engineer does (clicking a face, a piece, the list, switching a section on, turning the view) may move or reset it; (b) at any timeline position the model is a still model they can orbit, cut and click on, with clicks landing correctly on moved pieces; (c) pieces stay in view the whole time and the view never jumps or re-zooms by itself. An earlier version lost the animation whenever something was clicked, and the owner hated that.
6. **A section cut** with the cut faces filled in each piece's colour, so steel reads as solid.
7. **Click a face of the part** to mark it, and make that click available to an outside agent.
8. **One line of text** saying what just happened, for example "Pull set. Six lumps caught."
9. **Be drivable from outside.** Put a small object on `window.prometheus` with functions an agent bridge can call: load a result, switch part, set the opening from 0 to 1, play, set the view direction, highlight a piece, cut a section, and read the last clicked face (which part, the point, and the direction of the face there). List them at the top of your report.

It must look like engineering: solid pieces with one colour per job, crisp real edges (not the triangle lines of the mesh), the part always visible. A good default is pieces solid when the mold is open and see-through while it is closed.

To check your work, serve the `swarm` folder with `C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe -m http.server <a free port>` and open your page. Stop the server when you finish.

Your look is named in your task. Follow it and commit to it: three different looks are being built and the owner picks by eye.
