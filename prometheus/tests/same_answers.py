"""Two copies of the app, the same tool calls: are the answers the same, and how long did each take?

    python -B prometheus/tests/same_answers.py --a <repository folder> --a-port 8784 --b <repository folder> --b-port 8786
           [--rounds 2] [--out answers.json]

Used to show a change leaves small parts alone: --a is an export of the branch it was cut from (for example
`git archive draft prometheus examples | tar -x -C <folder>`), --b this checkout. Each copy's app is started on its
own port with a fresh --home and stopped by its own handle (never 8765). Every round runs the same calls on the
examples (open_file, set_pull, caught, guess, keep, undo, decisions, free_lump of the first lump by its first way,
undo) on a, then on b. Answers are compared with times, file paths and session folders taken out; the first
difference of each call is printed, and the times of every call side by side. Plain standard library."""
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

PARTS = ['skew-sliders.step', 'six-hook-ring.step', 'angled-spout.step', 'lid-45-degrees.step']
TIMES = re.compile(r'\b\d+(\.\d+)? ?s\b')
DROP = {'seconds', 'call_s', 'waited_s', 'session', 'file', 'image', 'kb', 'read_s', 'install_s'}


def start(root, port, home):
    probe = socket.socket()
    busy = probe.connect_ex(('127.0.0.1', port)) == 0
    probe.close()
    if busy:
        raise SystemExit(f'Port {port} already answers; this script starts its own apps.')
    log = open(home / 'app.log', 'ab')
    process = subprocess.Popen([sys.executable, '-B', str(root / 'prometheus' / 'app.py'), '--port', str(port), '--home', str(home)],
                               cwd=str(root), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(400):
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.3).close()
            return process, log
        except OSError:
            time.sleep(0.1)
    raise SystemExit(f'the app on {port} did not listen')


def call(port, name, args):
    started = time.perf_counter()
    request = urllib.request.Request(f'http://127.0.0.1:{port}/tool/{name}', data=json.dumps(args).encode(),
                                     headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=300) as answer:
            body = json.loads(answer.read())
    except urllib.error.HTTPError as error:
        body = json.loads(error.read() or b'{}')
    return body, time.perf_counter() - started


def clean(value, roots):
    if isinstance(value, dict):
        return {k: clean(v, roots) for k, v in value.items() if k not in DROP}
    if isinstance(value, list):
        return [clean(v, roots) for v in value]
    if isinstance(value, str):
        for root in roots:
            value = value.replace(str(root), '<root>')
        return TIMES.sub('<t>', value)
    return value


def first_difference(a, b, path=''):
    if type(a) is not type(b):
        return f'{path}: {json.dumps(a, default=str)[:100]} / {json.dumps(b, default=str)[:100]}'
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f'{path}.{k}: only in {"b" if k not in a else "a"}'
            d = first_difference(a[k], b[k], f'{path}.{k}')
            if d:
                return d
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f'{path}: {len(a)} items / {len(b)} items'
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_difference(x, y, f'{path}[{i}]')
            if d:
                return d
        return None
    return None if a == b else f'{path}: {json.dumps(a, default=str)[:120]} / {json.dumps(b, default=str)[:120]}'


def script(port, examples):
    """The calls, made one by one; later calls depend on earlier answers (the first lump, a guessed piece)."""
    rows = []

    def ask(name, args=None):
        body, seconds = call(port, name, args or {})
        rows.append((name, args or {}, body, seconds))
        return body
    for part in PARTS:
        ask('open_file', {'path': str(examples / part)})
        ask('set_pull', {'direction': [0, 0, 1]})
        caught = ask('caught')
        guessed = ask('guess')
        if guessed.get('guessed'):
            ask('keep')
            ask('undo')
        ask('undo')
        ask('decisions')
        lumps = caught.get('lumps') or []
        if lumps and (lumps[0].get('ways') or []):
            ask('free_lump', {'lump': lumps[0]['name'], 'way': 1})
            ask('undo')
    return rows


def main(argv):
    opts = dict(a=None, b=None, rounds='2', out=None)
    opts['a-port'] = opts['b-port'] = None
    for flag in list(opts):
        if f'--{flag}' in argv:
            opts[flag] = argv[argv.index(f'--{flag}') + 1]
    if not all(opts[k] for k in ('a', 'b', 'a-port', 'b-port')):
        print(__doc__)
        return 2
    if 8765 in (int(opts['a-port']), int(opts['b-port'])):
        print('Port 8765 is the owner\'s running app; this script will not use it.')
        return 2
    sides = [('a', Path(opts['a']).resolve(), int(opts['a-port'])), ('b', Path(opts['b']).resolve(), int(opts['b-port']))]
    homes = {k: Path(tempfile.mkdtemp(prefix=f'prometheus-same-{k}-')) for k, _, _ in sides}
    running = {}
    results = []
    try:
        for k, root, port in sides:
            running[k] = start(root, port, homes[k])
        for rnd in range(int(opts['rounds'])):
            got = {k: script(port, root / 'examples') for k, root, port in sides}
            same = differ = 0
            print(f'round {rnd + 1}')
            for (name, args, a, ta), (name_b, args_b, b, tb) in zip(got['a'], got['b']):
                if name != name_b:
                    print(f'  the call lists went apart: {name} / {name_b}')
                    differ += 1
                    break
                d = first_difference(clean(a, [r for _, r, _ in sides] + list(homes.values())),
                                     clean(b, [r for _, r, _ in sides] + list(homes.values())))
                same += d is None
                differ += d is not None
                results.append(dict(round=rnd + 1, tool=name, args=args, a_s=round(ta, 2), b_s=round(tb, 2), difference=d,
                                    say_a=a.get('say') or a.get('error'), say_b=b.get('say') or b.get('error'),
                                    status_b=b.get('build_status')))
                print(f'  {name:<10} a {ta:5.2f} s  b {tb:5.2f} s  {"same" if d is None else "DIFFERS " + d}')
            if len(got['a']) != len(got['b']):
                print(f'  a made {len(got["a"])} calls, b {len(got["b"])}')
                differ += 1
            ta = sum(r['a_s'] for r in results if r['round'] == rnd + 1)
            tb = sum(r['b_s'] for r in results if r['round'] == rnd + 1)
            print(f'round {rnd + 1}: {same} same, {differ} different; all calls a {ta:.1f} s, b {tb:.1f} s')
    finally:
        for k, (process, log) in running.items():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
            log.close()
        for home in homes.values():
            shutil.rmtree(home, ignore_errors=True)
    if opts['out']:
        Path(opts['out']).write_text(json.dumps(results, indent=1, default=str), encoding='utf-8')
    return 0 if all(r['difference'] is None for r in results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
