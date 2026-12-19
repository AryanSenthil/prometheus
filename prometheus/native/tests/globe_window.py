"""The corner axes turn the view, the faint globe follows the part, the Comment card is gone (job globe, round 4).

    python -B prometheus/native/tests/globe_window.py --port 8811 [--out FOLDER] [--only main,space] [--size 1600x900]

The owner's three window changes of 18 December 2026, checked through the window's own message path. A stand-in for
the tool server (draft_window.py's) serves the synthetic housing with an exact build whose two halves reach far above
the part, so the mold's middle is not the part's. The window joins it, runs scripted steps (`--section-test`: one
window message a frame, as a hand's mouse and keys arrive) and records, after each step, the camera, the section
state, the last click and the panels' own report of the faint globe (where it was drawn, round what, with which
camera) and of the corner axes (where each axis end is). Facts are read from those records:

    main    the globe sits on the part's middle at the start; a click on the +X end looks along +X; a left drag that
            starts on the corner turns the view by the window's own rate (0.0062 rad a CSS pixel), up stays up, and
            it lays no cut, picks nothing and clicks nothing even with Section waiting for a face and the release
            over the part; a drag that starts and ends on the +Y end does not look along +Y; after a middle-button
            pan, a right-button pan, a Shift+left pan, a wheel zoom and a turn, the globe's centre is the projection
            of the part's middle (within 3 px) and its radius follows the part's size on screen; C opens nothing (H
            after it still homes the view) and neither the state nor the report has a comment
    space   made-up 3D mouse packets slide and push the cap (`--space-test --test space.slide=1`): mid-slide the
            globe's centre is the projection of the part's middle and the view has moved and zoomed

The part's middle and size are computed here from the STEP file's own triangles (the engine's reader), not taken from
the window; the projection is computed here from the camera the window reports for the frame the globe was drawn in.
Exits 0 only when every fact of every run holds. Nothing here touches any other port or the decision log.
"""
import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import draft_window as dw  # noqa: E402  (the stand-in, the STL writer and the STEP reader)

NATIVE = HERE.parent
REPO = NATIVE.parent.parent
EXE = NATIVE / 'build' / 'Prometheus.exe'
PART = 'housing'
TURN = 0.0062          # radians a CSS pixel: the window's turn (viewer.cpp, the browser's rate)
NEAR_PX = 3.0          # the globe's centre and radius within this many window pixels of the expected


# ------------------------------------------------------------------------------------------------ small vectors
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def norm(a): return math.sqrt(dot(a, a))


def project(cam, p):
    """A world point to window pixels with the reported camera (orthographic, as the window's view)."""
    W, H = cam['size']
    k = H / cam['mm_high']
    right = cross(cam['dir'], cam['up'])
    v = sub(p, cam['at'])
    return [W / 2 + dot(v, right) * k, H / 2 - dot(v, cam['up']) * k]


def yaw_pitch(frm):
    return math.atan2(frm[1], frm[0]), math.asin(max(-1.0, min(1.0, frm[2])))


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


# ------------------------------------------------------------------------------------------------ the session
def box(lo, hi):
    """A closed box, outward triangles."""
    c = [[hi[0] if i & 1 else lo[0], hi[1] if i & 2 else lo[1], hi[2] if i & 4 else lo[2]] for i in range(8)]
    quads = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return [[c[q[0]], c[q[1 + t]], c[q[2 + t]]] for q in quads for t in (0, 1)]


def write_session(out, step, tri, runs, lo, hi):
    session = 'globe-window'
    folder = out / session
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'session.json').write_text(json.dumps(dict(format='prometheus-session-2', file=str(step),
                                                         parts=[dict(name=PART, solid=0)], current=PART, decisions=[]), indent=1))
    dw.stl(folder / 'bodies' / f'{PART}-0.stl', tri)
    mid_z = (lo[2] + hi[2]) / 2
    span = max(hi[0] - lo[0], hi[1] - lo[1])
    # halves far bigger above the part than below it, so the mold's middle (what fit frames) is well off the part's
    cav_lo, cav_hi = [lo[0] - 15, lo[1] - 15, mid_z], [hi[0] + 15, hi[1] + 15, hi[2] + span * 0.8]
    core_lo, core_hi = [lo[0] - 15, lo[1] - 15, lo[2] - 15], [hi[0] + 15, hi[1] + 15, mid_z]
    dw.stl(folder / 'builds' / 'exact' / 'cavity.stl', box(cav_lo, cav_hi))
    dw.stl(folder / 'builds' / 'exact' / 'core.stl', box(core_lo, core_hi))
    pieces = [dict(name='cavity', role='cavity', moves=[dict(dir=[0, 0, 1], mm=round(span * 0.6, 1))], mesh='builds/exact/cavity.stl'),
              dict(name='core', role='core', moves=[], mesh='builds/exact/core.stl')]
    parts = [dict(name=PART, pull=[0, 0, 1], pieces=pieces, caught=[])]
    file_part = dict(name=PART, mesh=f'bodies/{PART}-0.stl', built=True, pull=[0, 0, 1], faces=runs)
    mold = dict(format='prometheus-mold-3', engine='prometheus', session=session, file=step.name, current=PART,
                said='Written by hand for the globe test.', parts=parts, file_parts=[file_part])
    (folder / 'mold.json').write_text(json.dumps(mold, indent=1))
    return folder


# ------------------------------------------------------------------------------------------------ the steps
def corner(name):
    return {'report': ['panels', 'corner', name]}


def corner_end(axis):
    return {'report': ['panels', 'corner', 'ends', axis]}


def main_steps(middle):
    return [
        {'waitFor': PART, 'settle': 2},
        {'record': 'start'},
        {'click': corner_end('+X'), 'label': 'click_x'}, {'wait': 0.5},
        {'record': 'after_click_x'},
        {'key': 'H'}, {'wait': 0.5},
        {'record': 'home'},
        # Section waits for a face; a left drag from the corner's middle released over the part's middle
        {'key': 'S'}, {'wait': 0.4},
        {'record': 'choosing'},
        {'drag': {'from': corner('middle'), 'to': {'world': middle}, 'steps': 24}, 'label': 'corner_drag'}, {'wait': 0.6},
        {'record': 'after_corner_drag'},
        {'key': 'ESC'}, {'wait': 0.4},
        # a drag that starts on the +Y end, goes out 50 px and back, and is let go on the +Y end
        {'record': 'before_drag_back'},
        {'drag': {'from': corner_end('+Y'), 'by': [-50, 30], 'back': True, 'steps': 12}, 'label': 'drag_back'}, {'wait': 0.6},
        {'record': 'after_drag_back'},
        {'key': 'H'}, {'wait': 0.5},
        {'record': 'home2'},
        # pans: middle button, right button, Shift+left
        {'drag': {'from': 'empty', 'by': [170, 90], 'button': 'middle', 'steps': 16}, 'label': 'pan_middle'}, {'wait': 0.6},
        {'record': 'pan_middle'},
        {'drag': {'from': 'empty', 'by': [120, -140], 'button': 'right', 'steps': 16}, 'label': 'pan_right'}, {'wait': 0.6},
        {'record': 'pan_right'},
        {'drag': {'from': 'empty', 'by': [-60, 70], 'shift': True, 'steps': 16}, 'label': 'pan_shift'}, {'wait': 0.6},
        {'record': 'pan_shift'},
        # a zoom at the cursor, then a turn from the corner, with the part off the middle
        {'wheel': 'empty', 'notches': 3, 'label': 'zoom'}, {'wait': 0.6},
        {'record': 'zoom'},
        {'drag': {'from': corner('middle'), 'by': [-90, 25], 'steps': 18}, 'label': 'turn'}, {'wait': 0.6},
        {'record': 'turn'},
        # C opens nothing: H right after it still reaches the view
        {'key': 'C'}, {'wait': 0.4}, {'key': 'H'}, {'wait': 0.6},
        {'record': 'after_c_h'},
    ]


def space_steps():
    return [
        {'waitFor': PART, 'settle': 2},
        {'waitSpaceEvents': 40},
        {'record': 'slid'},
        {'wait': 0.5},
    ]


# ------------------------------------------------------------------------------------------------ the facts
class Facts:
    def __init__(self):
        self.list = []

    def need(self, ok, words):
        self.list.append((words, bool(ok)))
        return bool(ok)


def globe_on_part(F, rec, name, middle, radius):
    """The globe was drawn, its centre on the projection of the part's middle, its radius the part's size on screen."""
    g = ((rec or {}).get('panels') or {}).get('globe') or {}
    if not F.need(g.get('shown'), f'{name}: the faint globe is drawn ({g.get("why", "")})'):
        return None
    cam = g['camera']
    want = project(cam, middle)
    off = math.dist(want, g['centre'])
    F.need(off <= NEAR_PX, f'{name}: the globe centre {fmt(g["centre"])} is the projection of the part\'s middle {fmt(want)}: '
                           f'{off:.1f} px apart (at most {NEAR_PX:.0f})')
    want_r = radius * 1.06 * cam['size'][1] / cam['mm_high']
    F.need(abs(g['r_px'] - want_r) <= NEAR_PX, f'{name}: radius {g["r_px"]:.1f} px for the part\'s {want_r:.1f} px '
                                               f'(half its box diagonal x 1.06, at {cam["mm_high"]:.1f} mm high)')
    return want


def fmt(p):
    return '(' + ', '.join(f'{v:.1f}' for v in p) + ')'


def untouched(F, rec, name):
    """Nothing in the view under a corner drag: no cut, no click, no mark, nothing picked out."""
    sec = rec.get('section') or {}
    F.need(not sec.get('on') and rec.get('lastClick') is None and rec.get('marks', 0) == 0 and not rec.get('highlighted'),
           f'{name}: no cut laid ({sec.get("on")}), no click ({rec.get("lastClick")}), no mark ({rec.get("marks")}), '
           f'nothing picked out ({rec.get("highlighted")!r})')


def check_main(out, posts, middle, radius):
    F = Facts()
    R = out.get('main') or {}
    rep = R.get('report') or {}
    F.need(R.get('done'), 'the scripted steps all ran')
    bad = [k for k in R if k.endswith('-problem')]
    F.need(not bad, f'no step failed ({[R[k] for k in bad]})')
    F.need(not rep.get('problems'), f'no problems in the window\'s report ({rep.get("problems")})')

    start = R.get('start', {})
    globe_on_part(F, start, 'start', middle, radius)

    # the corner: a click on an axis end still looks along it
    a = R.get('after_click_x', {})
    frm = (a.get('view') or {}).get('from') or [0, 0, 0]
    looks = ((a.get('panels') or {}).get('corner') or {}).get('looks')
    F.need(norm(sub(frm, [1, 0, 0])) < 1e-3 and looks == 1, f'a click on the +X end looks along +X: from {fmt(frm)}, looks {looks}')

    # the corner drag turns, by the window's own rate, and touches nothing in the view
    b, c, d = R.get('choosing', {}), R.get('after_corner_drag', {}), R.get('corner_drag', {})
    F.need((b.get('section') or {}).get('picking'), 'S waits for a face before the corner drag')
    cn = ((b.get('panels') or {}).get('corner') or {})
    dpi = cn.get('dpi_scale') or 1.0
    if b.get('view') and c.get('view') and d.get('from'):
        y0, p0 = yaw_pitch(b['view']['from'])
        y1, p1 = yaw_pitch(c['view']['from'])
        dx, dy = d['to'][0] - d['from'][0], d['to'][1] - d['from'][1]
        want_y = wrap(-dx * TURN / dpi)
        want_p = max(-1.5533, min(1.5533, p0 + dy * TURN / dpi)) - p0
        got_y, got_p = wrap(y1 - y0), p1 - p0
        F.need(abs(got_y - want_y) < 0.02 and abs(got_p - want_p) < 0.02,
               f'a drag from the corner\'s middle by {dx:.0f}, {dy:.0f} px turns the view: yaw {math.degrees(got_y):.1f} deg '
               f'(want {math.degrees(want_y):.1f}), pitch {math.degrees(got_p):.1f} deg (want {math.degrees(want_p):.1f})')
        up = ((c.get('panels') or {}).get('globe') or {}).get('camera', {}).get('up')
        dr = ((c.get('panels') or {}).get('globe') or {}).get('camera', {}).get('dir')
        if up and dr:
            F.need(abs(norm(up) - 1) < 1e-6 and abs(dot(up, dr)) < 1e-6 and up[2] > 0.01,
                   f'after it the up vector is sane: {fmt(up)} (unit, square to the view, +Z side up)')
    else:
        F.need(False, 'the corner drag was recorded')
    untouched(F, c, 'after the corner drag')
    F.need((c.get('section') or {}).get('picking'), 'S still waits for a face after the corner drag (the drag did not use it)')
    F.need(((c.get('panels') or {}).get('corner') or {}).get('looks') == 1, 'the corner drag did not look along an axis')

    # a drag that ends on an axis does not also look along it
    e, f = R.get('before_drag_back', {}), R.get('after_drag_back', {})
    fe, ff = (e.get('view') or {}).get('from'), (f.get('view') or {}).get('from')
    lk = ((f.get('panels') or {}).get('corner') or {}).get('looks')
    if fe and ff:
        F.need(norm(sub(fe, ff)) < 1e-4 and lk == 1 and norm(sub(ff, [0, 1, 0])) > 0.05,
               f'a drag that starts and ends on the +Y end does not look along +Y: from {fmt(fe)} -> {fmt(ff)}, looks {lk}')
    else:
        F.need(False, 'the drag back to +Y was recorded')
    untouched(F, f, 'after the drag back')

    # pans, zoom, turn: the globe stays on the part
    home = R.get('home2', {})
    home_px = globe_on_part(F, home, 'home', middle, radius)
    prev = home_px
    for name in ('pan_middle', 'pan_right', 'pan_shift'):
        r = R.get(name, {})
        moved_from = norm(sub((r.get('view') or {}).get('from') or [9, 9, 9], (home.get('view') or {}).get('from') or [0, 0, 0]))
        F.need(moved_from < 1e-4, f'{name}: the view did not turn ({moved_from:.2g})')
        got = globe_on_part(F, r, name, middle, radius)
        if got and prev:
            F.need(math.dist(got, prev) > 40, f'{name}: the part moved on screen by {math.dist(got, prev):.0f} px (a pan happened)')
        prev = got or prev
        untouched(F, r, name)
    z = R.get('zoom', {})
    hz = ((home.get('view') or {}).get('mmHigh') or 0, (R.get('pan_shift', {}).get('view') or {}).get('mmHigh') or 0, (z.get('view') or {}).get('mmHigh') or 0)
    F.need(hz[2] and hz[1] and hz[2] < hz[1] * 0.95, f'zoom: the wheel zoomed in, {hz[1]} -> {hz[2]} mm high')
    globe_on_part(F, z, 'zoom', middle, radius)
    t = R.get('turn', {})
    tf, zf = (t.get('view') or {}).get('from'), (z.get('view') or {}).get('from')
    F.need(tf and zf and norm(sub(tf, zf)) > 0.2, f'turn: the corner drag turned the view ({fmt(zf or [0, 0, 0])} -> {fmt(tf or [0, 0, 0])})')
    globe_on_part(F, t, 'turn', middle, radius)

    # C opens nothing: H after it still homes the view; no comment in the state or the report
    ch = R.get('after_c_h', {})
    hv, cv = home.get('view') or {}, ch.get('view') or {}
    if hv and cv:
        F.need(norm(sub(hv['from'], cv['from'])) < 1e-4 and norm(sub(hv['target'], cv['target'])) < 0.5,
               f'after C, H still reaches the view: home again (from {fmt(cv["from"])}, target {fmt(cv["target"])})')
    else:
        F.need(False, 'the record after C and H was written')
    F.need('comment' not in rep, f'the window\'s report has no comment state ({list(rep.get("comment", {}))[:3]})')
    states = [p['body'] for p in posts if p['path'] == '/bridge/done' and isinstance(p.get('body'), dict)]
    st = next((s.get('result') for s in states if isinstance(s.get('result'), dict) and s['result'].get('window') == 'native'), None)
    F.need(st is not None, 'the window answered the state call')
    if st is not None:
        F.need('comment' not in st, f'the state the tools read has no comment ({st.get("comment")})')
    return F.list


def check_space(out, middle, radius, home_rec):
    F = Facts()
    R = out.get('space') or {}
    rep = R.get('report') or {}
    F.need(R.get('done'), 'the scripted steps all ran')
    F.need(not rep.get('problems'), f'no problems in the window\'s report ({rep.get("problems")})')
    s = R.get('slid', {})
    F.need((s.get('space_events') or 0) >= 40, f'{s.get("space_events")} made-up 3D mouse reports taken before the record (40 wanted)')
    got = globe_on_part(F, s, 'mid-slide', middle, radius)
    hg = ((home_rec or {}).get('panels') or {}).get('globe') or {}
    sg = (s.get('panels') or {}).get('globe') or {}
    if got and hg.get('shown') and sg.get('shown'):
        hp = project(hg['camera'], middle)
        F.need(math.dist(got, hp) > 40, f'mid-slide: the part moved {math.dist(got, hp):.0f} px on screen from the home view')
        F.need(sg['camera']['mm_high'] < hg['camera']['mm_high'] * 0.97,
               f'mid-slide: pushing the cap zoomed in ({hg["camera"]["mm_high"]:.1f} -> {sg["camera"]["mm_high"]:.1f} mm high)')
        F.need(norm(sub(sg['camera']['dir'], hg['camera']['dir'])) < 1e-4, 'mid-slide: the view did not turn')
    return F.list


# ------------------------------------------------------------------------------------------------ one window run
def run(name, args, out, folder, steps, extra, jobs=()):
    posts = []
    server = dw.serve(args.port, folder, f'{name}-{int(time.time())}', posts, list(jobs), 1.0)
    shot, report, test_out, test_in = (out / f'{name}.png', out / f'{name}.json', out / f'{name}-steps-out.json', out / f'{name}-steps.json')
    for f in (shot, report, test_out):
        f.unlink(missing_ok=True)
    test_in.write_text(json.dumps(dict(out=str(test_out), quit=True, steps=steps), indent=1), encoding='utf-8')
    t0 = time.time()
    code = None
    try:
        cmd = [str(EXE), '--port', str(args.port), '--home', str(out), '--shot', str(shot), '--report', str(report),
               '--size', args.size, '--settle', '2', '--section-test', str(test_in)] + extra
        proc = subprocess.Popen(cmd)
        try:
            code = proc.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            proc.kill()                    # only the window this run started, by its own handle
            proc.wait(timeout=20)
            code = 'killed after %d s' % args.timeout
    finally:
        server.shutdown()
        server.server_close()
    (out / f'{name}-posts.json').write_text(json.dumps(posts, indent=1), encoding='utf-8')
    rec = json.loads(test_out.read_text(encoding='utf-8')) if test_out.is_file() else {}
    return rec, posts, code, time.time() - t0, shot.is_file()


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--port', type=int, required=True)
    ap.add_argument('--out', default=str(NATIVE / 'build' / 'globe-window'))
    ap.add_argument('--only', default='main,space')
    ap.add_argument('--size', default='1600x900')
    ap.add_argument('--step')
    ap.add_argument('--timeout', type=int, default=150, help='seconds before a window run is given up and closed')
    args = ap.parse_args()
    if args.port == 8765:
        sys.exit('8765 is the owner\'s own app; pick another port.')
    if dw.port_taken(args.port):
        sys.exit(f'Something already listens on port {args.port}; the window would join it. Pick a free port.')
    step = Path(args.step) if args.step else REPO / 'prometheus/tests/parts/quick/housing.step'
    if not step.is_file():
        sys.exit(f'No {step}: give --step.')
    step = step.resolve()
    if not EXE.is_file():
        sys.exit(f'No {EXE.name}: build the window first.')
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    tri, runs = dw.body(step)
    xs = [v for t in tri for v in t]
    lo = [min(v[i] for v in xs) for i in range(3)]
    hi = [max(v[i] for v in xs) for i in range(3)]
    middle = [(lo[i] + hi[i]) / 2 for i in range(3)]
    radius = norm(sub(hi, lo)) / 2
    print(f'part {step.name}: middle {fmt(middle)} mm, box {fmt(sub(hi, lo))} mm (from its own triangles)')
    folder = write_session(out, step, tri, runs, lo, hi)
    results, failed, recs = {}, 0, {}
    for name in args.only.split(','):
        if name == 'main':
            rec, posts, code, secs, shot = run('main', args, out, folder, main_steps(middle), [], jobs=[dict(call='state', args={})])
            recs['main'] = rec
            facts = check_main({'main': rec}, posts, middle, radius)
        elif name == 'space':
            rec, posts, code, secs, shot = run('space', args, out, folder, space_steps(), ['--space-test', '--test', 'space.slide=1'])
            recs['space'] = rec
            home = (recs.get('main') or {}).get('home2')
            if home is None and (out / 'main-steps-out.json').is_file():      # an earlier main run in the same folder
                home = json.loads((out / 'main-steps-out.json').read_text(encoding='utf-8')).get('home2')
            facts = check_space({'space': rec}, middle, radius, home)
        else:
            sys.exit(f'No run named {name}: main or space.')
        facts.insert(0, (f'the window ran and closed itself (exit {code}, {secs:.1f} s), picture {name}.png', code == 0 and shot))
        bad = [w for w, ok in facts if not ok]
        failed += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'}  {name:<6} {len(facts) - len(bad)}/{len(facts)} facts hold")
        for w, ok in facts:
            print(f"      {'ok ' if ok else 'NO '} {w}")
    print(f'records, pictures and reports in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
