# Test report: the self-check and its checks (round 4, job `t-selfcheck`)

Branch `build/t-selfcheck`, cut from `build/next` at 6cadee6. Ports 8859 to 8862. Every number below comes from a run
made in this job on the shared, loaded machine (about a dozen other agents), unless it says otherwise.

Status: **started**. Plan:

1. Read `prometheus/tests/run.py`, `harness.py`, every `checks_*.py` it imports and the scripts they call.
2. Run `run.py quick` three times and `full` once as they stand (the load of the other agents is the load test);
   list every check that ever fails and find its cause.
3. Try the runner itself: a port already taken, `--only` with an unknown name, `--list`, exit codes, a hanging check,
   cleanup after a pass, a failure, an exception, Ctrl-C and a kill (processes on my ports and child Python processes
   before and after).
4. Write `prometheus/native/tests/run_all.py` (every window test script, one port each, a ceiling each).
5. Fix genuine defects, one commit each, with a before and after run.

## Read

(filled in as I go)

## Failure modes listed

(filled in as I go)

## Tests written

## Defects found

## For the owner

## Could not be tested

## Final runs
