"""The draft on open (round 3, job quick-app): the quick mold's proposal arrives with open_file, lives in the session and
in mold.json but never in the list of decisions, and only the engineer's word (set_pull, keep with a draft lump number)
records anything. look gives the card and four PNGs, try answers what-ifs and records nothing."""
import json
import subprocess
import sys
from pathlib import Path

from harness import BOX, ROOT, need, short
from checks_app import mcp_session

PNG = b'\x89PNG\r\n\x1a\n'


def decisions(opened):
    return json.loads(Path(opened['session']).read_text(encoding='utf-8'))['decisions']


def draft_in_mold(app):
    mold = app.get('/result/mold.json')
    return mold['file_parts'][0].get('draft'), mold['file_parts'][0]


def app_draft(ctx):
    """open_file answers with the draft (pull, numbered named lumps with proposals, card) and records nothing; mold.json
    carries the draft block with status draft, then checked after set_pull with the draft's pull, then stale after
    another pull; look gives four PNGs; try answers a pull and a move and records nothing; caught before a pull answers
    without refusing; keep of a draft lump is refused without a pull and then records exactly one entry or nothing.
    Catches: a draft written into the decision list, a missing or misnumbered draft block, status never moving,
    keep recording a pull the engineer did not give."""
    app = ctx['app']
    opened, open_s = app.call('open_file', {'path': str(BOX)})
    need('error' not in opened, f'open_file refused the box: {short(opened.get("say"))}')
    draft = opened['parts'][0].get('draft')
    need(draft and draft['status'] == 'draft' and draft['lumps'], f'open_file gave no draft with lumps: {short(draft)}')
    need([l['n'] for l in draft['lumps']] == list(range(1, len(draft['lumps']) + 1)), 'draft lumps are not numbered 1..n')
    need(all(l.get('name') and l.get('action', {}).get('kind') for l in draft['lumps']), 'a draft lump has no name or no action')
    need('mesh' not in draft['lumps'][0], 'the agent\'s draft carries meshes')
    need('proved' in (opened.get('card') or '').lower(), f'the card does not say what is proved: {short(opened.get("card"))}')
    need('not proved' in opened['say'].lower(), f'open_file does not say the draft is not proved: {short(opened["say"])}')
    need(decisions(opened) == [], 'the session has decisions after open_file alone')
    first_draft_s = opened.get('draft_s')
    need(opened.get('draft_s', 99) <= 3.0, f"open_file waited {opened.get('draft_s')} s for the draft of a small box")
    block, entry = draft_in_mold(app)
    need(block and block['status'] == 'draft' and len(block['lumps']) == len(draft['lumps']), 'mold.json has no draft block, or another one')
    status, _, body = app.raw('GET', '/result/' + block['lumps'][0]['mesh'])
    need(status == 200 and len(body) > 84, f"the first draft mesh is not served ({status})")

    looked, look_s = app.call('look')
    pictures = looked.get('pictures') or []
    need(looked.get('status') == 'draft' and len(pictures) == 4, f'look gave {len(pictures)} pictures, status {looked.get("status")}')
    need(all(Path(f).read_bytes()[:8] == PNG for f in pictures), 'a look picture is not a PNG')
    need(len(looked.get('legend') or []) == len(draft['lumps']), 'the legend does not number every draft lump')

    other = [1, 0, 0] if abs(draft['pull'][0]) < 0.9 else [0, 1, 0]
    tried, try_s = app.call('try', {'pull': other})
    need('error' not in tried and tried.get('recorded') is False, f'try with a pull: {short(tried.get("say"))}')
    replies = mcp_session(app.port, [('tools/call', dict(name='look', arguments={})),
                                     ('tools/call', dict(name='try', arguments={'pull': [1, 0, 0]}))])
    images = [c for c in replies[2]['result']['content'] if c.get('type') == 'image' and c.get('mimeType') == 'image/png']
    need(len(images) == 4 and replies[2]['result']['structuredContent'].get('card') == looked.get('card'),
         f'look through mcp.py gave {len(images)} PNG images, or another card')
    need(replies[3]['result']['structuredContent'].get('recorded') is False, 'try through mcp.py did not answer')
    done = subprocess.run([sys.executable, '-B', str(ROOT / 'prometheus' / 'tool.py'), '--port', str(app.port), 'try', 'lump=1',
                           'piece=slider', 'direction=+X'], cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', timeout=120)
    need(done.returncode == 0 and json.loads(done.stdout).get('recorded') is False, f'try through tool.py: {short(done.stdout or done.stderr)}')
    movable = next((l for l in draft['lumps'] if l['action']['kind'] in ('slider', 'lifter')), None)
    if movable:
        moved, move_s = app.call('try', {'lump': movable['n'], 'piece': movable['action']['kind'], 'direction': movable['action']['dir']})
        need('error' not in moved and 0 <= moved.get('frees', -1) <= 1, f'try with a move: {short(moved.get("say"))}')
    caught = app.tool('caught')
    need('error' not in caught and caught.get('lumps') == [] and 'not' in caught['say'].lower(), f'caught before a pull: {short(caught.get("say"))}')
    refused = app.tool('keep', {'pieces': movable['n'] if movable else 1})
    need('error' in refused and 'set_pull' in (refused.get('do') or ''), f'keep without a pull was not refused: {short(refused.get("say"))}')
    need(decisions(opened) == [], 'a refused keep left a decision')

    pulled = app.tool('set_pull', {'direction': draft['pull'], 'why': 'self-check: the draft pull'})
    need('error' not in pulled, f'set_pull with the draft pull: {short(pulled.get("say"))}')
    if pulled.get('build_status') == 'checking':
        app.tool('wait_build')
    block, _ = draft_in_mold(app)
    need(block['status'] == 'checked', f"after the exact build at the draft's pull the status is {block['status']}")
    kept = ''
    if movable:
        before = len(decisions(opened))
        answer = app.tool('keep', {'pieces': movable['n'], 'why': 'self-check'})
        built_pieces = app.get('/result/mold.json')['parts'][0]['pieces']
        after = decisions(opened)
        made = answer.get('recorded') is not False and 'error' not in answer
        need(len(after) == before + (1 if made else 0), f'keep of draft lump {movable["n"]} left {len(after) - before} new entries')
        if made:
            need(after[-1]['kind'] == 'keep' and after[-1].get('from') == 'draft' and len(after[-1]['items']) == 1,
                 f'the kept draft lump is recorded as {short(after[-1])}')
        kept = f"keep {movable['n']} {'recorded one entry' if made else 'was refused by the exact engine and recorded nothing'}"
        if made:                       # a kept draft lump replays like any decision
            log = decisions(opened)
            app.restart()
            again = app.tool('open_file', {'path': opened['session']})
            need('error' not in again, f'the session with a kept draft lump did not replay: {short(again.get("say"))}')
            need(decisions(again) == log, 'the replayed session has another list of decisions')
            need(app.get('/result/mold.json')['parts'][0]['pieces'] and
                 [q['name'] for q in app.get('/result/mold.json')['parts'][0]['pieces']] == [q['name'] for q in built_pieces],
                 'the replayed build has other pieces')
            kept += ', replayed after a restart with the same pieces'
            opened = again
    app.tool('set_pull', {'direction': other, 'why': 'self-check: another pull'})
    block, _ = draft_in_mold(app)
    need(block['status'] == 'stale', f"after another pull the status is {block['status']}")
    return (f"draft in {first_draft_s} s ({open_s:.1f} s call): pull {draft['pull_words']}, {len(draft['lumps'])} lumps; "
            f"no decisions after open; look {look_s:.2f} s, 4 PNGs, also through mcp.py as images; try {try_s:.2f} s, also through "
            f"tool.py and mcp.py; draft, checked, stale; {kept}")
