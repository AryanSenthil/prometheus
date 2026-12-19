"""How long open_file takes, cold and warm: the numbers in reports/r5-open.md.

    python -B prometheus/tests/open_times.py --port 8889 [--runs 3] [file.step ...]

Per file and run, three opens, each timed over HTTP:
  cold        a fresh app process (new --home), its engine imported (the app's log says so) before the call, and
              this STEP file's faces cache (prometheus/engine/cache/faces-v4-<sha256>.npz) deleted first;
  cache-warm  another fresh app process, the faces cache file the cold open's app wrote (waited for) still there;
  warm        the same process again, the same file opened a second time (the engine's memory cache).
Prints one JSON line per open with the machine's CPU load (Win32_Processor LoadPercentage, sampled just before)
and the answer's own "read in" and draft_s. Never touches port 8765."""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

ROOT = harness.ROOT
PARTS = [ROOT / 'prometheus' / 'tests' / 'parts' / 'housing.step', ROOT / 'examples' / 'housing-big.step',
         ROOT / 'prometheus' / 'tests' / 'parts' / 'housing-drafted.step', ROOT / 'examples' / 'skew-sliders.step',
         ROOT / 'prometheus' / 'demo' / 'assembly.step']
CACHE = ROOT / 'prometheus' / 'engine' / 'cache'


def load():
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command',
                              '(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average'],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def engine_ready(app, seconds=90):
    """Wait for the app's log line 'engine ... imported', so a cold open does not include the app's own start-up."""
    until = time.time() + seconds
    while time.time() < until:
        if b'imported in' in (app.home / 'app.log').read_bytes():
            return True
        time.sleep(0.1)
    return False


def opened(app, path, kind, run):
    cpu = load()
    answer, seconds = app.call('open_file', {'path': str(path)})
    say = answer.get('say', '')
    read_s = float(say.split('read in ')[1].split(' s')[0]) if 'read in ' in say else None
    current = next((p for p in answer.get('parts') or [] if p['name'] == answer.get('current')), {})
    draft = current.get('draft') or {}
    return dict(file=path.name, kind=kind, run=run, load=cpu, open_s=round(seconds, 2), read_s=read_s,
                draft_s=answer.get('draft_s'), coming=answer.get('drafts_coming', []), error=answer.get('error'),
                parts=[(p['name'], p['solid']) for p in answer.get('parts') or []], lumps=len(draft.get('lumps') or []),
                pull=draft.get('pull'), card=bool(answer.get('card')))


def one(port, path, run):
    rows = []
    store = CACHE / ('faces-v4-' + hashlib.sha256(path.read_bytes()).hexdigest() + '.npz')
    for stale in CACHE.glob(store.stem + '*'):
        stale.unlink()
    for kind in ('cold', 'cache-warm'):
        app = harness.App(port)
        app.start()
        try:
            engine_ready(app)
            rows.append(opened(app, path, kind, run))
            line = next((l for l in (app.home / 'app.log').read_text(errors='replace').splitlines() if 'imported in' in l), '')
            rows[-1]['engine_import_s'] = float(line.split('imported in ')[1].split(' s')[0]) if line else None
            if kind == 'cold':           # a running app writes the faces cache file (after its answer, since round 5)
                until = time.time() + 60
                while not store.exists() and time.time() < until:
                    time.sleep(0.1)
                rows[-1]['cache_written'] = store.exists()
            if kind == 'cache-warm':
                rows.append(opened(app, path, 'warm', run))
        finally:
            app.cleanup()
    return rows


def main(argv):
    port, runs = 8889, 3
    for flag in ('--port', '--runs'):
        if flag in argv:
            i = argv.index(flag)
            value = int(argv[i + 1])
            del argv[i:i + 2]
            port, runs = (value, runs) if flag == '--port' else (port, value)
    if port in (8765, 8777):
        raise SystemExit('Ports 8765 and 8777 are the owner\'s; give another.')
    for run in range(1, runs + 1):
        for path in [Path(a).resolve() for a in argv] or PARTS:
            for row in one(port, path, run):
                print(json.dumps(row), flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
