# Brief: how caught steel is shown (four options, one agent each)

Read `swarm/CONTRACT.md`, `prometheus/CONTRACT.md`, `prometheus/TOOLS.md` and the section "Owner's comments, first round" of `prometheus/reports/look.md` first. Your option and your letter are in the message that sent you here.

## What the owner said

He has been using the window and likes it. Then:

> "I do like the label and the information and the cavity and everything. In terms of the caught, I think there's a better way to do it. I want you to swarm some things where I can see different options on how we're going to see the caught. I do think it's an important feature. I just want to isolate the difference between the label of the cavity and the lifters, etc., which I do like, as opposed to the caught. Maybe we can reference like Siemens, or I want to see different options."

So: the name tags on the cavity, core, sliders and lifters stay exactly as they are. Caught steel is a different kind of thing and should not look like one more tagged piece. Today a caught lump is a red body with a red tag, a red row in the parts bar and a red square on the timeline. He wants to see other ways.

Caught steel is the product's most important message: it is the tool saying "this cannot come out as you have it". A good answer makes three things plain at a glance, in this order:

1. **Where** it is on the part.
2. **Why** it is caught: what holds it (part above and below along the pull, closed in on all sides, and so on). The engine's `note` says this in words.
3. **Whether there is a way out**, and which. A lump with a proved way out (`ways` not empty) is a decision waiting to be made. A lump with none is a real problem with the part. Those two must not look the same.

The Siemens reference: mold tools such as NX show undercuts by colouring the part itself by region (faces the cavity forms, faces the core forms, undercut faces), with a small legend. Take the idea if your option calls for it. Copy no artwork.

## Rules

- You own one folder: `prometheus/window/caught/<your letter>/`. Start by copying the current window (`prometheus/window/index.html`, `style.css`, `app.js`, `pm-gl.js`, `pm-mesh.js`) into it, then change only your copy. The app already serves it at `/caught/<your letter>/`.
- Do not change `app.py`, the engine, the main window or another option's folder. Anything you need that the app does not send, work out in the page from `mold.json` and the STL files. If the app would have to change for your option to be real, say so in your report.
- Everything else in the window keeps working: the timeline and its rules, the parts bar, the switcher, hover cards on pieces, section, labels on pieces, the bridge.
- Run your own copy of the app from this worktree on the port given in your message, with its own `--home` folder under `prometheus/scratch/`, and open `http://127.0.0.1:<port>/caught/<your letter>/` in the built-in Browser pane tools in your own tab. Never touch port 8765 or any tool named `mcp__prometheus__*`: those are the owner's. Stop what you start and close your tab.
- Plain HTML, CSS and JavaScript. No libraries, no downloads, no git commit. Draw your own icons.
- Drawing must not depend on animation frames firing. Nothing may get noticeably slower.
- Keep it to one clear idea, done well. About twenty-five minutes of work.

## Test on these

Open `prometheus/demo/assembly.step`, set each part's pull from `prometheus/demo/assembly.json`, and look at:

- `HookRing:1`: six lumps, each with a lifter as its way out.
- `SkewBody:1`: two lumps in angled holes, each with a slider.
- `LipCup:1`: one big ring of caught steel under a lip.
- `RibPlate:1`: a speck of 0.038 mm3. It must not be lost and must not shout.
- `swarm/hard-parts/hard-f/parts/closed-pocket.step`, pull 0 0 1: a sealed pocket, 1000 mm3, with no way out at all.

Also with one lump freed and one still caught, and with the mold part-way open.

## Hand in

- Your folder.
- Five or six pictures as `prometheus/reports/caught-<your letter>-*.jpg`.
- `prometheus/reports/caught-<your letter>.md`, written early and kept current: the idea in two sentences, how it answers where, why and whether there is a way out, what it costs (anything slower, anything the app would need to send), what does not work, what you did not check. Under half a page.
