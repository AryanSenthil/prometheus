"""Shows Prometheus.exe a hand-made quick draft and checks what it draws (job quick-window, 18 December 2026).

    python -B prometheus/native/tests/draft_window.py --port 8783 [--step housing.step] [--out FOLDER] [--only draft,...]

The tool server on this branch does not write the `draft` block yet (job quick-app adds it), so this script writes
a session folder by hand, by the contract (`.swarm/b3/briefs/CONTRACT.md` section 2), and serves it with a small
stand-in for the tool server that answers only what the window asks: GET /tools, GET /bridge/next, POST /bridge/*,
GET /result/<file>. The window joins it (it answers /tools), reads session.json from --out (passed as --home) for
the STEP file, draws, saves a picture and writes its report, then quits. Four cases, one window run each:

    draft      no exact build; draft status "draft"          the 11 lumps drawn striped, numbered, one arrow each,
                                                             the issue list names them and says "draft, not proved"
    checking   the exact build is still going on (checking   the draft stays drawn, the line says "Checking: ...",
               on the file part), with an older exact build  the older build's caught steel is not drawn
    checked    an exact build with 2 caught lumps; draft      nothing of the draft; the 2 exact lumps drawn
               status "checked"
    stale      no exact build; draft status "stale"           nothing of the draft

The draft itself is `housing-draft.json` beside this file: Codex Sol's quick mold (`quickmold.quick`) run on the
synthetic housing, frozen, each lump named by its feature's first words. `--refresh-draft PATH/quickmold.py` makes
it again. The STEP file: --step, else prometheus/tests/parts/quick/housing.step, else incoming/parts/housing.step.
Each lump's mesh is a cube of its volume at its point, as the contract's stand-in allows.
Exits 0 only when every check of every case run holds. Nothing here touches any other port or the decision log.
"""
import argparse
import json
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
REPO = NATIVE.parent.parent
EXE = NATIVE / 'build' / 'Prometheus.exe'
DRAFT = HERE / 'housing-draft.json'
PART = 'housing'


# ------------------------------------------------------------------------------------------------ the session folder
def stl(path, tri):
    """Triangles [[x,y,z]*3, ...] -> binary STL."""
    import numpy as np
    t = np.asarray(tri, dtype=np.float32).reshape(-1, 3, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    rec = np.zeros(len(t), dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]))
    rec['n'], rec['v'] = n, t
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'\0' * 80 + struct.pack('<I', len(t)) + rec.tobytes())


def cube(at, mm3):
    """A closed cube of volume mm3 (at least 1 mm a side) centred at `at`, outward triangles."""
    h = max(1.0, mm3 ** (1 / 3)) / 2
    c = [[at[0] + (h if i & 1 else -h), at[1] + (h if i & 2 else -h), at[2] + (h if i & 4 else -h)] for i in range(8)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [[c[q[0]], c[q[1 + t]], c[q[2 + t]]] for q in quads for t in (0, 1)]


def body(step):
    """The part's triangles and face runs, read as the engine reads them (engine.cad at 0.02 mm), without workers."""
    sys.path.insert(0, str(REPO))
    from prometheus.engine import cad
    shape = cad.solids_in(str(step))[0]
    counts = []
    tri = cad.triangles(shape, 0.02, counts)
    runs, first = [], 0
    for n in counts:
        runs.append([first, n])
        first += n
    return tri, runs


def write_case(case, out, step, draft, tri, runs):
    """One session folder for one case; returns its folder name (the session)."""
    session = f'draft-window-{case}'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'session.json').write_text(json.dumps(dict(format='prometheus-session-2', file=str(step),
                                                         parts=[dict(name=PART, solid=0)], current=PART, decisions=[]), indent=1))
    stl(folder / 'bodies' / f'{PART}-0.stl', tri)
    block = json.loads(json.dumps(draft))
    block['status'] = {'checked': 'checked', 'stale': 'stale'}.get(case, 'draft')
    for lump in block['lumps']:
        lump['mesh'] = f"builds/quick/draft-{lump['n']}.stl"
        stl(folder / lump['mesh'], cube(lump['at'], lump['mm3']))
    file_part = dict(name=PART, mesh=f'bodies/{PART}-0.stl', built=case == 'checked', pull=None, faces=runs, draft=block)
    parts = []
    if case in ('checked', 'checking'):
        # an exact build: two caught lumps (cubes at draft lumps 1 and 10), no pieces; for "checking" an older one
        caught = []
        for k, n in enumerate((1, 10)):
            lump = next(x for x in block['lumps'] if x['n'] == n)
            mesh = f'builds/exact/caught-{k + 1}.stl'
            stl(folder / mesh, cube(lump['at'], lump['mm3'] * 0.8))
            caught.append(dict(name=f'caught-{k + 1}', note='held above and below along the pull', at=lump['at'],
                               mm3=round(lump['mm3'] * 0.8, 1), mesh=mesh, ways=[]))
        parts.append(dict(name=PART, pull=[0, 0, 1], pieces=[], caught=caught))
        file_part['pull'] = [0, 0, 1]
    if case == 'checking':
        file_part['built'] = True
        file_part['checking'] = dict(words='the exact build of pull +Z, 6 s so far', stage='halves')
    mold = dict(format='prometheus-mold-3', engine='prometheus', session=session, file=step.name, current=PART,
                said=f'Case {case}, written by hand for the window.', parts=parts, file_parts=[file_part])
    (folder / 'mold.json').write_text(json.dumps(mold, indent=1))
    return session


# ------------------------------------------------------------------------------------------------ the stand-in
def serve(port, folder, version, posts, jobs=(), wait=1.0):
    jobs = [dict(job, n=k) for k, job in enumerate(jobs, 1)]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, kind='application/json'):
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == '/tools':
                return self.send(200, json.dumps(dict(tools=[])).encode())
            if u.path == '/bridge/next':
                msg = dict(version=version)
                if parse_qs(u.query).get('have', [''])[0] == version:
                    if jobs:                           # the window has the result: hand it the next job (--job)
                        msg['job'] = jobs.pop(0)
                    elif wait:
                        time.sleep(wait)               # nothing new: answer slowly, as a long wait would
                return self.send(200, json.dumps(msg).encode())
            if u.path.startswith('/result/'):
                rel = unquote(u.path[len('/result/'):])
                target = (folder / rel).resolve()
                if folder.resolve() in target.parents and target.is_file():
                    return self.send(200, target.read_bytes(), 'application/octet-stream')
            return self.send(404, b'{}')

        def do_POST(self):
            n = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(n)
            try:
                posts.append(dict(path=urlparse(self.path).path, body=json.loads(body or b'null')))
            except ValueError:
                posts.append(dict(path=urlparse(self.path).path, body=None))
            self.send(200, b'{}')

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False         # on Windows reuse would let two servers share the port unseen

        def handle_error(self, request, client_address):
            pass                            # the window closing its connections as it quits

    server = Server(('127.0.0.1', port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def port_taken(port):
    """True when something already answers a connection on the port (the window would join that instead)."""
    import socket
    with socket.socket() as s:
        s.settimeout(1.0)
        return s.connect_ex(('127.0.0.1', port)) == 0


# ------------------------------------------------------------------------------------------------ the checks
def check(case, rep, n_lumps):
    """(fact, held) pairs for one case's report."""
    facts = []
    def need(ok, words):
        facts.append((words, bool(ok)))
    drafts = rep.get('caught', {}).get('drafts') or []
    d = drafts[0] if drafts else {}
    issues = (rep.get('panels') or {}).get('issues') or {}
    pins = rep.get('caught', {}).get('pins') or []
    moves = rep.get('caught', {}).get('draft_moves') or []
    stripes = {s['lump']: s for s in rep.get('caught', {}).get('stripes') or []}
    need(not rep.get('problems'), f"no problems in the report ({rep.get('problems')})")
    need(d.get('status') == ('checked' if case == 'checked' else 'stale' if case == 'stale' else 'draft'), f"draft status read as {d.get('status')}")
    if case in ('draft', 'checking'):
        lumps = d.get('lumps') or []
        need(d.get('drawn') is True, 'the draft is drawn')
        need(len(lumps) == n_lumps, f'{len(lumps)} of {n_lumps} draft lumps drawn')
        need(all(x['object'] and x['triangles'] == 12 for x in lumps), 'every draft lump has its mesh object (12 triangles, a cube)')
        need(all(x['stripes'] == 12 for x in lumps), "every draft lump's own mesh carries the stripes (12 triangles each)")
        shown = [s for s in stripes.values() if s['lump'].startswith('draft ') and s['shown']]
        need(len(shown) == n_lumps, f'{len(shown)} of {n_lumps} draft stripe objects shown')
        nos = sorted(p['no'] for p in pins if p['lump'].startswith('draft '))
        need(nos == list(range(1, n_lumps + 1)), f'balloons numbered {nos}')
        drawn = [m for m in moves if m.get('drawn')]
        need(len(drawn) == n_lumps, f'{len(drawn)} of {n_lumps} proposed-move arrows drawn ({[m["label"] for m in drawn][:3]}...)')
        need(issues.get('says') == 'draft, not proved', f"the list says {issues.get('says')!r} once, in its header")
        rows = issues.get('rows') or []
        need(len(rows) == n_lumps and all(r['draft'] for r in rows), f'{len(rows)} rows, all draft')
        need([r['n'] for r in rows] == list(range(1, n_lumps + 1)), 'rows numbered as the balloons')
        need(all(r['words'] and 'proved' not in r['words'] for r in rows), f"each row names its lump ({rows[0]['words'] if rows else ''!r}, ...)")
        need(d.get('exact_lumps') == 0, f"no exact caught steel drawn ({d.get('exact_lumps')})")
    else:
        need(d.get('drawn') is False and not d.get('lumps'), 'nothing of the draft is drawn')
        need(not any(p['lump'].startswith('draft ') for p in pins), 'no draft balloon')
        need(not moves, 'no proposed-move arrow')
        need(issues.get('says') != 'draft, not proved', 'the list does not say draft')
    if case == 'checked':
        need(d.get('exact_lumps') == 2, f"the 2 exact lumps drawn ({d.get('exact_lumps')})")
        need(sorted(p['no'] for p in pins) == [1, 2], f"balloons {sorted(p['no'] for p in pins)}")
    if case == 'checking':
        line = (rep.get('panels') or {}).get('status_line') or ''
        need(line.startswith('Checking: '), f'the status line says {line!r}')
        need(d.get('checking'), 'the report names the part as checking')
    if case == 'stale':
        need(not issues, 'no issue list (nothing caught is drawn)')
    return facts


def run_case(case, args, out, step, draft, tri, runs):
    session = write_case(case, out, step, draft, tri, runs)
    folder = out / session
    posts = []
    server = serve(args.port, folder, f'{case}-{int(time.time())}', posts, [json.loads(j) for j in args.job],
                   0.0 if args.fast_next else 1.0)
    shot, report = out / f'{case}.png', out / f'{case}.json'
    for f in (shot, report):
        f.unlink(missing_ok=True)
    t0 = time.time()
    try:
        cmd = [str(EXE), '--port', str(args.port), '--home', str(out), '--shot', str(shot), '--report', str(report),
               '--size', args.size, '--settle', '2', '--quit', '--timeout', '90'] + sum((['--test', t] for t in args.test), []) + args.arg
        proc = subprocess.run(cmd, timeout=150)
    finally:
        server.shutdown()
        server.server_close()
    (out / f'{case}-posts.json').write_text(json.dumps(posts, indent=1), encoding='utf-8')   # what the window sent
    seconds = time.time() - t0
    rep = json.loads(report.read_text(encoding='utf-8')) if report.is_file() else {}
    facts = check(case, rep, len(draft['lumps'])) if rep else [('the window wrote its report', False)]
    facts.insert(0, (f'the window ran and quit (exit {proc.returncode}, {seconds:.1f} s), picture {shot.name}', proc.returncode == 0 and shot.is_file()))
    return facts


def refresh(quickmold, step):
    """Freezes Sol's quick mold on the housing into the contract's draft block (status and meshes are added per case)."""
    sys.path.insert(0, str(Path(quickmold).resolve().parent))
    import quickmold as q
    r = q.quick(str(step))
    lumps = []
    for n, l in enumerate(r['lumps'], 1):
        feature = l.get('feature') or ''
        a = l.get('action') or {}
        lumps.append(dict(n=n, name=feature.split(',')[0] if feature else l['name'], feature=feature,
                          at=[round(v, 3) for v in l['at']], mm3=round(l['mm3'], 1),
                          action=dict(kind=a.get('kind', 'none'), dir=[round(v, 4) for v in a.get('dir', [0, 0, 0])],
                                      frees=round(a.get('frees', 0), 3))))
    block = dict(status='draft', pull=r['pull'], pulls=[dict(dir=[round(v, 4) for v in p['dir']], caught_mm3=round(p['caught_mm3'], 1),
                                                              lumps=p['lumps'], note=p['note']) for p in r['pulls']],
                 lumps=lumps, made_by='quickmold.quick on the synthetic housing, frozen; names are the features\' first words')
    DRAFT.write_text(json.dumps(block, indent=1) + '\n', encoding='utf-8')
    print(f'wrote {DRAFT.name}: {len(lumps)} lumps, pull {r["pull"]}')


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--step')
    ap.add_argument('--out', default=str(NATIVE / 'build' / 'draft-window'))
    ap.add_argument('--only', default='draft,checking,checked,stale')
    ap.add_argument('--size', default='1600x900')
    ap.add_argument('--test', action='append', default=[], help='passed on to the window as --test KEY=VALUE')
    ap.add_argument('--arg', action='append', default=[], help='passed on to the window as it is (repeat for each word)')
    ap.add_argument('--job', action='append', default=[], help='a bridge job for the window, as JSON {"call": ..., "args": {...}}; '
                                                                 'its answer is in <case>-posts.json')
    ap.add_argument('--refresh-draft', metavar='QUICKMOLD_PY')
    ap.add_argument('--fast-next', action='store_true', help='answer /bridge/next at once: the window is always mid-call '
                                                              'when it quits (tries the shutdown race in app.cpp)')
    args = ap.parse_args()
    if args.port == 8765:
        sys.exit('8765 is the owner\'s own app; pick another port.')
    if port_taken(args.port):
        sys.exit(f'Something already listens on port {args.port}; the window would join it. Pick a free port.')
    step = Path(args.step) if args.step else next((p for p in (REPO / 'prometheus/tests/parts/quick/housing.step',
                                                                REPO / 'incoming/parts/housing.step') if p.is_file()), None)
    if not step or not step.is_file():
        sys.exit('No housing.step: give --step.')
    step = step.resolve()
    if args.refresh_draft:
        refresh(args.refresh_draft, step)
    if not EXE.is_file():
        sys.exit(f'No {EXE.name}: run prometheus\\native\\build.bat first.')
    draft = json.loads(DRAFT.read_text(encoding='utf-8'))
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    tri, runs = body(step)
    failed = 0
    for case in args.only.split(','):
        facts = run_case(case, args, out, step, draft, tri, runs)
        bad = [w for w, ok in facts if not ok]
        failed += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'}  {case:<9} {len(facts) - len(bad)}/{len(facts)} facts hold")
        for w, ok in facts:
            print(f"      {'ok ' if ok else 'NO '} {w}")
    print(f'pictures and reports in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
