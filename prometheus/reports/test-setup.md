# Round 4 test: setup, run, ports and the package (job `t-setup`)

Branch `build/t-setup`, cut from `build/next` at 6cadee6. Ports 8851 to 8858 only. Every run below set
`PROMETHEUS_PORT_BOOK` to a scratch file, so the real book in `%LOCALAPPDATA%\Prometheus\ports.json` (which holds
only the owner's try-out copy, 8777) was never written. Scratch folders are under `%TEMP%\r4setup`. The machine is
shared with about a dozen agents; every time here is a loaded time.

**Status: in progress.** This report is written first and kept current.

## Plan

1. Read every line of the area; list every way it can fail (below).
2. Fresh clone end to end (spaces and non-ASCII in the path), two copies, a held port, missing pieces, missing
   `.venv` / `runtime\`, `-Check -Json` with nothing, both shells.
3. Write `prometheus/tests/checks_r4_setup.py`, wire it into `run.py` (`# round 4: setup`).
4. Fix genuine defects only, each in its own commit with a test that fails before and passes after.
5. One whole `run.py quick --port 8852` at the end.

## Read

(filled in below)

## Failure modes listed

(filled in below)

## Tests written

(filled in below)

## Defects found

(filled in below)

## For the owner

(filled in below)

## Could not be tested

(filled in below)

## Final runs

(filled in below)
