"""Round 5, job open: open_file reads the STEP file once and answers before the exact read has finished.

r5-open-one-parse     engine.cad.read (one parse) gives what solids_in and names (two parses) gave: the same solids
                      in the same order, the same names, bit-identical triangles at 0.02 mm. Quick: five files; full:
                      every STEP file in the repository. And engine.read(later=True) leaves the faces cache file and
                      the stock fallback to finish(), which makes them.
r5-open-answer-first  in the app: open_file of a file new to the faces cache answers (draft, card, nothing in the
                      log) before the exact read's finish has run (the order of the app's own log lines, not a time);
                      a set_pull straight after builds the same halves as the same pull on the file read again; the
                      part's triangles are the two-parse read's; the 9-part demo keeps its names, solids and order."""
import hashlib
import json
import struct
import sys
import time
import uuid
from pathlib import Path

from harness import BOX, EXAMPLES, ROOT, need, scratch

sys.path.insert(0, str(ROOT))

CACHE = ROOT / 'prometheus' / 'engine' / 'cache'
DEMO = ROOT / 'prometheus' / 'demo' / 'assembly.step'
QUICK_FILES = [BOX, EXAMPLES / 'six-hook-ring.step', EXAMPLES / 'lid-45-degrees.step', DEMO,
               ROOT / 'prometheus' / 'tests' / 'parts' / 'housing.step']


def cache_file(path):
    return CACHE / ('faces-v4-' + hashlib.sha256(Path(path).read_bytes()).hexdigest() + '.npz')


def fresh_copy(source, folder):
    """The file with a comment after its end, so its bytes (the faces cache's key) are new: the read is the STEP's."""
    copy = folder / (source.stem + '-r5.step')
    copy.write_bytes(source.read_bytes() + f'\n/* r5-open {uuid.uuid4().hex} */\n'.encode())
    return copy


def old_read(path):
    """The two-parse read this job replaced: solids, names and triangles as engine.read made them before."""
    from prometheus.engine import cad
    shapes = cad.solids_in(path)
    return shapes, cad.names(path, shapes)


def one_parse(ctx):
    import numpy as np
    from prometheus import engine
    from prometheus.engine import cad
    files = sorted(f for top in ('examples', 'prometheus', 'swarm') for f in (ROOT / top).glob('**/*.step')) if ctx['full'] else QUICK_FILES
    solids = 0
    for path in files:
        shapes, names = cad.read(path)
        old, old_names = old_read(path)
        need(len(shapes) == len(old), f'{path.name}: one parse finds {len(shapes)} solids, two parses {len(old)}')
        need(names == old_names, f'{path.name}: one parse names {names}, two parses {old_names}')
        for k, (a, b) in enumerate(zip(shapes, old)):
            need(np.array_equal(cad.triangles(a, 0.02), cad.triangles(b, 0.02)), f'{path.name}: solid {k} has other triangles')
        solids += len(shapes)
    real = cad._document                                 # the XCAF route failing: the two parses, as before
    def broken(step):
        raise RuntimeError('no XCAF')
    cad._document = broken
    try:
        shapes, names = cad.read(DEMO)
    finally:
        cad._document = real
    old, old_names = old_read(DEMO)
    need(len(shapes) == len(old) and names == [None] * len(old),
         f'with the XCAF route failing, read gave {len(shapes)} solids named {names}; expected {len(old)} unnamed (as names() gives then)')
    folder = scratch('r5-open-read-')
    copy = fresh_copy(BOX, folder)
    store = cache_file(copy)
    try:
        data = engine.read(str(copy), later=True)
        need(not store.exists(), 'read(later=True) wrote the faces cache file before finish')
        need(all(id(s['tri']) not in engine._stock for s in data), 'read(later=True) made the stock before finish')
        engine.finish(data)
        need(store.exists(), 'finish did not write the faces cache file')
        need(all(engine._stock[id(s['tri'])][0] is s['tri'] for s in data), 'finish did not make the stock')
        engine._cache.clear()
        again = engine.read(str(copy))
        need(len(again) == len(data) and all(np.array_equal(a['tri'], b['tri']) and a['faces'] == b['faces'] and a['name'] == b['name']
                                             for a, b in zip(again, data)), 'the faces cache read back differs from the read that wrote it')
    finally:
        store.unlink(missing_ok=True)
    return (f'{len(files)} files, {solids} solids: one parse = two parses (solids, order, names, triangles); XCAF failing falls '
            'back to two parses; read(later=True) leaves the cache file and stock to finish, which makes them')


def stl_triangles(path):
    import numpy as np
    raw = Path(path).read_bytes()
    count = struct.unpack_from('<I', raw, 80)[0]
    rec = np.frombuffer(raw, dtype=np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')]), offset=84, count=count)
    return rec['v']


def volume(path):
    t = stl_triangles(path).astype(float)
    import numpy as np
    return float(abs(np.einsum('ij,ij->i', t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6))


def halves(app, opened, built):
    """What a build made: caught count and mm3 from the answer, and each piece's name and volume from its mesh."""
    folder = Path(opened['session']).parent
    mold = json.loads((folder / 'mold.json').read_text(encoding='utf-8'))
    entry = mold['parts'][0]
    return dict(caught=len(built.get('caught') or []), mm3=round(float(built.get('caught_mm3') or 0), 1),
                pieces=[(p['name'], round(volume(folder / p['mesh']), 1)) for p in entry.get('pieces', [])],
                lumps=sorted(round(volume(folder / c['mesh']), 1) for c in entry.get('caught', [])))


def answer_first(ctx):
    import numpy as np
    if str(ROOT / 'prometheus') not in sys.path:
        sys.path.insert(0, str(ROOT / 'prometheus'))
    from app import part_names
    app = ctx['app']
    folder = scratch('r5-open-')
    copy = fresh_copy(BOX, folder)
    store = cache_file(copy)
    log = app.home / 'app.log'
    try:
        mark = len(log.read_bytes())
        opened, _ = app.call('open_file', {'path': str(copy)})
        built, _ = app.call('set_pull', {'direction': [0, 0, 1]})          # straight after, finish or not
        need(opened.get('say', '').startswith('Opened') and 'error' not in opened, f"open_file: {opened.get('say', '')[:160]}")
        part = opened['parts'][0]
        need(part.get('draft') and part['draft'].get('status') == 'draft' and part['draft'].get('lumps'),
             'the first answer carries no draft with lumps')
        need(isinstance(opened.get('card'), str) and 'nothing here is proved' in opened['card'], 'the first answer carries no card')
        shapes, names = old_read(copy)
        need([(p['name'], p['solid']) for p in opened['parts']] == list(zip(part_names([dict(name=n) for n in names], copy.stem), range(len(shapes)))),
             f"names and solids {[(p['name'], p['solid']) for p in opened['parts']]} differ from the two-parse read's")
        session = json.loads(Path(opened['session']).read_text(encoding='utf-8'))
        need(len(session['decisions']) == 1 and session['decisions'][0]['kind'] == 'pull',
             f"the log after open_file and set_pull holds {[d['kind'] for d in session['decisions']]}, not one pull")
        need('error' not in built and built.get('caught_mm3') is not None, f"set_pull: {built.get('say', '')[:160]}")
        until, text = time.time() + 60, ''
        while time.time() < until:
            text = log.read_bytes()[mark:].decode('utf-8', 'replace')
            if f'exact read of {copy.name} finished after the answer' in text:
                break
            time.sleep(0.1)
        answered = text.find('open_file {')
        finished = text.find(f'exact read of {copy.name} finished after the answer')
        need(finished >= 0, "the app's log never said the exact read finished after the answer")
        need(0 <= answered < finished, 'the exact read finished before open_file answered')
        need(store.exists(), 'the faces cache file was not written after the answer')
        from prometheus.engine import cad
        body = Path(opened['session']).parent / 'bodies'
        stl = next(body.glob('*-0.stl'))
        need(np.array_equal(stl_triangles(stl), cad.triangles(shapes[0], 0.02).astype(np.float32)),
             "the window's part mesh is not the two-parse read's triangles")
        first = halves(app, opened, built)
        again, _ = app.call('open_file', {'path': str(copy)})                # read again (memory), finish long done
        rebuilt, _ = app.call('set_pull', {'direction': [0, 0, 1]})
        second = halves(app, again, rebuilt)
        need(first == second, f'set_pull straight after open_file built {first}; on the file read again {second}')
        demo, _ = app.call('open_file', {'path': str(DEMO)})
        shapes, names = old_read(DEMO)
        expected = list(zip(part_names([dict(name=n) for n in names], DEMO.stem), range(len(shapes))))
        need([(p['name'], p['solid']) for p in demo['parts']] == expected,
             f"the demo's parts {[(p['name'], p['solid']) for p in demo['parts']]} differ from the two-parse read's {expected}")
    finally:
        store.unlink(missing_ok=True)
    return (f"answered before the exact read finished (log order); draft {len(part['draft']['lumps'])} lumps and the card; "
            f"set_pull straight after: {first['caught']} caught, {first['mm3']} mm3, pieces {first['pieces']} = read again; "
            f"triangles = two-parse read; demo {len(expected)} parts in order")
