# Round 4 test: the tool server, part 1 (`app1`)

Job `t-app1`. Worktree `.swarm\b3\t-app1`, branch `build/t-app1`, cut from `build/next` at 6cadee6. Ports 8835 to
8838 (only 8835 used). Area: `open_file`, `switch_part`, `set_pull`, `keep`, `undo`, `decisions`, the session folder
(session.json, the decision log, mold.json), replay after a restart, the HTTP server, the background build as these
tools meet it, the draft on open. Every number below is from a run made in this job on a shared machine (about a dozen
agents), so every time is a loaded time.

**Status: stopped early, at the coordinator's word (token budget).** Three defects fixed, each with a check that fails
before and passes after; one more defect found and reproduced but not fixed (below, "Defects found", D5). The final
whole `run.py quick` was not run (the coordinator said the integrator runs it). Many listed failure modes were not
tested; they are marked so.

## Read

- `prometheus/app.py` (3,071 lines at 6cadee6): read in full for my area: helpers and `unit` (59-140), paths and size
  limits (143-255), `Session` (601-895: the log, `record`, `fold`, `build`, `store`, `made`, `name_lumps`, `write`),
  `Tools.run` and `need_*` (910-969), `direction` (971-1010), `publish`, ways search, the checking path (`checking_answer`,
  `watch`, `land`, `wait_build`, 1218-1440), `open_file`, `check_session`, `session_step`, `open_session`, the drafts
  (1474-1760), `draft_numbers`, `keep_draft`, `switch_part`, `decide`, `told`, `set_pull`, `keep`, `undo`, `decisions`
  (1760-2405), the tool schemas, `make_handler` and `main` (2690-3071). Not read line by line: faces, free_lump,
  add_*, view, clicked, picture, comment (tester app2's).
- `prometheus/TOOLS.md` (67 lines), `prometheus/tests/harness.py` (160), `checks_app.py` (361), `checks_harden.py`
  (399), `run.py` (139); reports `next-build.md`, `background.md`, `quick-app.md`, `port.md` (start), `safety-review.md`,
  `check-harden.md`, `names.md`. Also `native/src/helper.cpp` (how the window starts the app: stdout to a log file)
  and `native/src/result.cpp` (the window reads mold.json over HTTP, session.json from disk with every sharing flag).

## Failure modes listed

1. Non-ASCII in a file name, a folder, a part name, a `why`, the `--home`: **tested** (`app1-non-ascii`); defect D1, fixed.
2. NaN, Infinity, 1e999, zero, two numbers, true, null, a word, `{}` as a direction (set_pull, try): **tested**
   (`app1-odd-directions`); defect D2, fixed.
3. A very long direction ([1e308, 1e308, 0]; "any length" is promised): **tested** (`app1-odd-directions`); part of D2.
4. Bodies that are JSON but not an object, broken JSON, null, NaN body: **tested** (`app1-http-bodies`); defect D4, fixed.
5. A 200,000-letter path: **tested** (`app1-http-bodies`): refused with a do (the say echoes the whole path; not a defect).
6. 40 idle half-sent requests while a tool is called: **tested** (`app1-http-bodies`): the app still answers.
7. Missing file, folder, empty file, non-STEP, truncated STEP, a STEP of one face (0 solids), `.STP` in capitals, a
   quoted path, trailing spaces, a relative path, a UNC path, a STEP of 40 solids: **tried by hand** (probe, port 8835,
   one run): each refused with a sentence and a do, or opened (40 solids: 40 parts, 18 of 40 drafts in mold.json after
   3 s, the rest named in `drafts_coming`). Not made into a check (time).
8. `open_file` with `names` of the wrong count, a dict, an extra argument, a path that is a number or null: tried by
   hand, each refused with a do. Not in a check.
9. `switch_part` to a missing name, a list, a name outside cp1252: tried by hand; refused (the last one gave no answer
   before D1's fix). The non-cp1252 one is in `app1-non-ascii`.
10. `keep` with NaN: tried by hand: "Something went wrong in keep." with `ValueError: cannot convert float NaN to
    integer` (`draft_numbers`, `int(one)` on a float). Refused and nothing recorded, so not a data defect; the words carry
    a Python message. **Not fixed** (listed for the integrator).
11. `undo` with `decision: []`: answers "Those are not the arguments undo takes" (a TypeError caught as wrong arguments).
    Acceptable words. Not in a check.
12. Damaged session.json at restart: **tried by hand** (probe, 24 variants of a real session: pull, guess, keep, undo):
    see D5 (a damaged direction leaves a half-opened broken session as the open one) and D6 (wrong words). What is lost:
    a truncated, empty or byte-order-marked session.json is refused whole ("not a Prometheus session"), nothing
    replayed and nothing silently; a CRLF copy, a missing `time`, junk `result`, an unknown `current` and a `lump_book`
    that is a list open with all 4 decisions (the list `lump_book` is dropped silently, so lump names start again at
    caught-1); a `lump_book` entry of the wrong shape is refused with a Python message (`KeyError: 'known'`); a keep
    item without `dir` opens and replays (the worker ignores it). A decision missing `under` opens with that piece
    "set aside" (silently not in force).
13. mold.json and session.json written atomically: **read, not run**: `Session.write` writes `*.new` and replaces, so a
    reader sees the old or the new file, never half; the HTTP door serves mold.json from memory. A program holding
    the file open without delete-sharing would make the replace fail (Windows); not run. The app killed during a
    save: by the code, `session.json` is either the old or the new one; not run.
14. `undo` past the beginning, during checking, of an undo; `keep` of a draft lump by number and by a shared name;
    two callers racing; a decision while another part is checking; a part whose build ended at the ceiling; restart and
    replay while checking: **not tested in this job** (stopped). Existing checks cover parts of it: `app-long-build`
    (undo during checking), `app-draft` (keep of a draft lump by number, refused without a pull),
    `safety-hostile-sessions` (undo loops), `app-restart-replay` (replay of small parts).

## Tests written

`prometheus/tests/checks_r4_app1.py`, wired into `run.py` under `# round 4: app1`, all three in quick:

| check | asserts | time | runs |
|---|---|---|---|
| `app1-non-ascii` | stops the shared app, starts its own with a `--home` holding CJK and Greek letters (and spaces); it starts; `open_file` of `<CJK Greek> box.step` in such a folder answers "Opened ..."; a part named `Gehäuse <CJK Greek>`; `set_pull` answers with the name; the `why` kept; `switch_part` to a missing such name refused with it; session.json keeps the name | 6.5-6.8 s | before the fix 2 fails ("the app exited with code 1 while starting"), after 2 passes |
| `app1-odd-directions` | 12 directions that are not numbers, each to `set_pull` and to `try` (raw bodies, so NaN and Infinity reach the app): refused with error and do; nothing in the list or in session.json; mold.json strict JSON; `[1e308, 1e308, 0]` recorded as "+X 45° toward +Y", saved as a unit direction | 4.6-5.2 s | before 1 fail (`[NaN, 0, 1]` recorded as "Pull ... set to -X"), after 2 passes |
| `app1-http-bodies` | `[]`, `0`, `"decisions"`, `true`, `[{}]` as a body: refused with a do; `null`, `{`, `{"a": }`, bytes FF FE, `NaN`: 400 or refused; a 200,000-letter path refused with a do; with 40 idle half-sent requests open the app answers | 2.0-2.5 s | before 1 fail (body `[]` refused without a do), after 2 passes |

Command for each: `python -B prometheus\tests\run.py quick --port 8835 --only <check>`. "Before" was run with the
check in place and `prometheus/app.py` as at the commit before the fix.

## Defects found

- **D1, fixed in d7648b5.** A letter outside the log's code page ended the reply, or stopped the app at its start.
  Reproduction: start the app as the window does (stdout to a file) and call `open_file` on a copy of the box named
  `部品 box.step`: the connection closes with no answer (`RemoteDisconnected`), although the file was opened; or start
  it with `--home` holding such letters: it exits with code 1. Cause: `print(...)` in `do_POST` (app.py 3023 at 6cadee6)
  and in `main` (3063) on a cp1252 stdout raise `UnicodeEncodeError`. Real case: the default home is under the
  account's folder, so a Polish, Turkish, Greek, Russian or Chinese account name stops the app when the window starts
  it. Fix: `main` sets stdout to write such letters escaped (3 lines). Check `app1-non-ascii`: fail before, pass after (twice).
- **D2, fixed in 6761ebf.** A NaN or infinite direction was recorded as a pull; a long one was refused. Reproduction:
  `POST /tool/set_pull {"direction": [NaN, 0, 1]}` (or `[1e999, 0, 0]`, plain JSON) answers "Pull for skew-sliders set
  to -X, recorded as d1. Nothing is built: ... Non-finite vertex", and session.json and mold.json then hold NaN.
  `[1e308, 1e308, 0]` answered "That direction has no length." Cause: `unit()` (app.py 79-83) squared and summed
  without a finiteness check. Fix: `unit()` refuses non-finite numbers with a do and uses `math.hypot`. Check
  `app1-odd-directions`: fail before, pass after (twice).
- **D4, fixed in dccc624.** A body that is JSON but not an object was refused without a `do` (TOOLS.md: every refusal
  has `error` and `do`). Reproduction: `POST /tool/decisions` with body `[]`. Cause: `Tools.run` (app.py 914). Fix: the
  refusal carries `send_hint(name)`. Check `app1-http-bodies`: fail before, pass after (twice).
- **D5, found, NOT fixed (for the integrator).** A session.json whose pull direction is damaged replaces the open
  session with a broken one. Reproduction (one run each, port 8835): save the box session (pull +Z, guess, keep all,
  undo), open the ring, then open a copy of the box session whose first decision has `"dir": "up"`: the answer is
  "Something went wrong in open_file. ValueError: could not convert string to float: 'u'", and `decisions` then
  fails (the ring is no longer open). With `"dir": [0, 0, 0]` or `[NaN, 0, 1]` the open is refused, but the open
  session has become the broken box (`decisions` names `skew-sliders-3`). With `"dir": [0, 1]` it "opens" with 0 parts
  built and `decisions` then fails. Cause: `check_session` (app.py 1539-1559) checks ids, kinds, parts and undos but
  not directions; `open_session` sets `self.session = s` (1621) before `publish` (1626), where `draft_status` calls
  `unit()` on the damaged direction and raises; `open_file`'s cleanup (1529-1536) stops the drafts but does not put
  the old session back. TOOLS.md promises a refused session leaves the open session as it was. Suggested fix: in
  `check_session`, refuse an entry whose `part` or `undoes` is not text, whose `Session.words(d)` raises, or whose
  direction (pull, slider, lifter, ejector, pin, each keep item) is not three finite numbers with length.
- **D6, found, NOT fixed (words).** A damaged session.json is answered with the wrong words: a decision whose `part` or
  `undoes` is a list, or `lump_book` whose entry is text, answers "Those are not the arguments open_file takes" (a
  TypeError caught as wrong arguments, `do_POST` 3010); a session.json saved by this app and then saved by an old
  Notepad with a byte-order mark, or truncated, is "not a Prometheus session" (`open_file` reads it as `utf-8`, 1483).
  In each the open session stays as it was. D5's fix in `check_session` would cover the TypeError ones; `utf-8-sig`
  would open the byte-order-marked one.

## For the owner

- TOOLS.md says `keep` is refused with "call wait_build" while a build is checking; `keep` of a draft lump by number is
  not refused (it records under the pull, like `add_slider`, and starts a new build). Either the sentence or the
  behaviour should change; I changed neither.
- A truncated session.json (only possible by damage outside the app: the app writes it atomically) loses the whole
  session; the app does not keep an older copy.

## Could not be tested

- Everything in "Failure modes" item 14 and the file-holding and kill-during-save runs of item 13: not for want of
  means, the job was stopped for budget.
- Another computer with a non-cp1252 account name: D1 was shown with a `--home` holding such letters on this one.

## Final runs

Not run: the coordinator asked to skip the whole `run.py quick` (the integrator runs it). Runs made: the three new
checks, each twice after its fix and once before (table above), on port 8835; no other check was run in this job.
Every app this job started was stopped (one probe left an app on 8835 when it crashed; it was stopped by its process id).
