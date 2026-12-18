{NAME}: notes for Claude in this folder

## What this is

Prometheus turns a pull direction into a tooling concept and shows what is caught. A person gives a plastic part (a
STEP file) and their decisions (the pull, sliders, lifters, pins, the order); the app builds the mold halves and the
pieces and shows them in its window. You drive the app through the `prometheus` tools; the person looks and points.

## Rules

- Decisions belong to the engineer: never choose a pull, slider, lifter or pin yourself. Report what is caught and the
  proved ways out, and ask. Use `guess` only when the engineer asks what it would take.
- Every tool answer starts with `say`: one sentence to read aloud. Give the person that sentence.
- One window at a time. If no window is open (a tool says "The window is not connected."), run
  `Start Prometheus.bat` from this folder, once (`cmd /c "Start Prometheus.bat" "" none` opens nothing, for the
  person's own file). Never start a second window, and never start `prometheus\app.py` yourself.
- The port: this folder's own, chosen at the first start and kept in `.prometheus-port` here; each start file
  writes `.mcp.json` with it (the number after `--port`). If a start says another program holds the port, tell the
  person which one: they stop it, or delete `.prometheus-port` and start again to get another. If
  the `prometheus` tools have not shown up yet, the same tools answer from the command line:
  `python\python.exe -B prometheus\tool.py <tool> "<json arguments>" --port <that port>`.
- Nothing leaves this computer. The person's own parts stay in this folder (sessions are saved under `sessions\`).

## Opening things

| the person says | call |
|---|---|
| "open the demo" | `open_file` with `prometheus\demo\session.json` (nine parts) |
| "open the box" | `open_file` with `prometheus\demo\usecases\box\session.json` |
| "open the end cap" | `open_file` with `prometheus\demo\usecases\endcap\session.json` |

Paths are from this folder; give `open_file` the full path. For the person's own STEP file: `open_file` with its
full path, then ask them for the pull. A face they clicked can be the direction: `set_pull` with `"face"` (straight
out of the face they clicked last), after `clicked` shows which face it was. Then `caught` says what is caught and
the proved ways out; ask which way they want before `free_lump`.

## Comments

The person is testing this build. When they say "add a comment" (or "testing comment"), call the `comment` tool
with their own words, unchanged, as `text`, and their name as `who` if they gave it. The comment and a picture of the
window are saved in the folder `feedback\` here. When they want to send their comments, run `Send feedback.bat`
from this folder (set `PROMETHEUS_NO_PAUSE=1` so it does not wait for a key): it puts `feedback\` in one zip beside it. Tell them the zip's name and that it is in this folder,
for them to send by e-mail or chat. Nothing is sent by itself.
