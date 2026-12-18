# Safety review of the Prometheus app (id `safety`)

Status: done. Tested against my own copy only: `prometheus/app.py --port 8776 --home prometheus/scratch/safety/home`.
Proof scripts and harmless files are in `prometheus/scratch/safety/`. No code was changed.

## Findings proved

### F1. A saved session.json can name a network path, and the app fetches it (medium; high on an office network)
- Who: a hostile `session.json` someone sends (also a misled agent passing such a path to `open_file`).
- Proof: `scratch/safety/make_hostile.py` writes `hostile/unc-file.json` whose `"file"` is `\\localhost\C$\...\demo\assembly.step`.
  `open_file {"path": ".../hostile/unc-file.json"}` answered `Opened assembly.step: 9 parts ... "file": "\\\\localhost\\C$\\..."`:
  the app read the STEP file over SMB. With `\\<someone's host>\share\x.step` instead, Windows connects out to that host and
  offers the user's NTLM sign-in (hash capture or relay), and the app then reads whatever STEP file that host serves.
  (Not sent anywhere outside: I used this machine's own admin share.)
- Also: the `"file"` field is any absolute path, and for sessions the `ISO-10303-21` check is skipped (`hostile/not-step.json`
  pointing at `C:\Windows\win.ini` reached the engine; only the reader's own error stopped it).
- Smallest fix: in `open_file`, refuse a `file` (and a `path`) that starts with `\\` or `//`, and for a session only accept
  the STEP file next to `session.json` (or the `file` path when it is local and is a STEP file by its header).

### F2. A session.json with two undos that undo each other hangs every tool and spins a core (medium)
- Who: a hostile `session.json`.
- Proof: `hostile/undo-loop.json` has `d2 = undo d3`, `d3 = undo d2`. It opens fine; `decisions` lists d3 as "in force".
  `undo {"decision": "d3"}` never answers (`while root['kind'] == 'undo'` in `Tools.undo` loops forever, holding `tools.lock`).
  After it, `decisions` also timed out (15 s); the app process used ~6 s of CPU every 5 s until I stopped it. Only GET still answered.
- Smallest fix: in `open_file`, refuse a log where an `undoes` points at an id that is not earlier in the list; or stop the
  walk in `undo` when an id repeats.

### F3. A page on any other localhost port can cut the window off from the app (medium)
- Who: a web page served from `http://localhost:<other port>` or `http://127.0.0.1:<other port>` (a dev server, a
  notebook, another local tool), in any browser on the machine.
- Why it gets in: a plain `<img src="http://127.0.0.1:8776/bridge/next?page=x">` sends no `Origin` and
  `Sec-Fetch-Site: same-site` (ports do not count for "site"), so `safe()` lets the GET through, and `/bridge/next`
  changes state: a new `page` value takes the bridge from the real window.
- Proof: `scratch/safety/bridge_hijack.py` runs a pretend window, then sends that exact GET twice a second.
  `clicked` answered 3 of 3 times before and 0 of 3 during ("The window did not answer within 10 s.").
  So `view`, `clicked`, `picture` and the "face"/"hole"/"view" directions stop working while such a page is open.
  It cannot read the answers (no CORS header), so it learns nothing.
- Smallest fix: refuse `Sec-Fetch-Site: same-site` as well as `cross-site` (the window itself sends `same-origin`), and/or
  give the window a secret token in `index.html` that `/bridge/*` must carry.

### F4. Window and result paths can be turned into network (UNC) paths (medium, needs F3's kind of page or a local program)
- Proof: `GET /%5c%5clocalhost%5cC$%5cWINDOWS%5cWIN.INI` is unquoted to `\\localhost\C$\WINDOWS\WIN.INI`, and
  `(window / path.lstrip('/')).resolve()` opens it over SMB before the "inside the window folder" check refuses it.
  `scratch/safety/unc_resolve.py` runs the app's exact expression: the path comes back as `\\localhost\C$\Windows\win.ini`
  (case corrected, so Windows opened it). Answer to the request is a plain 404, so nothing is read, but with a
  remote host name Windows would connect out and offer the user's NTLM sign-in. `/result//host/share/x` takes the same route.
  Reachable by the same no-cors GET as F3 (a page on another localhost port) or any local program.
- Smallest fix: refuse a request path containing `\` or `:` or starting `//`, before building any path.

### F5. A 2 KB STEP file can take tens of gigabytes and minutes (medium for the app; it can take the whole computer down)
- Who: a hostile or just unlucky STEP file; also an agent told to open it.
- Why: `engine.read` meshes every file at a fixed 0.02 mm, in the app's own process, with no size or time limit, while
  holding `tools.lock`. A large curved face makes a huge mesh from a tiny file.
- Proof: `scratch/safety/make_sphere.py 200 2000 6000` writes one plain sphere per file (about 2,130 bytes each).
  `open_file` on them: R 200 mm read in 5.4 s; R 2,000 mm read in 139 s with the app's peak memory at 8.3 GB;
  R 6,000 mm had not finished after 280 s and the app had reached a 27.7 GB peak, so I stopped it.
  Every other tool waits on the lock meanwhile. (Timings are noisy: other builders share this machine.
  I stopped it early because it was eating the machine's memory.)
- Smallest fix: run `read` in the worker with the same time budget, and refuse a solid whose bounding box or estimated
  triangle count is over a set limit (or scale the accuracy to the part's size).

### F6. Small things (low)
- A session.json with a part's `solid` out of range (`hostile/bad-solid.json`) leaves a half-made session as the open one:
  `open_file` answers `IndexError`, `decisions` still works, `set_pull` then fails with `IndexError` and records the pull anyway.
  Each failed open also leaves an empty-ish session folder.
- Error answers carry the exception text and full paths (`There is no file at ...`, `cannot read C:\Windows\win.ini`,
  session paths with the user's name). Only the agent and same-origin pages can read them, so this is untidy, not a leak.
- `Content-Length: -1` makes the handler read to the end of the stream: the thread is held until the client hangs up.
  Only a local program can send that.
- The Host check ignores the port and anything after the last `:` (`Host: 127.0.0.1:8776@evil` passes). No browser sends
  that, so it does not open a door.
- The app writes its mesh cache into `prometheus/engine/cache/` (my test spheres left 80 MB there, git-ignored).

## Worries I could not show (not proved)
- XSS in the window through `?result=`: the window loads `mold.json` from whatever URL `?result=` names, and the hover
  tag builds HTML with `b.forms.join(', ')` and `b.step` unescaped (`window/app.js` around line 1398). A crafted
  mold.json served with CORS from a page on another localhost port, opened as `http://127.0.0.1:8765/?result=http://localhost:3000/`
  (a same-site navigation, which `safe()` lets through), would run script on the app's origin when the user hovers a piece,
  and that script could call every tool. Through the app's own results these fields are engine numbers (the worker's
  `step_of` and `forms` force ints), so a hostile session.json cannot reach them. I did not open a browser, so not shown.
  Fix: `esc()` those two, and only accept a same-origin `?result=`.
- NTLM leak to a real remote host (F1, F4): shown only against this machine's own share; I sent nothing outside.
- Many big POST bodies at once (each 60 MB body peaked the app at about 220 MB), many open long-polls (one thread each,
  no cap), many queued ways searches: not tried at scale, to spare the shared machine. Only a local program can send
  JSON POSTs.
- The doors (`mcp.py`, `tool.py`): read, not attacked. The host is fixed to `127.0.0.1`, the port is an integer, and urllib
  drops the body on a redirect, so they cannot be pointed at another host. If another program holds the port first and
  answers `/tools`, the doors would send it every call (file paths, pictures); that needs a local program, which can
  already do anything as the user.

## Defences that held
- Host: `localhost.`, `127.0.0.1.`, `LOCALHOST`, `[::1]`, `0x7f000001`, a rebinding name, and no Host at all: all 403.
- Origin: `null`, other ports, `https://`, `localhost.`, upper case, other sites: all 403. Only `http://127.0.0.1:8776`,
  `http://localhost:8776` or no Origin pass.
- `Sec-Fetch-Site: cross-site` is refused, so `<img>`/`<script>` loads and top-level navigations from internet pages are refused.
- POST only as `application/json` (also with `; charset`); `text/plain`, form and multipart types get 415, so no simple
  cross-site POST exists; `OPTIONS` gets 405 and no CORS header is ever sent, so no preflight can succeed.
- Paths: `..`, `%2e%2e`, `..%5c`, `C:/...`, `C:%5c...`, `/caught/../../app.py`, and the same under `/result/` all 404;
  `/index.html::$DATA` only reaches the window's own file. `/result/` serves only files the app wrote, by suffix.
- Part and file names as folders: `safe_name` turns `..`, `..\..\x`, `C:x`, `\\host\s` into plain names; `engine.save`
  also refuses names with a separator; the worker only accepts piece names `slider-N`/`lifter-N`/`pin-N`. `CON`, `NUL`,
  `AUX`, `COM1`, `LPT1`, `PRN` and a 250-letter name all built without trouble.
- Deeply nested JSON (200,000 levels) kills only that request; the app kept answering. A 60 MB body is parsed and refused
  cleanly; over 64 MB is refused before reading.
- Nothing from disk is unpickled: the mesh cache is `np.load(allow_pickle=False)`; pickle only crosses the app's own pipes
  to its own worker. Decisions from a session.json are re-checked by the worker (directions, steps, names).
- A build cannot run forever: the worker is stopped at the 8 s budget.

## What I did not look at
- Anything in a browser (the window's own handling of hostile data was read, not run).
- Every HTML sink in `window/caught/a..d/app.js` (names there are escaped; the rest not checked).
- The judge, `--home`/`--engine` flags (only the owner sets them), and the engine's geometry code for crashes inside Open CASCADE.

All programs I started are stopped. Port 8765 was never called.
