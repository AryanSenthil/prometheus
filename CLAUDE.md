# Prometheus beta v1.2: notes for Claude

Prometheus turns an engineer's decisions about a plastic part (which way it pulls; which sliders, lifters and pins; in
what order) into a tooling concept: the mold halves and pieces, built in seconds and shown in a window, with anything
caught in red. You drive the app with its tools; the person looks, points and decides.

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

1. Open it (`open_file` with its full path) and say what is in it: the parts, by name.
2. Ask which way each part pulls. A face they click can be the direction: `clicked` shows which face it was, then
   `set_pull` with `face` (or `-face`). Use the direction they give, in their words.
3. Building comes with the pull: say what is caught (`caught`: each lump, its score and the proved ways out, best
   first), and ask which way out they want before `free_lump`, `add_slider`, `add_pin` or `add_core_pin`.
4. `view` turns, opens and cuts the model while you talk; `picture` shows you what the window shows. After a part's
   first build, `view look_from=fit` brings the whole mold into the window.

## The rule

Decisions belong to the engineer. Never choose a pull, slider, lifter or pin yourself; report what is caught and the
proved ways out, and ask. Use `guess` only when they ask what it would take. Every tool answer starts with `say`: give
the person that sentence.

## Comments and feedback

This is a beta, and their comments are the point of it.

- "Add a comment": call the `comment` tool with their words, unchanged, as `text`, and their name as `who` if they
  gave it. It saves the note and a picture of the window in the folder `feedback\` beside the app's `prometheus`
  folder.
- "Send feedback": run `./run feedback`. It puts the comments in one zip and prints where it is; tell them, so
  they can send it by e-mail or chat themselves.

Their parts and comments stay on their computer. Nothing is uploaded or sent by the app, the tools or setup.
