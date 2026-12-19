# Round 4 tester `app2`: the tool server's tools (part 2) and the three doors

Worktree `.swarm\b3\t-app2`, branch `build/t-app2`, cut from `build/next` at 6cadee6. Ports 8840 to 8842 used.
Every number below comes from a run made in this job on this (shared, loaded) computer.
Status: **stopped early at the coordinator's word (token budget)**. One defect fixed with a test; eight more found and
reproduced but not fixed (below, with reproductions). The whole `run.py quick` was not run (the coordinator said skip it).

## Read

- `prometheus/app.py` (3,071 lines): the tool server. Read in full: helpers (`unit`, `dir_words`, paths), `Bridge`,
  `Session` (record, fold, build, draft), `Tools` (every tool of my area, `run`, `need_build`, the checking/landing
  path, `wait_build`, `look`, `try_`, `comment`), the tool list and the HTTP handler.
- `prometheus/mcp.py` (77): MCP door over stdio. `prometheus/tool.py` (269): command-line door, name=value parsing,
  starting the app. `run` (66), `run.cmd` (101): `./run` in Git Bash and PowerShell/cmd. `prometheus/trial.py` (144):
  `try` for one move. `TOOLS.md` (67), `tests/harness.py`, `checks_app.py`, `checks_harden.py`, `run.py`, and the
  reports named in the brief.

## How it was probed

A probe script (scratch, not committed) against `harness.App` on port 8841 with a fresh `--home` and `--feedback`
in temporary folders, with a stand-in window (a thread that long-polls `/bridge/next` and answers `/bridge/done`)
where a window is needed, plus `--budget 0.05` to put every build into "checking" and `--budget 0.05 --ceiling 0.3`
for a build that ends at the ceiling. A door script ran the same calls through HTTP, `tool.py`, `./run` (Git Bash),
`run.cmd` (cmd) and PowerShell `& run.cmd` on a scratch copy of the app whose folder name has a space, with a part
under `Grüße it's here\skew sliders ü.step`. Every probe app was stopped by process id (`App.cleanup`, `terminate`).
One stray comment the first probe saved into the worktree's git-ignored `feedback\` (before I passed `--feedback`)
was deleted.

## Failure modes listed

Held (no defect), each from one probe run on the box (`examples/skew-sliders.step`) unless said:
1. No file open: all 19 tools of my area answer `say` first, refusals with `do`. Held.
2. One part, no pull: `caught` answers with the draft, `free_lump`/`add_*`/`set_step`/`guess`/`wait_build` refused with `do`. Held.
3. Checking (`--budget 0.05`): `caught` says checking, `free_lump` refused with "call wait_build", `add_slider`
   records, `wait_build` 0 and 0.3 s answer "checking" (0.01 s, 0.34 s), `wait_build` 120 lands (5.4 s). Held.
4. Ended at the ceiling (`--ceiling 0.3`): `wait_build` and `caught` say "no proved result", nothing caught. Held.
5. After a restart and reopening `session.json`: `caught`, `look` (status checked), `try`, `keep 2` work. Held.
6. `wait_build` seconds 0, 0.5, 10^9 (capped), `"5"`, true, [1], -1 refused; NaN returns at once. Held.
7. `try`: pull, lump+piece+direction, action; lump 0, -1, 10^9, a name two lumps share (refused with both numbers),
   1.5, true, list, dict; action kind ejector, extra key, missing parts: all refused with `do`. Held (but see D5, D3).
8. Pin far outside the part, slider on face 9999 / -1 / a point 10^6 mm away: refused by the app or the engine,
   nothing recorded. Step 0 and 100 (and 10^12) for `set_step`: accepted, as the schema allows. Held.
9. No window: `view`, `picture`, `clicked`, directions "view"/"face", faces "clicked", point "clicked": refused at once
   with `do`. Held. With the stand-in window: `picture` saved a JPEG; 21 bad `view` arguments refused with `do`.
10. A window that polls but never answers `picture` (C-005): refused after 20.0 s with `do`; `comment` saved without a
    picture after 20.1 s. Held, but see D8.
11. `comment`: empty, spaces, 4,001 characters, `who` 5 or 81 characters refused; 4,000 characters, non-ASCII
    (German, Japanese, Cyrillic, emoji), a fake heading: saved. Held (but see D6).
12. Doors: 11 calls (refusals and answers, including a comment with double quotes, an apostrophe and non-ASCII, and a
    path with a space, apostrophe and ü) gave the same answer through HTTP, `tool.py`, `./run`, `run.cmd` and
    PowerShell `& run.cmd`. The run stopped at my own script's print (cp1252 console) before the comment row and the
    MCP rows; those were not compared. Every answer seen started with `say`.

## Defects found

- **D1, fixed (f865a95).** A NaN, infinite or overflowing direction is recorded. `set_pull` with `[NaN, 0, 1]`,
  `[Infinity, 0, 0]` (JSON literals Python accepts) or the text `"1e999,0,0"` (reachable as `./run set_pull 1e999,0,0`)
  recorded "pull skew-sliders -X" in force and wrote `NaN` into `session.json` and `mold.json` (strict JSON parse
  fails; the window's nlohmann parser refuses NaN, read in `native/src/result.cpp`/`bridge.cpp`, not run).
  `[1e200, 0, 0]` overflowed to `[0, 0, 0]`: recorded as a pull in force while the answer said "That direction has no
  length", and `look` was then refused. Cause: `unit()` in `app.py`. Fix: refuse non-finite numbers (the existing
  words of `direction()`), scale by the largest component before squaring. Test `r4-app2-finite-directions` (quick,
  in-process, 0.0 s): before FAIL ("unit([nan, 0, 1]) gave [nan, nan, nan], not a refusal"), after PASS twice, with
  `direction-words` PASS twice (6.2, 6.3 s). Not rerun after the fix: the probe through `set_pull` over HTTP.

Not fixed (reproductions on a fresh app, box open, pull +Z unless said):
- **D2. Refusal without `do`.** POST `/tool/caught` with body `[]`, `5`, `"x"` answers "The arguments must be a JSON
  object." with no `do` (`Tools.run`, the `Refusal` with no do; it is raised before the `try` that fills it). Reachable
  through MCP with `arguments` that are not an object. Body `null` answers HTTP 400 `{"error": "The body is not JSON."}`
  with no `say` (it is JSON).
- **D3. Wrong-typed numbers answer "Something went wrong" with a `do` about undoing**, against TOOLS.md ("for wrong
  arguments, what to send"): `faces` `min_area: "abc"`, `limit: "abc"`, `limit: NaN/Infinity`; `free_lump` `step: NaN`
  or `Infinity` (`check_step` calls `int()`), `cut: [{"at": ["a", 0, 0], "normal": [0, 0, 1]}]` (`check_cut`);
  `add_slider` `faces: ["²"]` (`chosen_faces`: `"²".isdigit()` is true, `int()` fails); `try` `lump: NaN`
  (`draft_numbers`: `int(nan)`).
- **D4. `view` sends NaN to the window.** `section_depth: NaN`, `section_push: Infinity`, `section_turn: [NaN, 0]`
  pass the checks and go into the bridge job (the stand-in window received `{"section": {"depth": NaN}}`). The real
  window's `json::parse` refuses it and drops the job (`bridge.cpp` line 93), so the tool would wait 10 s and say the
  window did not answer (read, not run). `look_from: [NaN, 0, 1]` is covered by D1's fix.
- **D5. Draft lump "-1" is lump 1.** `try` `{"lump": "-1", "piece": "slider", "direction": [1, 0, 0]}` answers for draft
  lump 1 (the integer -1 is refused). `keep` `{"pieces": "-1"}` would record lump 1's slider. Cause: the `-?` in the
  regex of `draft_numbers`.
- **D6. A comment with a lone surrogate is half saved.** POST `/tool/comment` with `{"text": "lone \ud800 surrogate"}`
  (or the same in `who`): "Something went wrong in comment." and `C-004.md.new` is left in the feedback folder
  (TOOLS.md: "nothing half saved is left"); with a window connected the JPEG would be left without its note. Cause:
  `comment` catches only `OSError`; `write_text` raises `UnicodeEncodeError`.
- **D7. `look` says "The pictures could not be drawn" while they are still being drawn.** With `--budget 0.05`,
  `look` right after `open_file` answered "Card and 0 pictures ... The pictures could not be drawn" (the wait for the
  pictures is BUDGET; `d.drawn` not set is read as a failure). With the normal 8 s budget it happens when the pictures
  take over 8 s (quick-app saw `look` give up at 8.04 s on the drafted housing under load).
- **D8. `look` with the pictures deleted** answers "Card and 4 pictures" with four paths that do not exist (deleted the
  PNGs, then the folder: same answer); MCP then silently sends no images.
- **D9. A silent window freezes every tool for 20 s.** `picture` holds the tools lock while it waits for the window:
  `decisions` sent 1 s into a `picture` on a window that never answers took 19.0 s. `view` and `clicked` hold it 10 s.

## For the owner

- **Decisions left "checking" for ever.** A decision whose build was replaced by a newer one while checking keeps
  `result: {built: null, checking: true}` in `decisions` and `session.json` (seen for `guess`, `keep`, `add_slider`,
  `add_pin`, `add_core_pin`, `set_step` with `--budget 0.05`). What it should say instead is a choice (decisions belong
  to tester `app1`).
- **`keep` of a draft lump is recorded while the part is checking**; TOOLS.md says `keep` is refused with "call
  wait_build" then (the draft path skips `need_build`). After a build ended at the ceiling, `add_slider` and
  `add_core_pin` are refused but `add_pin`, `set_step`, `guess` and `keep` record. Which is meant is the owner's word.
- `./run comment '{...}'`: a comment whose text starts with `{` is read as JSON arguments by `tool.py` and refused with
  words about PowerShell (`text=...` works). Not run, read in `arguments_from`.

## Tests written

- `prometheus/tests/checks_r4_app2.py`, `finite_directions` (`r4-app2-finite-directions`, quick, in-process, 0.0 s):
  NaN and infinite directions refused with a `do`; `[1e200, 0, 0]` gives `[1, 0, 0]`; `[3e-160, 4e-160, 0]` gives
  `[0.6, 0.8, 0]`. Run 2 times after the fix, 2 passes; once before, 1 failure. Wired into `run.py` under
  `# round 4: app2`.

## Could not be tested

- The real native window (not built in this worktree; the bridge is tester `bridge`'s): D4's dropped job is read from
  the code. MCP rows of the door probe and the comment row through the five doors (my script stopped first).
  Look before the draft is ready with the real budget (needs a part whose draft takes over 2 s; not deterministic).

## Final runs

- `python -B prometheus\tests\run.py quick --port 8840 --only r4-app2-finite-directions,direction-words`, twice after
  the fix: 2/2 in 6.3 s and 6.4 s. The whole `run.py quick` was **not run** (the coordinator said skip it).
