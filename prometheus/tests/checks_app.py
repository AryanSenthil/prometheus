"""The app checks: everything goes through the app's HTTP door, on the spare port, with a fresh --home.
Every check starts its own session with open_file, so the checks do not depend on each other."""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from harness import BOX, RING, ROOT, Z, Fail, need, short

ANGLED = [[0.2, -0.5, 0.84], [1, 1, 1], [-0.6, 0.3, 0.74], [0.3, 0.2, -0.93]]
ANGLED_BOUND_S = 2.0      # set_pull at an angle must answer within this (median of the pulls tried; the quick run tries one). Measured 0.43-0.48 s on
                          # the box with the ways deferred, 2.2-3.0 s with the ways searched first: 2.0 s sits just under the slow path with room for a busy machine (measured 1.2 s with other builders running). A second signal is exact: straight after set_pull the ways status must still be 'pending'.
WAYS_WAIT_S = 90          # `caught` may wait this long for the background search of the ways (measured 4.7-7.9 s)
TIMING_KEYS = {'call_s', 'seconds', 'read_s', 'built_s'}


def current_part(app):
    """(mold.json, the current part's built entry). A part whose exact build is still checking has no built entry (job
    background): that is refused with the status and what to do, never a StopIteration."""
    mold = app.get('/result/mold.json')
    entry = next((p for p in mold.get('parts', []) if p['name'] == mold['current']), None)
    if entry is None:
        row = next((p for p in mold.get('file_parts', []) if p['name'] == mold['current']), {})
        words = (row.get('checking') or {}).get('words')
        need(False, f"{mold['current']} is still checking ({words}), so mold.json has no built entry to read yet: the build "
                    'tool answered before its exact build finished; call wait_build, then read it again' if words else
                    f"mold.json has no built entry for {mold['current']} and no checking status (no pull, or it did not build)")
    return mold, entry


def piece_names(app):
    return [p['name'] for p in current_part(app)[1]['pieces']]


def lump_table(answer):
    return {l['name']: [round(x, 1) for x in l['at']] for l in answer.get('lumps', [])}


def setup_box(app, pull=Z):
    """Open the box, set the pull, and return the numbers of its outer walls as the faces tool names them."""
    answer = app.tool('open_file', {'path': str(BOX)})
    need('error' not in answer, f'open_file refused the example: {short(answer.get("say"))}')
    answer = app.tool('set_pull', {'direction': pull, 'why': 'self-check'})
    need('error' not in answer, f'set_pull refused: {short(answer.get("say"))}')
    faces = app.tool('faces', {'min_area': 1500}).get('faces', [])
    walls = [f['face'] for f in faces if f['kind'] == 'plane' and abs(f['normal'][2]) < 0.01 and f.get('open_ahead', 0) >= 0.9]
    need(len(walls) >= 4, f'the faces tool names {len(walls)} open outer walls on the box, expected at least 4')
    return walls[:4], faces


def add_walls(app, walls, **more):
    answers = []
    for n in walls:
        answer = app.tool('add_slider', dict({'faces': [n], 'direction': 'face', 'why': 'no draft'}, **more))
        need('error' not in answer and answer.get('recorded') is not False, f'slider on face {n} refused: {short(answer.get("say"))}')
        answers.append(answer)
    return answers


def decision_states(app):
    return [(r['id'], r['decision'], r['now']) for r in app.rows()]


# ------------------------------------------------------------------ the flow

def flow(ctx):
    """Open, pull, four sliders, set_step, undo. Catches: a tool that errors, a slider that does not appear in the
    pieces, a step that is not applied or not taken back by undo, the answer and the window's result disagreeing."""
    app = ctx['app']
    walls, _ = setup_box(app)
    answers = add_walls(app, walls)
    names = [p['name'] for p in answers[-1]['pieces']]
    need(names == ['slider-1', 'slider-2', 'slider-3', 'slider-4', 'cavity', 'core'], f'pieces after four sliders: {names}')
    need(piece_names(app) == names, f'the window result lists {piece_names(app)}, the answer said {names}')
    need(answers[-1]['caught_mm3'] <= answers[0]['caught_mm3'] + 0.01, 'a slider made the caught volume grow')
    stepped = app.tool('set_step', {'piece': 'cavity', 'step': 1, 'why': 'cavity first'})
    need('error' not in stepped and stepped.get('recorded') is not False, f'set_step cavity 1 refused: {short(stepped.get("say"))}')
    cavity = next(p for p in stepped['pieces'] if p['name'] == 'cavity')
    need(cavity.get('step') == 1, f'after set_step cavity 1 the cavity says step {cavity.get("step")}')
    need(any('step 1' in r['decision'] for r in app.rows()), 'the step is not in the decision list')
    undone = app.tool('undo')
    need('error' not in undone, f'undo refused: {short(undone.get("say"))}')
    cavity = next(p for p in undone['pieces'] if p['name'] == 'cavity')
    need(cavity.get('step') is None, f'after undo the cavity still has step {cavity.get("step")}')
    need([p['name'] for p in undone['pieces']] == names, f'undo of the step changed the pieces: {[p["name"] for p in undone["pieces"]]}')
    saved = Path(app.tool('decisions')['session'])
    need(saved.name == 'session.json' and saved.exists(), f'session.json not written at {saved}')
    return f'{len(app.rows())} list rows; sliders 1-4 made, cavity step 1 set and undone'


def refusals(ctx):
    """A refused decision is not left on the list. Catches: a refused slider or step recorded anyway, the earlier
    mold changed by a refusal, a refusal that gives no sentence."""
    app = ctx['app']
    walls, faces = setup_box(app)
    normal = next(f['normal'] for f in faces if f['face'] == walls[0])
    before = decision_states(app)
    answer = app.tool('add_slider', {'faces': [walls[0]], 'direction': [-x for x in normal], 'why': 'wrong way on purpose'})
    need(answer.get('recorded') is False or 'error' in answer, f'a slider pushed into the part was accepted: {short(answer.get("say"))}')
    need(answer.get('say'), 'a refused slider answers with no sentence')
    need(decision_states(app) == before, f'the list changed after a refused slider: {short(decision_states(app))}')
    add_walls(app, walls, step=2)                       # every wall at step 2: the cavity may not open at step 1 then
    before = decision_states(app)
    pieces_before = piece_names(app)
    answer = app.tool('set_step', {'piece': 'cavity', 'step': 1, 'why': 'must be refused'})
    need(answer.get('recorded') is False or 'error' in answer, f'cavity step 1 before walls at 2 was accepted: {short(answer.get("say"))}')
    need(decision_states(app) == before, f'the list changed after a refused step: {short(decision_states(app))}')
    need(piece_names(app) == pieces_before, 'the pieces changed after a refused step')
    return f'refused slider and refused step left the {len(before)}-row list as it was'


def names_after_undo(ctx):
    """Piece names after undoing a middle slider. Catches: names that renumber (slider-3 becoming slider-2), a new
    slider taking a taken name."""
    app = ctx['app']
    walls, _ = setup_box(app)
    answers = add_walls(app, walls)
    undone = app.tool('undo', {'decision': answers[1]['decision']})
    names = [p['name'] for p in undone['pieces'] if p['role'] == 'slider']
    need(names == ['slider-1', 'slider-3', 'slider-4'], f'sliders after undoing the second: {names}')
    again = app.tool('add_slider', {'faces': [walls[1]], 'direction': 'face'})
    names = [p['name'] for p in again['pieces'] if p['role'] == 'slider']
    need(sorted(names) == ['slider-1', 'slider-3', 'slider-4', 'slider-5'], f'sliders after adding the wall again: {names}')
    need(next(p for p in again['pieces'] if p['name'] == 'slider-5')['forms'] == [walls[1]], 'slider-5 is not the one on the vacated wall')
    return 'after undoing slider-2: 1, 3, 4; the wall again becomes slider-5'


def restart_replay(ctx):
    """Restart the app, reopen the saved session.json: same piece names, same caught-lump names and points; first on the
    box with a slider undone, then on the ring with two lumps freed. Catches: a session that does not replay, names
    that jump, lump names that change, a replay that builds something else."""
    app = ctx['app']
    walls, _ = setup_box(app)
    answers = add_walls(app, walls)
    app.tool('undo', {'decision': answers[1]['decision']})
    app.tool('add_slider', {'faces': [walls[1]], 'direction': 'face'})
    box_names = piece_names(app)
    box_lumps = lump_table(app.tool('caught'))
    session = app.tool('decisions')['session']
    app.restart()
    opened = app.tool('open_file', {'path': session})
    need('error' not in opened, f'the saved session did not open: {short(opened.get("say"))}')
    need(piece_names(app) == box_names, f'after restart the box has {piece_names(app)}, before {box_names}')
    need(lump_table(app.tool('caught')) == box_lumps, 'the box lumps changed over a restart')
    app.tool('open_file', {'path': str(RING)})                  # the ring: free the first two lumps with the ways offered
    app.tool('set_pull', {'direction': Z})
    lumps = app.tool('caught')['lumps']
    need(len(lumps) >= 3, f'the ring has {len(lumps)} lumps at +Z, expected at least 3')
    for lump in lumps[:2]:
        freed = app.tool('free_lump', {'lump': lump['name'], 'way': 1})
        need('error' not in freed, f'free_lump {lump["name"]} way 1 refused: {short(freed.get("say"))}')
    ring_names = piece_names(app)
    ring_lumps = lump_table(app.tool('caught'))
    need(lumps[0]['name'] not in ring_lumps and lumps[1]['name'] not in ring_lumps, 'a freed lump is still listed as caught')
    need(all(l['name'] in ring_lumps for l in lumps[2:]), f'a lump that was not freed changed name: {sorted(ring_lumps)}')
    session = app.tool('decisions')['session']
    app.restart()
    need('error' not in app.tool('open_file', {'path': session}), 'the saved ring session did not open')
    need(piece_names(app) == ring_names, f'after restart the ring has {piece_names(app)}, before {ring_names}')
    again = lump_table(app.tool('caught'))
    need(again == ring_lumps, f'ring lumps over a restart: before {ring_lumps}, after {again}')
    return f'box {len(box_names)} pieces, {len(box_lumps)} lumps; ring {len(ring_names)} pieces, {len(ring_lumps)} lumps: names and points the same after restart'


def angled_pull(ctx):
    """An angled pull answers fast, and `caught` then waits for the ways. Catches: the ways search coming back in front
    of the answer (set_pull seconds), `caught` returning lumps without ways."""
    app = ctx['app']
    setup_box(app)
    pulls = ANGLED if ctx['full'] else ANGLED[:1]
    times = []
    for direction in pulls:
        answer, seconds = app.call('set_pull', {'direction': direction, 'why': 'angled'})
        need('error' not in answer, f'set_pull {direction} refused: {short(answer.get("say"))}')
        times.append(seconds)
        status = current_part(app)[1].get('ways_status')
        need(status == 'pending', f'the ways were searched before set_pull {direction} answered (ways status {status} straight after it)')
        caught, waited = app.call('caught', timeout=WAYS_WAIT_S)
        lumps = caught.get('lumps', [])
        need(lumps, f'caught after the pull {direction} lists no lumps')
        without = [l['name'] for l in lumps if not l.get('ways')]
        need(not without, f'caught after the pull {direction} returned lumps with no ways: {without[:3]} ({short(caught.get("say"))})')
        status = current_part(app)[1].get('ways_status')
        need(status in ('complete', 'partial', None), f'the ways status after caught is {status}, not finished')
    median = sorted(times)[len(times) // 2]
    need(median <= ANGLED_BOUND_S, f'set_pull at an angle took a median {median:.2f} s over {len(times)} pulls (bound {ANGLED_BOUND_S} s): {[round(t, 2) for t in times]}')
    return f'set_pull median {median:.2f} s (bound {ANGLED_BOUND_S}), slowest {max(times):.2f} s over {len(times)} pulls; caught then listed ways for every lump'


# ------------------------------------------------------------------ three doors

def strip(value):
    if isinstance(value, dict):
        return {k: strip(v) for k, v in value.items() if k not in TIMING_KEYS}
    if isinstance(value, list):
        return [strip(v) for v in value]
    return value


def mcp_session(port, calls):
    """Run mcp.py over stdio: initialize, then each (method, params). Returns the replies by id."""
    process = subprocess.Popen([sys.executable, '-B', str(ROOT / 'prometheus' / 'mcp.py'), '--port', str(port)], cwd=str(ROOT),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8')
    try:
        lines = [json.dumps(dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='selfcheck', version='1')))),
                 json.dumps(dict(jsonrpc='2.0', method='notifications/initialized'))]
        for n, (method, params) in enumerate(calls, 2):
            lines.append(json.dumps(dict(jsonrpc='2.0', id=n, method=method, params=params)))
        out, _ = process.communicate('\n'.join(lines) + '\n', timeout=180)
    finally:
        if process.poll() is None:
            process.kill()
    replies = {}
    for line in out.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            raise Fail(f'mcp.py wrote a line that is not JSON: {short(line, 80)}')
        replies[message.get('id')] = message
    return replies


def differing(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def three_doors(ctx):
    """One call through POST /tool/..., tool.py and mcp.py (stdio) gives the same answer, and the three list the same
    tools. Catches: a door that changes or drops a field, a door that cannot reach the app, the lists drifting apart."""
    app = ctx['app']
    walls, _ = setup_box(app)
    add_walls(app, walls[:2])
    arguments = {'min_area': 1500, 'limit': 6}
    http = strip(app.tool('faces', arguments))
    done = subprocess.run([sys.executable, '-B', str(ROOT / 'prometheus' / 'tool.py'), '--port', str(app.port), 'faces', json.dumps(arguments)],
                          cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', timeout=120)
    need(done.returncode == 0, f'tool.py exited {done.returncode}: {short(done.stderr or done.stdout)}')
    command_line = strip(json.loads(done.stdout))
    replies = mcp_session(app.port, [('tools/list', {}), ('tools/call', dict(name='faces', arguments=arguments)), ('tools/call', dict(name='decisions', arguments={}))])
    need(all(k in replies for k in (2, 3, 4)), f'mcp.py answered only ids {sorted(k for k in replies if k)}')
    listed = [t['name'] for t in replies[2]['result']['tools']]
    mcp_answer = strip(replies[3]['result']['structuredContent'])
    need(not replies[3]['result']['isError'], 'mcp.py marked a good call as an error')
    need(http == command_line, f'tool.py answers differently from HTTP in: {differing(http, command_line)}')
    need(http == mcp_answer, f'mcp.py answers differently from HTTP in: {differing(http, mcp_answer)}')
    need(strip(json.loads(replies[3]['result']['content'][0]['text'])) == http, 'the text block of the MCP answer differs from its structured answer')
    need(strip(replies[4]['result']['structuredContent']) == strip(app.tool('decisions')), 'decisions differ between mcp.py and HTTP')
    http_list = [t['name'] for t in app.get('/tools')['tools']]
    need(listed == http_list, f'mcp.py lists {len(listed)} tools, HTTP lists {len(http_list)}')
    listing = subprocess.run([sys.executable, '-B', str(ROOT / 'prometheus' / 'tool.py'), '--port', str(app.port), '--list'], cwd=str(ROOT),
                             capture_output=True, text=True, encoding='utf-8', timeout=60)
    cli_names = [line.split()[0] for line in listing.stdout.splitlines() if line.strip()]
    need(cli_names == http_list, f'tool.py --list names {len(cli_names)} tools, HTTP lists {len(http_list)}')
    return f'faces and decisions equal over HTTP, tool.py and mcp.py; {len(http_list)} tools listed alike by all three'


def empty_calls(ctx):
    """Call every listed tool with no arguments once per run (cached in ctx). Returns [(name, answer or None, problem)]."""
    if 'empty_calls' not in ctx:
        app = ctx['app']
        setup_box(app)
        rows = []
        for tool in app.get('/tools')['tools']:
            name = tool['name']
            if name == 'undo':           # with no arguments it would take back the pull; the flow check exercises it
                continue
            try:
                answer, _ = app.call(name, {}, timeout=240)
            except Exception as error:   # a 500 without JSON, a dropped connection, a timeout
                rows.append((name, None, f'{type(error).__name__}: {short(str(error), 60)}'))
                continue
            rows.append((name, answer, None))
        ctx['empty_calls'] = rows
    return ctx['empty_calls']


def every_tool_callable(ctx):
    """Every tool the app lists answers through HTTP with a sentence in `say`, never a crash, and a tool that does not
    exist is refused with a sentence. Catches: a listed tool the app cannot route, a tool that raises (HTTP 500 or no say)."""
    rows = empty_calls(ctx)
    bad = [f'{name}: {problem or "no say in " + short(answer, 80)}' for name, answer, problem in rows
           if problem or not isinstance(answer, dict) or not isinstance(answer.get('say'), str) or not answer['say']]
    unknown, _ = ctx['app'].call('no_such_tool_for_the_selfcheck', {})
    need(unknown.get('say') and 'error' in unknown, f'a tool that does not exist is not refused with a sentence: {short(unknown)}')
    need(not bad, f'{len(bad)} of {len(rows)} tools failed to answer: {"; ".join(bad[:3])}')
    return f'{len(rows)} listed tools answer with a sentence (undo is in the flow check); an unknown tool is refused'


def refusals_say_what_to_do(ctx):
    """The contract says a refusal has `error` and `do` (what would fix it). Every tool called with no arguments must
    answer that way if it refuses. Catches: a refusal the engineer or the agent cannot act on."""
    rows = empty_calls(ctx)
    bad = [name for name, answer, problem in rows if answer and 'error' in answer and not answer.get('do')]
    refused = sum(1 for _, answer, _ in rows if answer and 'error' in answer)
    need(not bad, f'{len(bad)} of {refused} refusals have no "do": {", ".join(bad)}; e.g. {bad and short(next(a for n, a, _ in rows if n == bad[0]).get("error"), 90)}')
    return f'{refused} refusals to empty calls all carry "do"'


# ------------------------------------------------------------------ safety

def machine_addresses():
    found = set()
    try:
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:                       # a UDP "connect" sends nothing: it only asks the system which address it would use
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('192.0.2.1', 9))
        found.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return sorted(a for a in found if not a.startswith('127.') and a != '0.0.0.0')


def safety(ctx):
    """The app's door rules. Catches: a foreign web page able to drive the app (Origin, Host), a CORS header, a body type
    that skips the cross-site guard, a path that leaves the window folder, the app listening on the network."""
    app = ctx['app']
    J = {'Content-Type': 'application/json'}
    results = []

    def expect(label, got, want):
        need(got[0] == want, f'{label}: HTTP {got[0]}, expected {want}')
        results.append(f'{label} {got[0]}')

    expect('own JSON call', app.raw('POST', '/tool/decisions', J, b'{}'), 200)
    expect('own Origin', app.raw('POST', '/tool/decisions', dict(J, Origin=f'http://127.0.0.1:{app.port}'), b'{}'), 200)
    expect('foreign Origin', app.raw('POST', '/tool/decisions', dict(J, Origin='https://evil.example'), b'{}'), 403)
    expect('foreign Origin on GET', app.raw('GET', '/tools', {'Origin': 'https://evil.example'}), 403)
    expect('foreign Host', app.raw('POST', '/tool/decisions', dict(J, Host='evil.example'), b'{}'), 403)
    expect('foreign Host on GET', app.raw('GET', '/tools', {'Host': 'evil.example'}), 403)
    expect('text/plain body', app.raw('POST', '/tool/decisions', {'Content-Type': 'text/plain'}, b'{}'), 415)
    expect('form body', app.raw('POST', '/tool/decisions', {'Content-Type': 'application/x-www-form-urlencoded'}, b'a=1'), 415)
    expect('multipart body', app.raw('POST', '/tool/decisions', {'Content-Type': 'multipart/form-data; boundary=x'}, b'--x--'), 415)
    escapes = ('/../../app.py', '/../prometheus/app.py', '/%2e%2e/%2e%2e/prometheus/app.py', '/result/..%2f..%2fsession.json',
               '/result/../../../app.py', '/..%5c..%5capp.py', '/window/../app.py')
    for path in escapes:
        status, _, body = app.raw('GET', path)
        need(status == 404, f'path escape {path}: HTTP {status}, expected 404')
        need(b'def make_handler' not in body, f'path escape {path} returned source code')
    for method, path, headers, body in (('POST', '/tool/decisions', J, b'{}'), ('GET', '/tools', {}, None), ('GET', '/', {}, None),
                                        ('OPTIONS', '/tool/decisions', {'Origin': 'https://evil.example', 'Access-Control-Request-Method': 'POST'}, None)):
        _, got, _ = app.raw(method, path, headers, body)
        cors = [k for k in got if k.startswith('access-control')]
        need(not cors, f'{method} {path} sends {cors}')
    addresses = machine_addresses()
    if not addresses:
        ctx['notes'].append('safety: this machine has no address besides 127.0.0.1, so "not reachable on the network address" was not tried')
    for address in addresses:
        probe = socket.socket()
        probe.settimeout(2.0)
        try:
            reached = probe.connect_ex((address, app.port)) == 0
        finally:
            probe.close()
        need(not reached, f'the app answers on the machine address {address}:{app.port}; it must listen on 127.0.0.1 only')
    return f'{len(results)} header and body rules, {len(escapes)} path escapes 404, no Access-Control header, not reachable on {", ".join(addresses) or "no other address (not tried)"}'
