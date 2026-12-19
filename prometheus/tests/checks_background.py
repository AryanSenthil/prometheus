"""The long build: an exact build that needs longer than the tool's answer time goes on in the background.

On the big synthetic housing (examples/housing-big.step) set_pull must answer within the budget saying it is still
checking; while it checks, nothing of that part is drawn as caught (mold.json has no built entry for it, so the window
has nothing red to draw) and `caught` says the status; the exact result lands later and wait_build returns it; the
stock block (the engine's fallback) is never a result. An undo during the wait stops the running build; bringing the
pull back starts it again.

The halves of the big housing took about 19 s before graze's fix and about 7.5 s after it, inside the app's own 8 s
budget, so on the default budget the long path is never taken. The check therefore runs on its own app on the same
port with a 2 s answer time (`app.py --budget 2`), well under the 7.5 s the halves take on this computer."""
import time

from harness import EXAMPLES, App, Fail, need, short
from checks_app import current_part

BIG = EXAMPLES / 'housing-big.step'
BUDGET_S = 2.0            # the answer time this check gives its own app (--budget): a build tool answers within this
ANSWER_SLACK_S = 1.5      # the answer's own work after the wait (saving, writing mold.json, HTTP)
LAND_WITHIN_S = 120.0     # app.CEILING
STOCK_NOTE = 'not worked out within the time budget'      # the engine's note on the stock block and on unfinished steel


def drawn(app):
    """(built entry of the current part or None, its file_parts row) from mold.json, as the window reads it."""
    mold = app.get('/result/mold.json')
    entry = next((p for p in mold.get('parts', []) if p['name'] == mold['current']), None)
    row = next(p for p in mold['file_parts'] if p['name'] == mold['current'])
    return entry, row


def no_stock(entry, when):
    if entry is None:
        return
    notes = [c.get('note', '') for c in entry.get('caught', [])]
    need(not any(STOCK_NOTE in n for n in notes), f'{when}: a caught lump carries the engine\'s unfinished note: {short(notes)}')


def start_checking(app, what):
    answer, seconds = app.call('set_pull', {'direction': [0, 0, 1], 'why': 'self-check: long build'})
    need('error' not in answer, f'{what}: set_pull refused: {short(answer.get("say"))}')
    need(seconds <= BUDGET_S + ANSWER_SLACK_S, f'{what}: set_pull answered after {seconds:.1f} s, over the {BUDGET_S:g} s budget')
    need(answer.get('build_status') == 'checking', f'{what}: set_pull did not say it is still checking ({seconds:.1f} s): {short(answer.get("say"))}')
    need(answer['say'].startswith('Pull for') and 'Still checking' in answer['say'], f'{what}: the say does not tell the status: {short(answer["say"])}')
    entry, row = drawn(app)
    need(entry is None, f'{what}: mold.json has a built entry for the part while it is still checking (it would be drawn)')
    need((row.get('checking') or {}).get('words'), f'{what}: mold.json does not tell the window the part is checking')
    return answer, seconds


def long_build(ctx):
    """Stops the shared app (run.py starts it again for the next check that needs it) and runs on its own, started with
    --budget 2 on the same port, so the big housing is still checking when set_pull answers."""
    need(BIG.is_file(), f'{BIG.name} is missing from examples/')
    shared = ctx['app']
    shared.cleanup()
    app = App(shared.port, extra=['--budget', f'{BUDGET_S:g}'])
    try:
        app.start()
        return checked(app)
    finally:
        app.cleanup()


def checked(app):
    opened = app.tool('open_file', {'path': str(BIG)})
    need('error' not in opened, f'open_file refused {BIG.name}: {short(opened.get("say"))}')

    # 1. set_pull answers inside the budget with a status; undo stops it; bringing it back starts it again
    start_checking(app, 'first set_pull')
    undone = app.tool('undo')
    need('error' not in undone and 'no pull now' in undone['say'], f'undo during the wait: {short(undone.get("say"))}')
    entry, row = drawn(app)
    need(entry is None and not row.get('checking'), 'after undo the part still shows a build or a checking status')
    back, seconds = app.call('undo', {'decision': undone.get('decision')})
    need(back.get('build_status') == 'checking', f'bringing the pull back did not start the build again: {short(back.get("say"))}')
    need(seconds <= BUDGET_S + ANSWER_SLACK_S, f'bringing the pull back answered after {seconds:.1f} s')
    started = time.perf_counter() - seconds

    # 2. during the wait: the tools say the status, and nothing is drawn as caught
    answer = app.tool('caught')
    need(answer.get('build_status') == 'checking' and not answer.get('lumps'), f'caught during the wait: {short(answer.get("say"))}')
    refused = app.tool('free_lump', {'lump': 'caught-1', 'way': 1})
    need('error' in refused and 'wait_build' in (refused.get('do') or ''), f'free_lump during the wait: {short(refused.get("say"))}')
    try:                                    # the checks' own reader of mold.json says checking, not a StopIteration
        current_part(app)
        need(False, 'current_part read a built entry while the part is still checking')
    except Fail as said:
        need('still checking' in str(said) and 'wait_build' in str(said), f'current_part during the wait: {said}')
    polls = 0
    while True:
        entry, row = drawn(app)
        polls += 1
        if entry is not None:
            need(not row.get('checking'), 'mold.json has both a built entry and a checking status for the part')
            break
        need(row.get('checking'), 'the part has neither a build nor a checking status during the wait')
        need(time.perf_counter() - started < LAND_WITHIN_S + 10, f'no result within {LAND_WITHIN_S:g} s')
        if polls == 3:
            waited = app.tool('wait_build', {'seconds': 0.5})
            need(waited.get('build_status') in ('checking', 'done'), f'wait_build with 0.5 s: {short(waited.get("say"))}')
        time.sleep(0.5)
    landed = time.perf_counter() - started

    # 3. the result: exact halves and caught lumps, never the stock block; wait_build returns it
    no_stock(entry, 'the landed result')
    need(entry.get('pieces'), 'the landed result has no pieces')
    result = app.tool('wait_build')
    need(result.get('build_status') == 'done', f'wait_build after landing: {short(result.get("say"))}')
    need(isinstance(result.get('caught'), list) and result.get('pieces'), f'wait_build did not return the result: {short(result)}')
    after = app.tool('decisions')
    rows = after.get('decisions') or []
    need(rows and (rows[-1].get('result') or {}).get('built') is True,
         f'the decision that started the build did not get its outcome when it landed: {short(rows[-1:] if rows else rows)}')
    return (f'own app with --budget {BUDGET_S:g}: set_pull said checking within the budget; nothing drawn while checking '
            f'({polls} looks at mold.json); landed {landed:.1f} s after the pull was brought back, '
            f'{len(entry.get("caught", []))} lumps, {len(entry["pieces"])} pieces')
