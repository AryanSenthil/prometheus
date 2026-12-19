# Round 5, job `app`: the tool server's round 4 leftovers and the ways ceiling

Worktree `.swarm\b3\r5-app`, branch `build/r5-app`, cut from `build/r4` at 723ae0e (beta v1.3). Ports 8885 to 8888.
Every number below comes from a run made in this job on this shared, loaded computer (other agents running
throughout; 64 logical CPUs reported by `nproc` in Git Bash).

**Status:** stopped at the coordinator's word (token budget), work complete except one open choice. Defects 1 to 3
fixed, eight commits, each with a check that failed before and passes after; the ways ceiling (4) made (39ea372),
with its check and the measurements below; it makes `app-angled-pull` fail (For the owner). Final runs at the end.

## Read

- `prometheus/app.py` (3,081 lines at 723ae0e): `unit`, `Bridge` (call, next, done), `Session` (fold, words, build,
  write), `Tools.run`, `direction`, `point`, `chosen_faces`, `check_step`, `check_cut`, `publish`, `search_ways`,
  `finish_ways`, `wait_ways`, `open_file`, `check_session`, `open_session`, `ready_draft`, `draft_numbers`, `look`,
  `try_`, `keep_draft`, `free_lump`, `add_pin`, `add_slider`, `add_core_pin` (its number checks), `faces`, `keep`,
  `view`, `clicked`, `picture`, `comment`, `do_POST`, `main`.
- `prometheus/mcp.py` (77): the MCP door; `prometheus/tool.py` (`ask`, `value_from`), `prometheus/engine/__init__.py`
  (`build`, `ways`: how the budget and the ceiling reach the worker).
- `prometheus/TOOLS.md`, `tests/harness.py`, `checks_r4_app1.py`, `checks_r4_app2.py`, `checks_comment.py`
  (`FakeWindow`), `run.py`; reports `round4.md` ("Found and not fixed"), `test-app1.md`, `test-app2.md`, `ways.md`.

## Failure modes listed

The defects named in the brief, each tested by a check in `prometheus/tests/checks_r5_app.py`:

1. A damaged session.json (pull direction "up", [0, 0, 0], [NaN, 0, 1], [0, 1]; a list as `part` or `undoes`; a text
   `lump_book` entry; a slider direction of NaN) and a byte-order-marked one: tested (`r5-app-damaged-sessions`).
2. `picture`, `clicked`, `view` waiting for a slow window while another tool is called; two pictures at once:
   tested (`r5-app-window-waits`).
3. Wrong-typed numbers in `faces`, `free_lump` (step, cut, step_mm), `add_slider` (face "²", a NaN point), `add_pin`
   (NaN point, infinite diameter), `try` and `keep` (lump NaN, [Infinity]): tested (`r5-app-wrong-numbers`).
4. Draft lump "-1", "lump -1", "- 1" in `try` and `keep`: tested (`r5-app-minus-lump`).
5. Bodies `[]`, `5`, `"x"`, `null`, a broken body over HTTP; arguments `[]`, `5`, `"x"` over MCP: tested
   (`r5-app-not-objects`).
6. A comment with a lone surrogate in `text` or `who`: tested in process (`r5-app-comment-surrogate`).
7. `look` while the pictures are drawn (`--budget 0.05`) and after the PNGs are deleted; `view` with NaN and Infinity
   in `section_depth`, `section_push`, `section_turn`: tested (`r5-app-look-and-view`).
8. The app's background search for ways out cut at the 8 s answer time: tested in process (`r5-app-ways-ceiling`) and
   measured through the app (Measured).

Seen while reading, not fixed (not in this job, or a choice):

9. A build tool given the direction `"view"`, `"face"` or `"hole"` (or a point `"clicked"`) still asks the window
   while holding the tools lock (up to 10 s on a silent window). Releasing the lock in the middle of a decision
   would let two decisions interleave; left as it is (read, not run).
10. A stale background search for ways (its build replaced by a newer decision) now runs up to 60 s instead of 8 s
    and holds one of the two `ways` threads and an engine worker meanwhile; a newer search waits for a free thread.
    Read from `publish`/`search_ways` (the stale check is made only before the search starts); not run.

## Tests written

`prometheus/tests/checks_r5_app.py`, wired into `run.py` under `# round 5: app`, all in quick:

| check | asserts | time (one run) |
|---|---|---|
| `r5-app-damaged-sessions` | 8 damaged session.json files refused, the error says "damaged", a do, never "Something went wrong"; after each `decisions` names the ring's session and mold.json is the ring's; a byte-order-marked session opens and replays its 2 decisions | 1.2-3.9 s |
| `r5-app-window-waits` | own app; a stand-in window (HTTP, as the window) answering after 8 s; `decisions` sent 1 s into `picture`, `clicked` and `view` answers under 4 s; all three then answer; two pictures at once give two files | 13.2 s |
| `r5-app-wrong-numbers` | box at +Z; 15 calls with text, NaN or Infinity where a number goes refused with say, error, do, no Python message; nothing recorded | 7.2 s |
| `r5-app-minus-lump` | `try` and `keep` with "-1", "lump -1", "- 1" refused; nothing recorded | 0.8 s |
| `r5-app-not-objects` | bodies `[]`, `5`, `"x"`, `null` refused with say and do (HTTP 200); a broken body HTTP 400 starting with say; MCP `tools/call` with arguments `[]`, `5`, `"x"` gives `isError` and a do | 0.6 s |
| `r5-app-comment-surrogate` | in process: a lone surrogate in text or who refused with a do; the feedback folder empty; the next comment C-001.md | 0.1 s |
| `r5-app-look-and-view` | own app `--budget 0.05`; `look` right after open never says "could not be drawn"; after the PNGs are deleted it lists only files on disk; with a stand-in window `view` refuses 4 non-finite section numbers and no view job reaches the window | 8.3 s |
| `r5-app-ways-ceiling` | in process, stand-in engine: `search_ways` gives `eng.ways` and the rebuild with ways `WAYS_CEILING` (60 s or more, at most `CEILING`), not `BUDGET` | 0.2 s |

Command for each: `python -B prometheus\tests\run.py quick --port 8885 --only <check>`.

## Defects found

Each "before" is the check run with `prometheus/app.py` as at the commit before its fix; each "after" the same check
at the fix commit. One run each unless said.

- **1. A damaged session.json replaced the open session** (test-app1.md D5, D6). Fix 0070aac. Cause: `check_session`
  checked ids, kinds, parts and undos but not directions or types, so `"up"` raised `ValueError` in the replay and
  `[0, 1]` "opened"; `open_session` stopped the old session's builds and set `self.session = s` before `publish`, whose
  `draft_status` called `unit()` on the damaged direction. Fix: `check_session` refuses an entry whose `part` or
  `undoes` is not text, whose direction is not three finite numbers with a length, whose point, step, diameter, cut or
  faces are damaged, or that `Session.words` cannot say, and a `lump_book` entry of the wrong shape; `open_session`
  writes the new session (`s.write`) before it replaces the open one and stops the old one's builds only then;
  `open_file`'s cleanup also stops the builds of a session that never became the open one; session.json is read as
  `utf-8-sig`. Before: FAIL ("a session.json with direction "up" answered "Something went wrong": ValueError: could not
  convert string to float: 'u'"). After: PASS (3.9 s), and again with `app-flow`, `app-restart-replay`, `app-long-build`,
  `safety-hostile-sessions`, `session-beside`: 6/6 in 57.9 s.
- **2. `picture`, `view`, `clicked` held the tools lock while waiting for the window** (test-app2.md D9). Fix ec7f4d8.
  Cause: `Tools.run` called every tool but `wait_build`, `look`, `try` and `comment` inside `with self.lock`, and the
  three wait in `Bridge.call` up to 20 s and 10 s. Fix: the three are run outside the lock (`WINDOW_TOOLS`) and take it
  only to read the session and to number and write the picture; a file opened meanwhile is refused in words. Before:
  FAIL ("decisions took 23.1 s while picture, clicked and view waited 8 s for the window"). After: PASS, decisions in
  0.01 s; `comment-saved` and `doors-every-tool` also PASS in the same run.
- **3a. Wrong-typed numbers answered "Something went wrong"** (test-app2.md D3; test-app1.md item 10). Fix 6bce5c7.
  Causes: `faces` called `float(min_area)`/`int(limit)`; `check_step` `int(step)`; `check_cut` `float(x)`;
  `chosen_faces` took `"²".isdigit()`; `draft_numbers` `int(nan)`; and `free_lump` step_mm, `add_pin`/`add_core_pin`
  diameter and `point` let NaN or Infinity through to the decision list. Fix: a `finite()` test in each. Before: FAIL
  (`faces {"min_area": "abc"}` answered "Something went wrong": ValueError). After: PASS (7.2 s).
- **3b. Draft lump "-1" was lump 1** (test-app2.md D5). Fix c6d50b1. Cause: the `-?` in `draft_numbers`' pattern was
  read and dropped. Fix: the sign is kept, so "-1" is refused as -1 is. Before: FAIL (try with lump "-1" answered for
  draft lump 1). After: PASS, with `app-draft` PASS in the same run.
- **3c. A null body was HTTP 400 without say; MCP ran arguments `[]` as `{}`** (test-app2.md D2). Fix cd88f74. Cause:
  `do_POST` read `null` as "not JSON"; `mcp.py` sent `arguments or {}`. Fix: only a body that is not JSON is a 400 (for
  `/tool/` it now starts with say and has a do); `null` reaches the tool, which refuses non-object arguments with what
  to send; `mcp.py` sends `{}` only when arguments are missing. The bodies `[]`, `5`, `"x"` already had a do (round 4,
  dccc624). Before: FAIL ("body null: HTTP 400"; the check stopped there, so the MCP half was not seen failing).
  After: PASS, with `app1-http-bodies`, `safety-small-doors`, `doors-agree` PASS in the same run.
- **3d. A comment with a lone surrogate was half saved** (test-app2.md D6). Fix 5d8b37d. Cause: `comment` caught only
  `OSError`; `write_text` raised `UnicodeEncodeError` after `C-NNN.md.new` was opened. Fix: text and who are checked
  before the window is asked or a file is written. Before: FAIL (UnicodeEncodeError). After: PASS, with
  `comment-saved` PASS.
- **3e. `look` said "could not be drawn" while drawing, and listed deleted pictures** (test-app2.md D7, D8). Fix
  5d36a94. Cause: `look` read `d.drawn` not set as a failure, and listed `d.pictures['paths']` without looking at the
  disk. Fix: "still being drawn; call look again in a few seconds" while drawing; only files on disk are listed, and
  "no longer on disk; open the file again to draw them again" when none is. Before: FAIL ("Card and 0 pictures ...
  The pictures could not be drawn."). After: the look half PASS, the check then failing at its view half (next fix).
- **3f. `view` passed NaN to the window** (test-app2.md D4). Fix a52755b. Cause: `section_depth`, `section_push`,
  `section_turn` checked the type, not finiteness. Fix: `finite()`. Before (at 5d36a94): FAIL (view
  `{"section_depth": NaN}` answered "Timeline at 0." and the stand-in window got the job). After: PASS (8.3 s).

## Measured

**The ways ceiling.** How: a scratch script (not committed) starts `prometheus/app.py --port 8887` with a fresh
`--home`, opens the part, `set_pull`, `wait_build` if checking, calls `caught` once, then reads `/result/mold.json`
every 0.25 s until the part's `ways_status` is no longer `pending` (at most 200 s); it counts the ways and the lumps
whose demolding score is still null. "Seconds" are from `set_pull` to the final status. Quiet: nothing of mine
running, other agents running. Loaded: the script, the app and its engine workers pinned to CPUs 0-1 (mask 3) with 4
busy loops on the same two CPUs (as ways.md's `--load --mask`, smaller). One run each, 23:33 to 23:58. "Before" is
build/r5-app at a52755b (search given `BUDGET`, 8 s); "after" at 39ea372 (`WAYS_CEILING`, 60 s).

| part, pull | condition | before: status, ways, lumps without ways, null scores, s | after: status, ways, lumps without ways, null scores, s |
|---|---|---|---|
| box (`skew-sliders.step`), odd pull [0.2, -0.5, 0.84], 7 lumps | quiet | partial, 13, 0, 1 of 7, 8.3 s | **complete**, 13, 0, 0, 9.4 s |
| housing (`tests/parts/housing.step`), +Z, 11 lumps | quiet | complete, 14, 0, 0, 8.9 s | complete, 14, 0, 0, 10.3 s |
| box, odd pull | loaded | partial, **0**, 7 of 7, 7 of 7, 24.6 s | partial, **10**, 0 of 7, 7 of 7, 73.7 s (the 60 s ceiling) |
| housing, +Z | loaded | not measured (see below) | **complete**, 14, 0, 0, 81.6 s |

- What it shows: at the 8 s budget the box's odd pull was kept `partial` even quiet (one score missing), and under
  load with no way at all for any of its 7 lumps; with its own ceiling the quiet search completes, and under load
  every lump gets its ways (10), though the scores were still not measured within 60 s on two shared CPUs, so it
  still ends `partial`. The loaded housing completed at 81.6 s.
- `caught` called right after the build answered `pending` after the change (it waits `BUDGET` and answers as before)
  and `partial`/`complete` before (when the 8 s search had already ended).
- Not measured: the housing loaded before the change. My first loaded run gave the housing the draft's pull, and the
  draft was not in within open_file's 2 s; a second run from a scratch copy of a52755b stopped on a 404 from
  mold.json in my script, not diagnosed. One run per row; not repeated.

## For the owner

- **The ways ceiling against `app-angled-pull`: a choice.** The check (`checks_app.py` `angled_pull`) expects `caught`,
  called right after `set_pull`, to list ways for every lump. Before 39ea372 the background search itself stopped at
  8 s, so `caught` (which waits `BUDGET`, 8 s) always got its result, `partial` when cut, and that partial result
  was final. Now the search may go on to 60 s, so when it needs more than `caught`'s 8 s, `caught` answers `pending`
  with no ways listed yet, and a later `caught` gets the complete result. On this machine the box's odd pull needs
  about 9.4 s quiet (Measured), so the first `caught` after that pull now usually lists no ways where it listed 13
  (partial). The brief asked for exactly this ("wait_ways and caught report it as they do now"); I did not change the
  check. Ways forward, each the owner's word: (a) the check waits for the ways (calls `caught` again until
  `ways_status` is not `pending`, up to 60 s); (b) the app runs a first search at 8 s and, when it is partial, a
  second one up to 60 s, so the first `caught` still lists the partial ways (twice the engine work on a slow
  machine); (c) take 39ea372 out and keep the 8 s search.
- Nothing else new. The round 4 open questions (keep while checking, a decision that stays checking, the tools after a
  ceiling, two windows) are untouched.
- Words added where a fix needed them (each a refusal or a clause of `look`): "The list of decisions in that
  session.json is damaged at d1: its direction is not three numbers with a length." and the like; "The lump names in
  that session.json are damaged at ..."; "Another file was opened while the window was asked."; "min_area is a number
  of square millimetres." / "limit is how many faces to list ..."; "... is not a draft lump: a lump is its whole number
  from the card, or its name."; "A point is three numbers in millimetres, none of them NaN or infinite."; "The body is
  not JSON. Send the arguments as a JSON object, such as {}."; "The comment holds a broken letter (half of a letter
  pair), so it cannot be saved."; look: "The pictures are still being drawn; call look again in a few seconds." and
  "The pictures are no longer on disk; open the file again to draw them again." Nothing on screen in the window.

## Could not be tested

- The real window: D9 and D4 were tested with a stand-in window over HTTP (`StandIn` in the checks), not the native
  window; that the native window's parser drops a NaN job is read from test-app2.md, not run here.
- Failure mode 9 and 10 above: read, not run.

## Final runs

- `python -B prometheus\tests\run.py quick --port 8885`, 23:45 to 23:55, while my loaded measurement ran (two CPUs
  pinned and busy) and other agents ran: **75/76 in 598.2 s**, 76 = the 68 quick checks before this job and my 8.
  The failure: `app-draft` crashed at `checks_draft.py:87` (`mold.json` had no built part right after `keep`: the
  keep's build was still checking). Not my change: run alone afterwards, `app-draft` passed twice (16.7 s, 17.9 s);
  round4.md already lists `app-draft` as depending on the machine's speed. Every `r5-app-*` check passed in it.
- `python -B prometheus\tests\run.py full --port 8886`, from about 00:00, nothing of mine running beside it, other
  agents running: **86/87 in 426.8 s**, 87 = the 79 full checks before this job and my 8. The failure:
  `app-angled-pull` ("caught after the pull [0.2, -0.5, 0.84] returned lumps with no ways: caught-1, caught-2,
  caught-3 (The ways out are not all known yet. Only the proved ways are listed.)"). **This is caused by the ways
  ceiling (39ea372)**, see For the owner. Run alone afterwards at 39ea372 it failed twice more (14.1 s, 14.7 s). It
  was not run at a52755b for comparison (the scratch copy for that lacked the `swarm` folder; stopped at the
  coordinator's word). In the quick run at 23:45 it passed once.
- Stopped at the coordinator's word (token budget) before any further run.
