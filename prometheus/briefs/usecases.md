# Brief: the owner's two real cases, end to end through the tools (id `usecases`)

Read `prometheus/CONTRACT.md`, `prometheus/TOOLS.md`, `prometheus/briefs/chosen-slider.md`, `prometheus/briefs/order.md` and the last sections of `prometheus/reports/engine.md` and `app.md` first. You write only `prometheus/demo/usecases/` (new) and `prometheus/reports/usecases.md` (new). You change no code. Write the report early and keep it true.

## Why

The owner is a product engineer who talks to an agent; the agent drives the app's tools; the window shows the result. He gave two cases he really needs. Nobody has yet run both from start to finish the way he would, in his order, and written down every place where the tools get in the way. That is this job: play the agent for an engineer who decides everything, and be honest about the friction.

The app never decides. Where his description gives a decision, use it. Where it does not, write down the choice you had to make and that he did not make it.

## Case 1: a box with no draft on its walls

His words: "In a box like this, sometimes you want to try and avoid draft angles, because draft angles sometimes look weird. So even for the looks of it, what you do is you do molds on all 4 sides and molds on the bottom and 1 center cavity."

Part: `examples/skew-sliders.step`, pull 0 0 1. A slider straight out of each of the four outer walls, the two angled holes freed their proved way, the bottom and the centre as the two halves, then an order he might ask for (try at least: the walls first, then the top; and the top first), using `step` and `set_step`.

## Case 2: an end cap with a core that collapses

His words: "Sometimes there are features on the inside, especially with the circular, but it's not possible to get the features inside without having a center pin and sliding it inside."

His drawing: `C:\Users\<user>\.claude\projects\C--Users-<user>-Documents-prometheus\<session>\tool-results\image-08142a9485fbf38c5588bd0fb2d6115ef3f478c84c644fd7f630bc520c5467cd.png`. Its six steps: closed; a side core retracts from a window in the wall; cavity halves A and B open sideways; the centre pin withdraws along the axis; five narrow core segments collapse inward and withdraw; five wide segments collapse inward and withdraw.

Make a part that matches the drawing as closely as you can (a round end cap, a window in its wall, features inside the bore that cannot come out without the pin leaving first) with a script in the style of `swarm/hard-parts/hard-f/make_parts.py`, using the CAD library already installed. No downloads. Then drive the tools to follow the drawing's order exactly, step by step. Where the tools cannot follow the drawing, stop at that step, say precisely what is missing (the tool, the decision form, the judge's rule), and carry on with the nearest thing that is honest.

## How to drive

Start your own copy of the app on port 8773 with its own `--home`, and use only the doors an agent has: `prometheus/tool.py` or `POST /tool/<name>`. No reaching into the engine. After each step save nothing by hand: the app writes `session.json` itself.

## What to hand over

- `prometheus/demo/usecases/box/` and `prometheus/demo/usecases/endcap/`: the STEP file (and for the end cap, the script that made it), the final `session.json` copied from your session, and `steps.md`: for each step, the sentence the engineer would say, the tool call that answered it, and the app's first sentence back.
- `prometheus/reports/usecases.md`: for each step of each case, seconds and the strict judge's verdict on the result at that step (`python swarm/judge/strict.py check <folder> <job.json>`); then **the friction list**, worst first: a decision he could not express, a sentence that would confuse him or cannot be read aloud, a step that was slow, anything the app chose by itself, a name that changed under him, an answer that was wrong. For each: what happened, what he would have expected, and the smallest change that would fix it. Then what you did not check.

## Rules

- Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Stop only programs you started.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Do not edit the engine, the app, the window or the judge. Other builders are working in them. Other builders also share this machine, so timings are noisy: say so.
