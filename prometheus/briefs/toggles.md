# Brief: the way out is a conversation; toggles; score words he can read (id `toggles`)

Read the top sections of `prometheus/reports/look.md` and `prometheus/briefs/score.md` first. You own the main window files in `prometheus/window/`, and in `prometheus/app.py` and `prometheus/TOOLS.md` only the arguments of the `view` tool (Part D). Add a section "Toggles and the way out" at the top of `prometheus/reports/look.md`, pictures as `prometheus/reports/toggles-*.jpg`. Write the report early.

## What the owner said, after using the score rows and the section

> "Let's do the way out … that is going to be a discussion. Don't just have an engine that solves that, because right now I'm just seeing information, plus X, plus Z, plus Y … things that are not going to help me make the decision. I feel like the way out is a decision that me and the agent has to talk. So I don't know if I would do the UI."
> "I can't see the body anymore. So it's almost like I don't even understand how to do it. So maybe a way I could toggle the mode on and off. … Oh, there it is."
> "What we proved here is we need a way to toggle some things. There is already a way to toggle some things off."
> "I'm not sure if I understand what plain means. Maybe that's just a vocabulary we have to define. … What is hard, clever against clever?"
> "Colour: I do like the way it is."

He also said he liked seeing a way out played on the model. So the picture of a way out is welcome when he asks for it; the axis words and the engine offering answers unasked are not.

## Part A: the way out leaves the screen unless asked for

- With the new **Ways** switch off (the default), nothing on screen names or draws an engine's way out: no green chips, no "PROVED WAY OUT" block in an opened row, no green arrow on the model, no "way out:" line in the hover card, no axis words such as "+X 20°" anywhere in the issue list or cards.
- What stays, because it is about the problem and not the answer: the pin, the stripes on the faces that hold the steel, the lines for what holds it along the pull, the size, the score, and the facts under an opened row.
- Reword any fact that leaks an answer or an axis code into words about the part. "It takes two moves: a step, then the pull" can stay. "lifter +Y 30°, then +Z" cannot. If a fact's text comes from the engine with axis words in it, show it only with Ways on, and list those texts in the report so the engine side can reword them.
- With **Ways** on, everything about ways shows as it does today (chips, arrow, the resting preview).
- The agent must be able to show one way on the model while they talk, with Ways off: see Part D.

## Part B: switches beside Labels

A consistent row of pills in the style of the existing Labels pill, each with a key, each remembered across a reload:

- **Labels** (exists).
- **Issues**: everything about caught steel on the model and the issue list (pins, stripes, hold lines, the list). On by default.
- **Ways**: Part A. Off by default.

- **All parts**: he asked for this in a later message: "I do like the one by one, but maybe a button somewhere where I could see everything together." Off (the default) is today's view, one part at a time. On shows every part of the file together where it sits in the assembly, each with its tooling, as the window did before the one-at-a-time change. The part switcher and the parts bar still say which part the tools and the timeline act on, and that part reads as the current one (the others a little quieter). Switching it on or off never moves the timeline or the camera, except that "fit" may reframe if he presses it.

Keep it to these four. Say in the report what else you would have made a switch and why you did not.

## Part C: never lose the body without a way back

Find what he hit: after clicking an issue, a marker or a chip, the part itself was no longer visible, and he did not know how to get it back until he stumbled on it. Reproduce it, say exactly what it was, and fix it so that:

- picking something never hides the part entirely unless he asked to hide it;
- whenever anything is hidden or picked out, one small chip says so in plain words ("Showing only issue 2") with a one-click "show all", and Esc does the same;
- the chip goes away when nothing is hidden.

## Part D: the `view` tool carries what the window can now do

In `prometheus/app.py` and `TOOLS.md`, only the `view` tool:

- `show_way`: `{issue or lump name, way number}` plays that way's preview on the model once (or holds it until `show_way: "off"`), whatever the Ways switch says. This is how the agent shows an option during the conversation.
- `ways`, `issues`, `labels`: `true` or `false`, the three switches.
- The section words the section report listed as missing: `across` and `face` as words, and `section_turn`, `section_push`, `section_flip`.
- A caught lump can be named as "issue 2" as well as "caught-2" wherever `view` takes a name.

Nothing else in `app.py` changes. Run the app's safety checks again (own JSON 200, foreign Origin and Host 403, non-JSON 415, path escape 404).

## Part E: score words he can read

The engine's band codes stay as they are. The window shows its own words from one small table at the top of `app.js`, so they can be changed in a minute:

| Code | Shown | Meaning, on hover of the number or the word |
|---|---|---|
| `plain` | Routine | One ordinary slider or lifter frees all of it. |
| `clever` | Needs care | There is a way, but it frees only part, or the steel is thin, or the travel is long. |
| `hard` | Several pieces | No single piece frees it. It would take pieces working together, or a change. |
| `break` | Break it up | Nothing gets it out. Split the part or change the feature. |

The row stays as short as it is now. The meaning shows on hover and at the top of an opened row.

## Checks

The ring, the box (one lump freed, one caught) and the lip cup, with Ways off and on, Issues off and on; a picture of each. All parts on and off on the nine-part demo (`prometheus/demo/assembly.step`, pulls in `assembly.json`), with a picture of each. Search the page text with Ways off for "+X", "+Y", "+Z", "−X", "−Y", "−Z" inside the issue list and hover cards: none. `show_way` through the `view` tool with Ways off. The case from Part C before and after. The timeline and a piece's position before and after each switch (they must not move). What you did not check.

## Rules

- Your test app runs on port 8771 with its own `--home`. Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Ports 8772 to 8777 belong to others. Your own browser tab only, closed when done. Stop only programs you started.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push. Keep CRLF line endings.
- Leave alone what he approved: colours, tags, hover cards' layout, the parts bar, the timeline, the globe, the section.
