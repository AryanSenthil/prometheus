"""How long the draft takes on open, cold, and how fast look and try answer: the numbers in reports/quick-app.md.

    python -B prometheus/tests/draft_times.py --port 8796 [file.step ...]

For each file: a fresh app process (new --home), open_file over HTTP, then look, try (a pull, then a move, each
twice), and the same look and try once through tool.py. Prints one JSON line per file. Never touches port 8765."""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402

ROOT = harness.ROOT
PARTS = [ROOT / 'incoming' / 'parts' / f for f in ('housing.step', 'housing-big.step', 'housing-drafted.step')] + \
        [ROOT / 'examples' / 'skew-sliders.step', ROOT / 'examples' / 'six-hook-ring.step', ROOT / 'swarm' / 'parts' / 'ring-turned.step']


def door(port, *words):
    started = time.perf_counter()
    done = subprocess.run([sys.executable, '-B', str(ROOT / 'prometheus' / 'tool.py'), '--port', str(port), *words],
                          cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', timeout=120)
    return json.loads(done.stdout), round(time.perf_counter() - started, 2)


def one(port, path):
    app = harness.App(port)
    app.start()
    try:
        opened, open_s = app.call('open_file', {'path': str(path)})
        read_s = float(opened['say'].split('read in ')[1].split(' s')[0]) if 'read in ' in opened.get('say', '') else None
        part = opened['parts'][[p['name'] for p in opened['parts']].index(opened['current'])]
        draft = part.get('draft') or {}
        session = json.loads(Path(opened['session']).read_text(encoding='utf-8'))
        row = dict(file=path.name, parts=len(opened['parts']), open_s=round(open_s, 2), read_s=read_s, draft_s=opened.get('draft_s'),
                   coming=opened.get('drafts_coming', []), pull=draft.get('pull'), lumps=len(draft.get('lumps') or []),
                   names=sorted({l['name'] for l in draft.get('lumps') or []}), card=bool(opened.get('card')),
                   decisions_after_open=len(session['decisions']))
        looked, row['look_s'] = app.call('look')
        row['look_s'] = round(row['look_s'], 3)
        row['pictures'] = sum(1 for f in looked.get('pictures') or [] if Path(f).read_bytes()[:8] == b'\x89PNG\r\n\x1a\n')
        row['picture_s'] = (looked.get('seconds') or {}).get('pictures')
        _, warm = app.call('look')
        row['look_warm_s'] = round(warm, 3)
        lumps = draft.get('lumps') or []
        other = [1, 0, 0] if abs((draft.get('pull') or [0, 0, 1])[0]) < 0.9 else [0, 1, 0]
        times = []
        for _ in range(2):
            answer, s = app.call('try', {'pull': other})
            times.append(round(s, 2))
        row['try_pull_s'] = times
        movable = next((l for l in lumps if l['action']['kind'] in ('slider', 'lifter')), None)
        if movable:
            times = []
            for _ in range(2):
                answer, s = app.call('try', {'lump': movable['n'], 'piece': movable['action']['kind'], 'direction': movable['action']['dir']})
                times.append(round(s, 2))
            row['try_move_s'] = times
            row['try_move'] = dict(n=movable['n'], frees=answer.get('frees'), draft_frees=movable['action']['frees'])
        looked, row['look_tool_py_s'] = door(port, 'look')
        tried, row['try_tool_py_s'] = door(port, 'try', 'pull=' + ','.join(str(c) for c in other))
        row['tool_py_ok'] = bool(looked.get('card')) and 'error' not in tried
        from checks_app import mcp_session
        started = time.perf_counter()
        replies = mcp_session(port, [('tools/call', dict(name='look', arguments={})), ('tools/call', dict(name='try', arguments={'pull': other}))])
        row['mcp_session_s'] = round(time.perf_counter() - started, 2)      # mcp.py start, initialize, look, try
        row['mcp_look_images'] = sum(1 for c in replies[2]['result']['content'] if c.get('type') == 'image')
        row['mcp_call_s'] = [replies[k]['result']['structuredContent'].get('call_s') for k in (2, 3)]
        return row
    finally:
        app.cleanup()


def main(argv):
    port = 8796
    if '--port' in argv:
        i = argv.index('--port')
        port = int(argv[i + 1])
        del argv[i:i + 2]
    if port == 8765:
        raise SystemExit('Port 8765 is the owner\'s app; give another.')
    for path in [Path(a) for a in argv] or PARTS:
        print(json.dumps(one(port, path.resolve())), flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
