# Build round 5: round 4's leftovers and round 3's follow-ups, beta v1.4 (`build/r5`)

19 December 2026, from about 23:30 on the 18th. After beta v1.3 the owner said "keep going". The coordinator (an Opus
session) ran four Opus agents, each in its own worktree from `build/r4` (723ae0e, beta v1.3), and merged them onto
`build/r5`. Codex Sol was out of credits at 23:30, so its three planned jobs did not run (below). Every number is from
a run on this computer, with its command; the agents' own reports (`r5-win.md`, `r5-app.md`, `r5-open.md`,
`r5-check.md`) hold the details and the before-and-after runs.

## What was merged

| branch | tip | what it brings | merge |
|---|---|---|---|
| `build/r5-check` | 37e2866 | while a part is checking, the window draws the proved halves and pieces of the last proved checkpoint (never its caught steel); a build stopped at the ceiling keeps its last proved pieces on screen with the stop line | 27a3494 |
| (the coordinator) | 782db6c | those proved checkpoints no longer pile up on disk (below) | - |
| `build/r5-app` | 574e333 | eight app defects fixed, eight checks; its ways ceiling held back (below) | 1edfb3f, 543d549 |
| `build/r5-open` | 8db268a | `open_file` parses the STEP once and finishes the faces cache and the stock after the answer; same answers, faster (below) | 0106ec1 |
| `build/r5-win` | dac2bd0 | five window defects fixed; nine of the fifteen left-out window test cases back in the gate run | d41257b |

Conflicts: `run.py` (each job's block kept); `app.py` `view` (app's lock and check's stopped note, both kept);
`native/src/result.cpp` (check's proved pieces and win's validation of every piece and lump, both kept: a proved
piece list is validated like a built one).

## What changed, one line each

- **Proved halves while checking** (check): during the wait on the big housing the window draws 3 pieces (cavity,
  core, slider-1) and 0 caught lumps; before, the part alone. `long_build_window.py --budget 2 --then guess`: before
  11 of 12, after 12 of 12.
- **The last proved state at the ceiling** (check): `--ceiling 12` adds: before 8 of 11 (nothing drawn), after 11 of 11
  twice. The line reads, for example, "The exact build stopped at the 12 s ceiling before it finished: the halves are
  proved; the guess has found and proved 5 pieces so far".
- **Proved checkpoints on disk** (coordinator, 782db6c, check `r5-proved-on-disk`, full): one 20 s guess build on
  `examples/housing-big.step` left 5 checkpoint folders behind and grew the session folder from 1.8 MB to 19.5 MB;
  now at most 2 folders exist while it checks, none once it lands (6.4 MB, the landed build), and only the last one
  after a 12 s ceiling stop (4.5 MB). The check: before FAIL (4 folders at once while checking), after PASS.
- **A damaged session.json** is refused whole and the open session stays as it was; a byte-order mark is read (app).
- **`view`, `clicked`, `picture` wait for the window without holding the tools lock** (app): `decisions` during a
  silent window took 23.1 s, now 0.01 s.
- **Wrong-typed numbers** are refused with what to send; NaN or infinite step, pin diameter and points are refused
  instead of recorded; the draft lump "-1" is refused; a `null` body and MCP arguments that are not an object are
  refused with `say` and `do`; a comment with a lone surrogate leaves nothing behind; `look` says the pictures are
  still being drawn and lists only those on disk; `view` refuses NaN in its section values (app).
- **open_file, measured** (open; medians of 3 interleaved runs; cold = a fresh app, this file's faces cache deleted):

  | file | cold before | cold after | cache present before | after |
  |---|---:|---:|---:|---:|
  | housing | 4.82 s | 2.86 s | 2.86 s | 1.73 s |
  | housing-big | 7.93 s | 5.25 s | 4.13 s | 2.52 s |
  | housing-drafted | 6.64 s | 4.71 s | 4.31 s | 2.91 s |
  | skew-sliders box | 2.11 s | 0.71 s | 1.82 s | 0.42 s |
  | nine-part demo | 5.33 s | 3.49 s | 4.03 s | 2.56 s |

  The answers are identical (names, solid numbers, order, draft pull and lumps, card) in all 9 opens per file per
  tree. Part of the gain moved into start-up: the app now loads OpenCASCADE when it starts (engine import 1.20 s to
  2.39 s), so counted from the app's start the cold opens gain less (housing 6.03 to 5.08 s).
- **Window** (win): a damaged mold.json no longer ends the window (bad points, ways, scores, pieces and lumps are
  left out with a problem line, never drawn as caught); the section handle's drag ends on focus loss; the window no
  longer spins a core while minimised (18.87 s of CPU in 20 s before, 0.06 s after); a `--test caught.*` switch is
  no longer saved as the user's setting; a mesh with no triangles no longer pulls the home view to the origin.

## Held back, for the owner

- **The ways search's own 60 s ceiling** (app, 39ea372, on `build/r5-app`): the app's background search for ways out
  would no longer stop at the 8 s budget. Measured by app: on a quiet machine the box at an odd pull goes from partial
  (13 ways, one score missing, 8.3 s) to complete (9.4 s); on a loaded one from 0 ways to 10. But the first `caught`
  after a pull then often says the ways are still pending where it listed partial ways before, and `app-angled-pull`
  fails on it. That changes what the agent sees after every pull, so it waits for his word: (a) the check waits for the
  ways to finish, (b) an 8 s search first, then the long one, (c) leave it out. Not in v1.4.

## Not done in this round

- Codex Sol's three jobs, out of credits: the flaky `engine-official-guess` check, setup's refusal when a stray
  `Prometheus-beta-v*.zip` sits in Downloads or the clone (test-setup.md D2), and wiring build/features' words into the
  card and build/freeform's pull fallback (merged and waiting in `.swarm\b3\r5-feat-sol`, untested).
- The Sol-versus-Claude graze comparison (branches build/graze and build/graze-claude): it needs a quiet machine and
  the budget did not reach it.
- Window test cases still left out of the gate run, each with its reason in `run_all.py --list`: panels `frames`
  (the view's target sits a fifth of the view height off-centre), section `faces`, `spout` (the test reads a field the
  window never writes), `many`, `sizes`, `space`, bridge `slow-25`, `two-windows` (the owner's decision).

## Check runs (this computer; the four agents had finished, the coordinator's runs only)

| tree | command | result | seconds | failures |
|---|---|---|---|---|
| 782db6c | `run.py full --port 8876 --only r5-proved-on-disk` with app.py as before the fix | 0/1 | 29.5 | 4 proved-checkpoint folders at once while checking |
| 782db6c | the same with the fix | 1/1 | 52.3 | none |
| 0106ec1 (check, app, open merged) | `run.py quick --port 8875` | **77/77** | 261.0 | none |
| d41257b (all four merged) | `run.py full --port 8876` | **89/89** | 447.4 | none |
| d41257b | `python -B prometheus\native\tests\run_all.py --ports 8871-8878` | **8/8 scripts** | 777.3 | none (left out: bridge slow-25, two-windows; panels frames; section faces, spout, many, sizes, space) |
| 0d82074 (beta v1.4 pieces) | `run.py full --port 8876` | **89/89** | 436.1 | none |

The agents' own runs, on their branches under load: check quick 67/68 (`app-flow` once, KeyError while a build ran
past 8 s; alone 2/2), app quick 75/76 and full 86/87 (`app-draft` once; `app-angled-pull` from the ways ceiling, now
held back), open quick 70/70 and full 80/81 (`engine-official-guess`, the known intermittent one), win run_all 8/8.

## The package (beta v1.4)

`python -B prometheus\package\make.py`, 53 s: folder `dist\Prometheus beta v1.4`, 380 MB in 2408 files; account name
overwritten in 31 library DLLs (123 places) and `unicodedata.pyd` (1); the folder's scan found it in 0 of 2408 files;
zip `Prometheus-beta-v1.4.zip`, 119,939,373 bytes, SHA-256
`13c5b9b5f3b6f7aaf662de517b7dd6017179d1baf8983aad1622e2338e6f9722`, three pieces in `prometheus\package\download\`;
the v1.3 pieces left the tree. Committed as 0d82074 with the version name in VERSION, README.md, CLAUDE.md, setup.sh,
TOOLS.md, the native README.md and NEXT.md.

**Fresh-clone rehearsal** (0d82074): `git clone -b build/r5` into a scratch folder `clone test\prometheus`;
`./setup.sh -ProofPort 8877` with the port range held to 8876 and a scratch port book: "The SHA-256 matches.",
unpacked into `runtime\Prometheus beta v1.4`, port 8876, the proof opened the nine-part demo, "Ready.", 19 s.
`./run start none` (ready in 3 s); through `./run`: `open_file` on `my parts\housing ü.step` ("read in 1.3 s"; 2.74 s
in the same rehearsal of v1.3), `set_pull direction=+Z` (built in 2.68 s, 11 lumps, 4,587.0 mm3), `look` (card and 4
pictures), `caught` (11 of 11 with a proved way out), `picture`, `comment` ("Comment 1 saved with a picture."),
`./run feedback` (1 comment and 1 picture zipped). The runtime's `app.py` holds `prune_proved`, its `engine/cad.py`
the one-parse `read`, its exe the window's new "cannot be read, left out" problem line, so the clone runs round 5's
code. Window and servers stopped by process id; nothing left on 8876 or 8877; the clone deleted.

## The gates (before the push)

| gate | command | output |
|---|---|---|
| full green | `run.py full --port 8876` on 0d82074 | `full: 89/89 checks passed in 436.1 s`; this report changes no code |
| window tests green | `run_all.py --ports 8871-8878` on d41257b (0d82074 changes no window code) | `window tests: 8/8 scripts passed in 777.3 s` |
| the proved checkpoints on disk (the Fable session's gate) | `r5-proved-on-disk` in full, and the measurement above | PASS; 19.5 MB to 6.4 MB on the 20 s guess build |
| no account name | `git log origin/main..build/r5 -p`, case-insensitive count of the account name | 0 |
| no secrets | the same with the secret patterns of `.swarm\STATE.md`'s rules (GitHub tokens, API keys, private key blocks) | 0 |
| nothing from incoming/ or research/ | `git ls-files`, count of paths under those folders | 0 |
| the main checkout not moved | `git worktree list` | the main checkout at 18b2bc3 on `main`; `.swarm\draft` at d843d57 on `draft` |
| a fast-forward | `git merge-base --is-ancestor origin/main build/r5` | yes; origin/main and origin/draft both 723ae0e (beta v1.3); 40 commits to push |

The push: `git push origin build/r5:draft build/r5:main`, from the worktree `.swarm\b3\r5`.
