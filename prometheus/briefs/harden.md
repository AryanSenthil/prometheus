# Brief: close the safety findings and the app's frictions (id `harden`)

Read `prometheus/CONTRACT.md` (the app's addresses and safety), `prometheus/TOOLS.md`, then `prometheus/reports/safety-review.md` with `check-safety.md`, `prometheus/reports/usecases.md` with `check-usecases.md` (the friction list), and `prometheus/reports/selfcheck.md` with `check-selfcheck.md`. You own `prometheus/app.py` (everything except the `view` tool, which another builder is editing now), `prometheus/tool.py`, `prometheus/mcp.py`, `prometheus/TOOLS.md` (not the `view` row) and `prometheus/tests/`. Add a section "Hardening" to `prometheus/reports/app.md`. Write the report early.

The reviewer's proof files are in `C:/Users/<user>/Documents/prometheus/.swarm/b2/safety/prometheus/scratch/safety/`. Read them; run them only against your own copy.

## Part A: the safety findings, worst first

The owner's confidential parts will pass through this app. Close each finding with the smallest change that really closes it, and add a check for it to `prometheus/tests/` that fails on the old code.

1. **Network paths.** A `session.json` can name a network path (`\\host\share\x.step`) as its file, and a request path such as `%5c%5chost%5cshare` becomes one before the folder check. Windows then opens it, which can hand the user's login to another machine. Refuse network paths and device paths everywhere a path comes from outside (tool arguments, session files, request paths) before anything touches the disk, with a plain refusal. A session's file must also pass the same STEP check as a file opened directly.
2. **A file that eats the machine.** A 2 KB STEP file of one very large sphere makes the reader mesh without limit, inside the app, holding the lock: 86 s and 5 GB at 1.5 m radius. Bound it: refuse or coarsen by size before meshing, with a plain message saying how big the part is and what the limit is. Say what limit you chose and why (the owner's parts are 20 to 300 mm). Keep the reading of normal parts exactly as it is: the same triangles as before on every example and test part.
3. **An undo that loops.** Two undos that undo each other in a session file make `undo` spin for ever, holding the lock. Make it impossible.
4. **A page on another localhost port can cut the window off** by sitting on the bridge's long poll. Close it on the app's side only, without changing the window: for example by refusing bridge requests that a browser marks as not same-origin. Show that the real window still works by reading the window's own request code, and say that no browser test was run.
5. **The smaller ones:** a bad `solid` index leaves a broken session open; error answers show full paths (give the file's name, not the folder, unless it is the path the caller sent); `Content-Length: -1` holds a thread; the `Host` check ignores what follows the last colon.

Everything that held must still hold. Run the reviewer's "defences that held" again.

## Part B: frictions from running the owner's cases

1. A wrong-arguments refusal has no `do`: eight tools answer "Wrong arguments for X" with a Python message. Every refusal says in plain words what to send. This makes the self-check command pass on clean code, so afterwards `python -B prometheus/tests/run.py quick` exits 0.
2. `free_lump` answers open with a parenthesis. The first sentence of every answer is one plain sentence to read aloud. Fix the ones that are not, and list them.
3. A refused call's id is reused by the next decision, and the refusal can name a piece that was never made. A refusal never names a piece that does not exist.
4. The opening order cannot be read without the window (`view` says the window is not connected). Put the proved order (pieces by step) into the answers of `decisions` and of every build, so an agent can always say it.
5. Direction words lose a sign: two different directions both read "+X 36°". Make the words unambiguous, and where the direction is along a face's normal, a hole's axis or the pull, say that instead of axis letters ("straight out of the face", "along the hole", "with the pull").
6. Saved sessions hold full paths. A session whose STEP file sits beside it must open from any folder.

Also add to the suite the mutation the checker found it misses: `set_step` answering "made" in words while the order was refused.

## Rules

- Your test app runs on port 8773 with its own `--home`. Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Note that running `prometheus/app.py` with no `--port` starts on 8765: always pass `--port`. Stop only programs you started.
- Nothing leaves this computer. Test files are harmless.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Do not edit the engine, the window, the judge, or the `view` tool in `app.py`. If a finding needs the engine (finding 2 may: the mesh is made in `prometheus/engine/cad.py`), make the guard in the app before the engine is called, and say what the engine side should do later.
- Old `session.json` files must still replay. No rule may look at a file, case or part name.
- Say what you did not close and why.
