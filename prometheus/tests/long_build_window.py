"""The long build, seen through the tools and the built window: the proof for build round 3, pick 3.

    python -B prometheus/tests/long_build_window.py --port 8786 --part <file.step> --out <folder> [--ceiling S]
           [--budget S] [--direction x,y,z] [--size 1024x640] [--then guess]

Starts its own app on --port with a fresh --home (never 8765), opens the part and sets the pull. While the exact build
is still checking it starts the built window (prometheus/native/build/Prometheus.exe, from build.bat) headless with
--shot and --report, and asks the tools that answer during the wait (caught, decisions, view, picture, free_lump,
wait_build with a short wait). It watches mold.json until the exact result lands, asks wait_build and picture again,
then starts a second window for a shot of the landed result. Every process it starts is stopped by its own handle.

Writes into --out: during.png and during.json (the first window's shot and report, taken while checking),
picture-during.jpg and picture-after.jpg (the live window through the picture tool, before and after the result
landed), after.png and after.json (the second window), summary.json (every answer, time and count) and prints one
line per fact. Red pixels are counted in each PNG: pixels whose red is 60 or more above both green and blue (the
caught colours are #e5483f and #7c1d18), leaving out the axis marker in the top right corner (its X is red: 497 such
pixels in a 1024x640 shot with nothing caught).

During the wait the part's quick draft stays on screen under the checking line (CONTRACT.md section 3): its lumps are
drawn striped in the caught red, and the window's report lists them under caught.drafts (named `draft <n>`, with
`exact_lumps` 0 for the part). Only exact lumps count as caught here. A red pixel cannot tell a striped draft lump from
caught steel, so during the wait the red count must be 0 when no draft is drawn, and when one is drawn the window's own
report must say it drew no exact lump and the list must say "draft, not proved".

With --then guess (build round 5, job check) the script calls guess as soon as set_pull answers that it is checking.
That ends the pull's build and starts one that proves the halves first (about 8 s on housing-big) and then guesses
pieces (about 7 s more): a stretch in which the part is still checking and a proved checkpoint exists. The first
window is started only once mold.json says the halves are proved (stage pieces, guess or finishing), and must draw
the proved pieces (at least the two halves) and no exact caught lump. With --ceiling longer than the halves and
shorter than the halves and the guess together (12 s), the build stops with proved halves: no first window is
started (the stop comes too soon after the halves for one), and the second window must draw the last proved pieces,
no exact caught lump, and a line that says it stopped and what stage it had reached (not "No proved build").
Plain standard library."""
import base64
import json
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / 'prometheus' / 'native' / 'build' / 'Prometheus.exe'
STOCK_NOTE = 'not worked out within the time budget'


CORNER = 160         # pixels: the axis marker's square in the top right corner, left out of the red count


def png_red(path):
    """(width, height, red pixels) of an 8-bit RGB or RGBA PNG, decoded here (zlib and the five row filters), the
    axis marker's corner left out."""
    data = Path(path).read_bytes()
    pos, idat, w = 8, b'', 0
    while pos < len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b'IHDR':
            w, h, depth, colour = struct.unpack('>IIBB', body[:10])
            if depth != 8 or colour not in (2, 6):
                raise ValueError(f'{path}: only 8-bit RGB or RGBA is read here')
            bpp = 3 if colour == 2 else 4
        elif kind == b'IDAT':
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = w * bpp
    prev = bytearray(stride)
    red = 0
    for y in range(h):
        f = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 255
        elif f == 2:
            row = bytearray((a + b) & 255 for a, b in zip(row, prev))
        elif f == 3:
            for i in range(stride):
                row[i] = (row[i] + ((row[i - bpp] if i >= bpp else 0) + prev[i]) // 2) & 255
        elif f == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        for i in range(0, (w - CORNER) * bpp if y < CORNER else stride, bpp):
            r, g, b = row[i], row[i + 1], row[i + 2]
            if r - g >= 60 and r - b >= 60:
                red += 1
        prev = row
    return w, h, red


def scrub(text, folders):
    """Folder paths of this computer taken out of text (raw and as written inside JSON), most specific first."""
    for folder, word in folders:
        for form in (str(folder), json.dumps(str(folder))[1:-1]):
            text = text.replace(form, word)
    return text


class Run:
    def __init__(self, port, out):
        self.port, self.out, self.t0 = port, out, None
        self.facts, self.calls = [], []

    def call(self, name, args=None, timeout=300):
        started = time.perf_counter()
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}/tool/{name}', data=json.dumps(args or {}).encode(),
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                body = json.loads(answer.read())
        except urllib.error.HTTPError as error:
            body = json.loads(error.read() or b'{}')
        seconds = time.perf_counter() - started
        at = None if self.t0 is None else round(started - self.t0, 2)
        keep = {k: v for k, v in body.items() if k not in ('image',)}
        self.calls.append(dict(tool=name, args=args or {}, at_s=at, seconds=round(seconds, 2), answer=keep))
        print(f'  {name:<10} at {at if at is not None else "-":>6} s, {seconds:5.2f} s: {body.get("build_status", "")} '
              f'{(body.get("say") or body.get("error") or "")[:150]}', flush=True)
        return body, seconds

    def mold(self):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}/result/mold.json', timeout=30) as answer:
            mold = json.loads(answer.read())
        entry = next((p for p in mold.get('parts', []) if p['name'] == mold['current']), None)
        row = next(p for p in mold['file_parts'] if p['name'] == mold['current'])
        return entry, row

    def fact(self, ok, words):
        self.facts.append(dict(ok=bool(ok), words=words))
        print(f'{"HOLDS" if ok else "FAILS"}  {words}', flush=True)


PROVED = ('pieces', 'guess', 'finishing')    # checking stages in which a proved checkpoint exists (the halves are proved)


def drawn_facts(run, out, label, summary, need_pieces):
    """The window's report and shot `label`: pieces drawn, exact caught lumps drawn (0 is the rule for a build that has not
    landed), the draft's striped lumps (allowed, named in the report) and red pixels (only the draft's)."""
    if not (out / f'{label}.json').is_file():
        run.fact(False, f'the {label} window wrote no report')
        return
    rep = json.loads((out / f'{label}.json').read_text(encoding='utf-8'))
    res = rep.get('result') or {}
    drafts = (rep.get('caught') or {}).get('drafts') or []
    drafted = sum(len(d.get('lumps') or []) for d in drafts)
    exact = (res.get('lumps') or 0) - drafted
    says = ((rep.get('panels') or {}).get('issues') or {}).get('says')
    line = (rep.get('panels') or {}).get('status_line')
    draft_ok = not drafted or (all(d.get('exact_lumps') == 0 for d in drafts) and says == 'draft, not proved')
    red = png_red(out / f'{label}.png')[2] if (out / f'{label}.png').is_file() else None
    summary[f'{label}_window'] = dict(checking=res.get('checking'), pieces=res.get('pieces'), lumps=res.get('lumps'),
                                      exact_lumps=exact, draft_lumps=drafted, list_says=says, status_line=line,
                                      red_pixels=red, seconds=rep.get('seconds'), problems=rep.get('problems'))
    run.fact(res.get('checking') and (res.get('pieces') or 0) >= need_pieces,
             f'the {label} window draws {res.get("pieces")} proved pieces (at least {need_pieces}) for the part still '
             f'checking or stopped: {json.dumps(res.get("checking"))[:160]}')
    run.fact(exact == 0 and draft_ok and red is not None and (red == 0 or drafted),
             f'the {label} window draws {exact} exact caught lumps; red pixels {red}, '
             + (f'the draft\'s {drafted} striped lumps (the list says {says!r})' if drafted else 'no draft drawn'))
    return res, line


def window(port, out, label, size, quit_after=None):
    args = [str(EXE), '--port', str(port), '--shot', str(out / f'{label}.png'), '--report', str(out / f'{label}.json'),
            '--settle', '1', '--size', size]
    if quit_after:
        args += ['--quit', '--timeout', str(quit_after)]
    return subprocess.Popen(args, cwd=str(ROOT))


def stop(process):
    if process and process.poll() is None:
        process.kill()
        process.wait(timeout=20)


def main(argv):
    opts = dict(port=None, part=None, out=None, ceiling=None, budget=None, direction='0,0,1', size='1024x640', then=None)
    for flag in list(opts):
        if f'--{flag}' in argv:
            opts[flag] = argv[argv.index(f'--{flag}') + 1]
    if not opts['port'] or not opts['part'] or not opts['out'] or opts['then'] not in (None, 'guess'):
        print(__doc__)
        return 2
    port = int(opts['port'])
    if port == 8765:
        print('Port 8765 is the owner\'s running app; this script will not use it.')
        return 2
    if not EXE.is_file():
        print(f'No window built: run prometheus\\native\\build.bat first ({EXE.relative_to(ROOT)} is missing).')
        return 2
    part = Path(opts['part']).resolve()
    out = Path(opts['out']).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('*'):
        if old.is_file():
            old.unlink()
    pull = [float(x) for x in opts['direction'].split(',')]
    probe = socket.socket()
    busy = probe.connect_ex(('127.0.0.1', port)) == 0
    probe.close()
    if busy:
        print(f'Port {port} already answers; this script starts its own app and never takes over a port.')
        return 2
    home = Path(tempfile.mkdtemp(prefix='prometheus-longbuild-'))
    cmd = [sys.executable, '-B', str(ROOT / 'prometheus' / 'app.py'), '--port', str(port), '--home', str(home)]
    if opts['ceiling']:
        cmd += ['--ceiling', opts['ceiling']]
    if opts['budget']:
        cmd += ['--budget', opts['budget']]
    budget = float(opts['budget'] or 8)
    log = open(home / 'app.log', 'ab')
    app = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    run, w1, w2 = Run(port, out), None, None
    summary = dict(part=part.name, pull=pull, ceiling=opts['ceiling'], budget=opts['budget'])
    try:
        for _ in range(400):
            try:
                socket.create_connection(('127.0.0.1', port), timeout=0.3).close()
                break
            except OSError:
                time.sleep(0.1)
        print(f'{part.name}: app on port {port}, pull {pull}' + (f', ceiling {opts["ceiling"]} s' if opts['ceiling'] else '')
              + (f', answer time (budget) {opts["budget"]} s' if opts['budget'] else ''))
        opened, _ = run.call('open_file', {'path': str(part)})
        run.fact('error' not in opened, f'open_file: {opened.get("say", opened.get("error"))[:120]}')

        run.t0 = time.perf_counter()
        answer, seconds = run.call('set_pull', {'direction': pull, 'why': 'proof of the long build'})
        summary['set_pull_s'] = round(seconds, 2)
        summary['set_pull_status'] = answer.get('build_status', 'done (no status field)')
        entry, row = run.mold()
        checking = answer.get('build_status') == 'checking'
        run.fact(seconds <= budget + 1.5, f'set_pull answered in {seconds:.2f} s (budget {budget:g} s, 1.5 s slack for saving and HTTP)')
        if not checking:
            run.fact(True, 'the exact build was done within the budget: no checking needed on this part')
        else:
            run.fact('Still checking' in answer['say'] and entry is None and (row.get('checking') or {}).get('words'),
                     f'set_pull says checking, mold.json has no built entry and tells the window: {row.get("checking")}')
            if opts['then'] == 'guess':
                guessed, seconds = run.call('guess', {'why': 'proof of what is shown while checking'})
                summary['guess_s'], summary['guess_status'] = round(seconds, 2), guessed.get('build_status')
                run.fact(guessed.get('build_status') == 'checking' and seconds <= budget + 1.5,
                         f'guess answered in {seconds:.2f} s and says checking: {(guessed.get("say") or guessed.get("error") or "")[:120]}')
            else:
                w1 = window(port, out, 'during', opts['size'])
            looked, asked, landed = 0, False, None
            while True:
                entry, row = run.mold()
                looked += 1
                now = time.perf_counter() - run.t0
                stage = (row.get('checking') or {}).get('stage')
                if w1 is None and not opts['ceiling'] and entry is None and stage in PROVED:   # --then guess: halves proved
                    summary['proved_at_s'] = round(now, 1)
                    summary['proved_in_mold'] = [q.get('name') for q in ((row.get('checking') or {}).get('proved') or {}).get('pieces') or []]
                    w1 = window(port, out, 'during', opts['size'])
                    body, _ = run.call('caught', {})      # the tools still say checking while proved pieces are published
                    run.fact(body.get('build_status') == 'checking' and not body.get('lumps') and 'still being checked' in body.get('say', ''),
                             f'caught with a proved checkpoint published still says checking and nothing caught: {body.get("say", "")[:140]}')
                if entry is not None or not row.get('checking') or (row.get('checking') or {}).get('stage') == 'stopped':
                    landed = now
                    break
                if entry is not None and entry.get('caught'):
                    run.fact(False, f'{now:.1f} s: caught steel in mold.json while checking')
                if not asked and (out / 'during.json').is_file():
                    asked = True
                    for name, args in (('caught', {}), ('decisions', {}), ('view', {}), ('picture', {}),
                                       ('free_lump', {'lump': 'caught-1', 'way': 1}), ('wait_build', {'seconds': 1})):
                        body, s = run.call(name, args)
                        summary.setdefault('during', {})[name] = dict(seconds=round(s, 2), build_status=body.get('build_status'),
                                                                      say=body.get('say') or body.get('error'), do=body.get('do'),
                                                                      lumps=len(body.get('lumps') or body.get('caught') or []))
                        if name == 'picture' and body.get('image'):
                            (out / 'picture-during.jpg').write_bytes(base64.b64decode(body['image']))
                if now > 400:
                    run.fact(False, 'nothing landed within 400 s')
                    break
                time.sleep(0.25)
            summary['landed_s'] = round(landed, 1)
            summary['mold_looks_while_checking'] = looked
            if not (opts['then'] == 'guess' and opts['ceiling']):     # the ceiling run is about what stays after the stop
                run.fact(asked, 'the first window took its shot and the tools were asked while the build was still checking'
                         if asked else 'the result landed before the first window took its shot')
            if opts['then'] == 'guess' and opts['ceiling']:
                pass
            elif opts['then'] == 'guess':
                drawn_facts(run, out, 'during', summary, need_pieces=2)
            elif (out / 'during.json').is_file():
                during = json.loads((out / 'during.json').read_text(encoding='utf-8'))
                res = during.get('result') or {}
                drafts = (during.get('caught') or {}).get('drafts') or []
                drafted = sum(len(d.get('lumps') or []) for d in drafts)      # draft lumps drawn (only drawn ones are listed)
                exact = (res.get('lumps') or 0) - drafted                      # result.lumps counts every lump drawn, draft ones too
                says = ((during.get('panels') or {}).get('issues') or {}).get('says')
                draft_ok = not drafted or (all(d.get('exact_lumps') == 0 for d in drafts) and says == 'draft, not proved')
                summary['during_window'] = dict(checking=res.get('checking'), lumps=res.get('lumps'), exact_lumps=exact,
                                                draft_lumps=drafted, list_says=says, pieces=res.get('pieces'),
                                                seconds=during.get('seconds'), problems=during.get('problems'))
                run.fact(res.get('checking') and exact == 0 and draft_ok,
                         f'the window during the wait: checking {json.dumps(res.get("checking"))[:140]}, caught lumps drawn {exact}'
                         + (f'; the draft\'s {drafted} lumps drawn striped, the list says {says!r}' if drafted else ''))
            if (out / 'during.png').is_file() and opts['then'] is None:
                w, h, red = png_red(out / 'during.png')
                summary['during_red_pixels'] = red
                if drafted:
                    run.fact(exact == 0 and draft_ok, f'during.png ({w}x{h}): {red} red pixels, the {drafted} striped draft lumps; '
                                                      f'the window drew {exact} exact caught lumps')
                else:
                    run.fact(red == 0, f'during.png ({w}x{h}): {red} red pixels')
            stopped = (row.get('checking') or {}).get('stage') == 'stopped'
            body, s = run.call('wait_build', {})
            summary['wait_build'] = dict(seconds=round(s, 2), build_status=body.get('build_status'), say=body.get('say'),
                                         caught=body.get('caught'), pieces=[p['name'] for p in body.get('pieces') or []])
            if stopped:
                run.fact(body.get('build_status') == 'ended' and 'no proved result' in body.get('say', '')
                         and 'error' not in body,
                         f'the build was stopped at the ceiling after {landed:.1f} s and says so: {body.get("say", "")[:160]}')
            else:
                run.fact(body.get('build_status') == 'done' and body.get('pieces'),
                         f'landed after {landed:.1f} s; wait_build returns it: {len(body.get("pieces") or [])} pieces, '
                         f'{len(body.get("caught") or [])} lumps caught, {body.get("caught_mm3")} mm3')
                notes = [c.get('note', '') for c in (entry or {}).get('caught', [])]
                run.fact(not any(STOCK_NOTE in n for n in notes), f'no lump carries the stock note ({len(notes)} lumps)')
            pic, _ = run.call('picture', {})
            if pic.get('image'):
                (out / 'picture-after.jpg').write_bytes(base64.b64decode(pic['image']))
            for name in ('caught', 'decisions'):
                body, s = run.call(name, {})
                summary.setdefault('after', {})[name] = dict(seconds=round(s, 2), build_status=body.get('build_status'),
                                                             say=body.get('say') or body.get('error'))
            stop(w1)
        stopped_guess = opts['then'] == 'guess' and summary.get('wait_build', {}).get('build_status') == 'ended'
        w2 = window(port, out, 'after', opts['size'], quit_after=None if stopped_guess else 120)
        if stopped_guess:           # kept open until its report is written, so view can be asked of it, then stopped
            waited = time.perf_counter()
            while not (out / 'after.json').is_file() and time.perf_counter() - waited < 120 and w2.poll() is None:
                time.sleep(0.25)
            time.sleep(0.5)
            body, _ = run.call('view', {})
            summary['after_stop_view'] = body.get('say') or body.get('error')
            run.fact('stopped at the' in (body.get('say') or '') and 'nothing is shown as caught' in (body.get('say') or ''),
                     f'view after the stop says it stopped: {(body.get("say") or body.get("error") or "")[:220]}')
            stop(w2)
        else:
            w2.wait(timeout=150)
        if stopped_guess:
            res, line = drawn_facts(run, out, 'after', summary, need_pieces=2) or ({}, None)
            ceiling = f'stopped at the {float(opts["ceiling"] or 120):g} s ceiling'
            run.fact(res.get('checking') and isinstance(line, str) and ceiling in line and 'proved' in line
                     and not line.startswith('No proved build'),
                     f'the line says it stopped and the stage it reached: {line!r}')
        if (out / 'after.json').is_file():
            after = json.loads((out / 'after.json').read_text(encoding='utf-8'))
            res = after.get('result') or {}
            summary['after_window'] = dict(checking=res.get('checking'), lumps=res.get('lumps'), pieces=res.get('pieces'),
                                           seconds=after.get('seconds'), problems=after.get('problems'))
            run.fact(True, f'the window after: checking {json.dumps(res.get("checking"))[:120]}, caught lumps drawn {res.get("lumps")}, '
                           f'pieces {res.get("pieces")}')
        if (out / 'after.png').is_file():
            w, h, red = png_red(out / 'after.png')
            summary['after_red_pixels'] = red
            run.fact(True, f'after.png ({w}x{h}): {red} red pixels')
    finally:
        stop(w1)
        stop(w2)
        if app.poll() is None:
            app.terminate()
            try:
                app.wait(timeout=20)
            except subprocess.TimeoutExpired:
                app.kill()
        log.close()
        summary['facts'], summary['calls'] = run.facts, run.calls
        folders = [(home, '<home>'), (out, '<out>'), (ROOT, '<repository>'), (Path(tempfile.gettempdir()), '<temp>'),
                   (Path.home(), '<user folder>')]
        (out / 'summary.json').write_text(scrub(json.dumps(summary, indent=1, default=str), folders), encoding='utf-8')
        for name in ('during.json', 'after.json'):
            if (out / name).is_file():
                (out / name).write_text(scrub((out / name).read_text(encoding='utf-8'), folders), encoding='utf-8')
        shutil.rmtree(home, ignore_errors=True)
    failed = [f for f in run.facts if not f['ok']]
    print(f'{len(run.facts) - len(failed)} of {len(run.facts)} facts hold')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
