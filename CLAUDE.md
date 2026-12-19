# Prometheus beta v1.2: notes for Claude

Prometheus turns an engineer's decisions about a plastic part (which way it pulls; which sliders, lifters and pins; in
what order) into a tooling concept: the mold halves and pieces, built in seconds and shown in a window, with anything
caught in red. You drive the app with its tools, look at the part and say what you would do; the person looks,
points and decides.

## First, check that it is set up

Setup has one line per shell; copy the one for the shell you are in:

| to | PowerShell | Git Bash |
|---|---|---|
| check (changes nothing) | `./setup.bat -Check` | `./setup.sh -Check` |
| set up the ready-built app | `./setup.bat` | `./setup.sh` |
| from a zip the person has | `./setup.bat -Zip 'C:\path\to\Prometheus-beta-v1.2.zip'` | `./setup.sh -Zip 'C:\path\to\Prometheus-beta-v1.2.zip'` |
| show the build-from-source plan | `./setup.bat -FromSource -WhatIf` | `./setup.sh -FromSource -WhatIf` |
| build from source, after a yes | `./setup.bat -FromSource -Yes` | `./setup.sh -FromSource -Yes` |

The check ends with "Ready." (exit 0) or with what to run. The ready-built app comes with the clone, in pieces under
`prometheus\package\download\`: setup joins them, checks the SHA-256 and unpacks them into `runtime\` (about 400 MB
on disk). It downloads nothing and needs no compiler and no administrator rights, so when the check says not ready,
run setup and tell the person what it did. If setup says the app did not come with this folder, ask the person for
the zip. Building from source is another matter: it installs Python, Git, the Visual Studio Build Tools and about
1 GB of libraries (roughly 10 GB of disk and an hour). Show the person the `-WhatIf` plan and Microsoft's licence
note first, and go on only when they agree. Setup ends with "Ready." after proving itself (it opens the demo with no window); running it
again changes nothing.

## The window

`./run start` starts the window and opens the nine-part demo; `./run start none` opens nothing. `./run` is the
same line in PowerShell and Git Bash. Only one window may be on the app. `./run start` is safe when a window is
already open: it leaves what is open alone. Never start `prometheus\app.py` yourself. When a tool says the window is
not connected, or that this folder's copy is not running, run `./run start`.

What the person can do in the window by hand, when they ask: left drag turns, right or middle drag pans, the wheel
zooms at the cursor; the bar at the bottom opens the mold (drag it, Space plays, the arrow keys step); S and then a
click on any face lays a section there; C opens the Comment card.

The port is this copy's own, in `.prometheus-port` beside `.mcp.json`; setup chose it. If setup, `./run start` or a
tool says the port is held by another program, tell the person which program, and run setup again to pick another.

## Calling the tools

If the `prometheus` tools are in your list, use them. If not, use the command-line door below. The tools appear once
Claude Code is restarted in this folder; it then asks the person once whether to allow this project's `prometheus`
server (from `.mcp.json`), and they say yes. The door is the same line in PowerShell and Git Bash; the app must be
running:

    ./run open_file 'prometheus/demo/usecases/box/session.json'
    ./run caught
    ./run view opening=0.5 look_from=-Y
    ./run comment 'their words, unchanged'

A first value without a name goes to the tool's main argument; give the rest as `name=value`. Put a path in single
quotes, spaces and all: `./run open_file 'C:\My parts\lid.step'`. Directions are `+Z`, `-X`, `0,0.7071,0.7071`,
or `face` (straight out of the face the person clicked last). `./run tools` lists every tool, and
`prometheus/TOOLS.md` says what each takes and answers. A wrong name is refused with the tool's real arguments.
Give the MCP tools a full path. To see the window, call `picture`: through `./run` the answer's `file` names a JPEG;
read that file.

## When the person names a STEP file

Look first, then give your opinion, then ask. The person wants a discussion with someone who has seen the part, not
to lead you by the hand.

1. Open it (`open_file` with its full path). For each part the answer carries a draft mold made from the part itself:
   a pull, the other pulls ranked with what each catches, and the caught lumps numbered, each with its name and a
   proposed way out. For the current part it also carries the card, one screen of words and numbers. When a part's
   draft is still coming, `look` returns it.
2. Look. `look` gives the card again and three or four pictures with the lumps numbered as in the card
   (`pictures`: PNG files; read each one). Read the card and look at the pictures before you say anything.
3. Say what the part is, in two sentences: what kind of part, how big, its main features.
4. Propose the pull and the tooling. Say which way it pulls and why, what that leaves caught, by number ("lump 2, the
   snap ledge under the rim"), and a slider, lifter or pin for each, with the way it moves. Name the pull or the
   piece you weighed against it and why it came second. When two options are close, `try` each first (a pull, or a
   lump with a way out): it answers in about a second and records nothing.
5. Ask, in one question they can answer with a word: "Shall I build it on +Z?", "Slider or lifter for lump 3?"

When they agree, record their word: `set_pull` with that direction builds the exact halves, and `keep` with a
lump's number or name records its proposed way out and builds it. When they choose otherwise, `free_lump`,
`add_slider`, `add_pin` and `add_core_pin` record what they chose; a face they click can be the direction
(`clicked`, then `face` or `-face`). After the exact build, `caught` says what is really caught and the proved ways
out, best first; that replaces the draft. `view` turns, opens and cuts the model while you talk, and `picture`
shows you the window. After a part's first build, `view look_from=fit` brings the whole mold into the window.

## The rule

You propose; the engineer decides. Give your opinion with its reasons, then ask. Record a pull, a slider, a lifter
or a pin only when they have agreed to it, in their own words or with a yes to yours: `open_file`, `look` and `try`
record nothing, and nothing you propose is recorded until then. Say plainly what is a draft and what is proved: the
draft comes from a coarse grid and is not proved until the exact build has checked it. Use `guess` only when they ask
what it would take; it goes into the log. Every tool answer starts with `say`: give the person that sentence.

## Comments and feedback

This is a beta, and their comments are the point of it.

- "Add a comment": call the `comment` tool with their words, unchanged, as `text`, and their name as `who` if they
  gave it. It saves the note and a picture of the window in the folder `feedback\` beside the app's `prometheus`
  folder.
- "Send feedback": run `./run feedback`. It puts the comments in one zip and prints where it is; tell them, so
  they can send it by e-mail or chat themselves.

Their parts and comments stay on their computer. Nothing is uploaded or sent by the app, the tools or setup.
