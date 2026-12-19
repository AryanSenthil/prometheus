# Build round 3: the merge (`build/next`)

Job `integrate`. Worktree `.swarm\b3\next`, branch `build/next`, cut from `draft` (d843d57). Ports 8805 to 8808.
Every number below comes from a run made in this job on this machine, with its command; nothing unrun is written as
working.

## Plan

Merge in this order, resolving conflicts by `CONTRACT.md` and the briefs: `build/pictures` (3e5b7b3), `build/graze`
(1dbe875), `build/eyes` (8246d1f), `build/background` (its tip when the merge starts). Later, when the coordinator
says each is ready: `build/port`, `build/quick-engine`, `build/quick-app`, `build/quick` (the window). Rule for
`prometheus/engine/quick/`: quick-engine's folder whole, quick-app's `app.py`.

After each merge: `python -B prometheus\tests\run.py quick --port 8805`, then `full`; the native build
(`prometheus\native\build.bat`) with the headless flags on the big housing once a window branch is in. Fix only merge
mistakes; builders' faults are described for the coordinator, not fixed here.

## Merge table

| branch | tip merged | merged at | conflicts | checks after |
|---|---|---|---|---|
| `build/pictures` | 3e5b7b3 | e71dc9e | none (adds files only) | `python -B -m prometheus.tests.checks_quick_pictures`: pass, 11 balloons per view, 0 crossings, draw 1.53 s (loaded machine, one run) |
| `build/graze` | 1dbe875 | 8937688 | none | with the next three, below |
| `build/eyes` | 8246d1f | d7523f5 | none | with the next, below |
| `build/background` | 7f716be | 1d75bb3 | none textual; one between branches, below | quick 32/33 in 296.0 s (fails `engine-ways-deferred` only, as on draft); full: below |

## Seams between branches (no textual conflict, read by hand)

- **graze and background in `worker.py`/`engine/__init__.py`.** Background did not touch `worker.py`; graze rewrote
  `initial()`, which now sends one checkpoint after its cavity repairs instead of one before them. Background's
  `Running` handle shows nothing until the first checkpoint, so a build stopped during graze's repair shows nothing
  rather than the refused cavity in red. Consistent with both briefs; not yet run on the long-build path.
- **The big housing is in twice**: `examples/housing-big.step` (background) and
  `prometheus/tests/parts/housing-big.step` (graze), the same blob (40265b8), so git stores it once.
- **`app-long-build` (background's new check) assumes `housing-big.step` takes longer than the 8 s budget.** Graze
  measured its build at 3.9 s after the fix (quiet machine), and background's own report has `housing.step` landing
  0.8 s after the budget before the fix. On the merged tree the build may finish inside the budget, so `set_pull`
  answers `done` and the check's first condition fails. In the run at 1d75bb3 it **passed** ("set_pull said checking
  within the budget ... landed 10.6 s after the pull was brought back, 11 lumps, 2 pieces"): the loaded machine kept
  the build over 8 s. On a quiet machine it is likely to fail. For job `background`: have the check force the long
  path (an app started with `--budget 2`, which `app.py` already takes) rather than rely on the part being slow.
  Not changed here (a builder's check, not a merge mistake).

## Machine during these runs

Read at 1d75bb3: CPU load 87% on 128 logical processors, 151 Python processes (other swarm jobs). Every time here
is on that loaded machine.

## Check runs

| tree | command | result | seconds | failures |
|---|---|---|---|---|
| 1d75bb3 (four branches) | `python -B prometheus\tests\run.py quick --port 8805` | 32/33 | 296.0 | `engine-ways-deferred`: "box odd pull: ways() status is partial" (fails the same on draft under load: `eyes.md`, `background.md`) |

## Failures and whose they are

- A quick run started at e71dc9e (pictures only) was void: I merged the other three branches while it ran, so it
  mixed trees. Stopped by its task; nothing of it is counted. (My mistake, not a builder's.)
