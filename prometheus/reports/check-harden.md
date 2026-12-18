# Check of the hardening (id `harden`)

Checked on my own copy of the fixed app (`prometheus/app.py --port 8776 --home <fresh folder>`), then stopped. Port 8765 never called.
Proof scripts and harmless test files are in the session scratchpad `.../scratchpad/ck/` (copies of the reviewer's proofs, plus mine).
Timings are noisy: other builders share this machine.

## Verdict: partly. One safety finding (F3, the bridge) is NOT closed: a percent-encoded path gets past the new guard.

## Refuted

### The bridge guard (reviewer's F3) can be walked round with `%62` for `b`
- Guard (`safe()`, app.py ~line 1902) tests the raw `self.path` with `.startswith('/bridge/')`, but `do_GET` dispatches on the
  `unquote`d path. `GET /%62ridge/next?page=evil0` with `Sec-Fetch-Site: same-site` (what a plain `<img src>` from another
  localhost port sends) answers 200 and takes the bridge. `/bridge%2fnext?...` also answers 200.
- Proof: `ck/bridge_hijack_enc.py` (the reviewer's script with `/%62ridge/next` in the foreign GET): `clicked` answered
  3/3 before and 0/3 during ("The window did not answer within 10 s."), exactly as on the unfixed copy.
  The reviewer's exact script (`/bridge/next`) is now 3/3 during, and the plain foreign GET gets 403.
- Fix: check the unquoted, normalised path (the one that is dispatched), or do the same-origin test for every path that
  resolves to `/bridge/*`. The builder's check `safety-bridge` tests only the literal spelling, so it misses this.
- Other spellings tried: `/BRIDGE/`, `//bridge/`, `/bridge/../bridge/`, `/bridge/%6eext`, `/bridge/next/` all 403 or 404 (good).

## Confirmed (each run against my copy)

- Reviewer's F1 (`unc-file.json`, `not-step.json`): both refused, no network touched (0.01 to 0.03 s). A session's STEP file is taken from beside the session or a local path.
- F1 variations, as a session's `file` and as a direct `open_file` path, all refused in under 0.1 s: `//host/..`, `\\host\..`, mixed `\/` and `/\`, upper case host, `\\?\C:\`, `//?/`, `\\?\UNC\`, `\\.\C:\`, `//./`, `\\.\pipe\x`, `\\.\NUL`, `NUL`, `CON`, `aux`, `COM1.step`, `C:/x/NUL.step`, WebDAV `\\host@8776\..` and `//host@SSL@8776/`.
  Not "network" but refused or not found: `file://` URLs, `C:name` drive-relative, `file.step:stream`, a tab or space in front.
  One accepted: a local path with a trailing space (Windows trims it, it is the local file; harmless).
- UNC strings placed in other fields of a session (decision `why`/`file`/`path`, `lump_book`, `current`, part `name`/`file`/`path`, extra top-level keys): the session opens, those fields are inert (nothing opens them).
  A UNC saved path with the STEP file beside the session opens the beside file.
- F2 (`undo-loop.json`): refused at open ("d2 undoes d3, which is not above it"); `undo` afterwards answers at once. Variations all refused at open without hanging: self-undo, undo of a missing id, forward undo, three-cycle, duplicate ids, undo with no/list/int target, non-string id. A legitimate 30-deep chain of undo-of-undo opens and `undo` answers in 0.03 s.
- F4 (request paths): `/%5c%5clocalhost%5c...`, `//localhost/...`, `/%2f%2f...`, `%5C` upper case, `\\?\`, `\\.\`, `\\.\NUL`, `NUL`, `CON`, `/app.js:x`, double-encoded, overlong and full-width forms, under `/`, `/result/` and `/caught/`: all 404 in 0.00 to 0.03 s (no SMB wait). `unc_resolve.py` only re-runs the old expression and so still prints the UNC path; it does not call the app, and the app no longer reaches that expression.
- F5 (big part): `sphere-2000` and `sphere-6000` (the 8 GB and 27 GB cases) refused in 0.1 s with the size and the limit. `sphere-200` reads in 3.9 s. Variations: `ten-spheres-150` (2.8M mm2 in one file) and `two-big-spheres-in-limit` refused by the area limit; `far-apart-boxes` (two 10 mm boxes 1,000 km apart) opens, since the limit is per solid; `sphere-390` (just under the area limit) read in 9.5 s with the app's peak at 0.93 GB.
- F6: `bad-solid.json` refused with the file's solid count; the old session stays open, no folder left in the home (16 folders there, all from successful opens). Variations for `solid`: -1, "1", 1.5, null, true, 10**30, [1] all refused, nothing half-open. `Content-Length: -1`, `abc`, huge, `0x2`, `2, 2`, `1e1` get 400 (`+2`, ` 2`, `-0` are read as numbers and answer 200, harmless). Host with the wrong or extra port, `@evil`, `:08776`, `:+8776`, trailing text, comma list all 403.
- `python -B prometheus/tests/run.py quick` (port 8774): exit 0, 31 PASS lines, none FAIL.
- Old defences: own JSON 200; foreign Origin (null, other port, https, `localhost.`, upper case, other site) 403; foreign Host (`localhost.`, `127.0.0.1.`, `LOCALHOST`, `[::1]`, `0x7f000001`, other port, none) 403; `Sec-Fetch-Site: cross-site` 403; text/plain, form, multipart, `application/json, text/plain`, no type: 415; OPTIONS 405; `..`, `%2e%2e`, `..%5c`, `C:/`, `/caught/../../` 404; no `Access-Control-Allow-Origin` header on any answer seen (checked on a 200 with an own Origin); 200,000-deep JSON drops only that request, the app keeps answering; a 60 MB body is refused cleanly in 0.3 s.
- Old session.json replay: `demo/usecases/box/session.json` (its saved path is `...\b2\usecase\examples\skew-sliders.step`, which exists on this machine) replayed 20 decisions on the STEP file beside it, no edit needed; `endcap/session.json` replayed 16. A copy of the box session pointing at an absolute `examples/skew-sliders.step` with nothing beside it also replayed all 20.
- Normal parts as before: triangle counts at 0.02 mm, read through `cad.triangles` and through `engine.read`, are identical in this copy and in the unfixed copy `b2/safety`: angled-spout 2,908; lid-45-degrees 1,436; six-hook-ring 2,904; skew-sliders 3,318; demo assembly 13,534 (9 solids). All three examples also open through the fixed app (0.05 to 0.11 s). Note: the `safety` copy's `engine/` is not the same as this copy's (`facts.py`, `score.py` are new; `geometry.py`, `worker.py` differ), so "unchanged" is shown for the mesh only; the app's own `engine/` has no changes against HEAD.

## Other things seen (not refutations)
- The size gate does not bound the time under its limits: `many-spheres-20.step` (300 solids, 1.5M mm2 in total, under the limits) read in 52 s while holding the tools lock. Memory stayed small (peak 0.93 GB over the run). The builder says this is left for the engine; it is a slow open, not the gigabyte case.
- `Host: localhost` with no port is accepted (port now optional). Harmless for a rebinding page unless it is on port 80.
- The refusal text for a session file like `\\.\x` says "its file" in place of a name (cosmetic).
- Builder's "not closed" list stands, and I did not test any of it: XSS in the window, junction/mapped drive, browsers that send no `Sec-Fetch-Site`, slow STEP transfer, thread caps, engine cache.

## Not checked
- No browser: the bridge guard was tested with raw HTTP headers a browser sends, not in a browser; the window's own bridge calls (31) were not run, so a regression for the real window (same-origin header sent) is untested beyond `Sec-Fetch-Site: same-origin` giving 200.
- No real remote host for NTLM; only this machine's own share and refusal timing.
- `run.py full` not run (only quick).
- The XSS worry; the doors (`mcp.py`, `tool.py`).
