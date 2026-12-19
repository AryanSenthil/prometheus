"""Round 5: the proved checkpoints of a long build do not pile up on disk.

While a part is checking, the app saves the proved pieces of each checkpoint for the window, in a folder of their own
(`builds/<key>/proved-<random>/`, about 2.6 MB a checkpoint on the big housing). Before this check's fix every such
folder stayed: one 20 s guess build on examples/housing-big.step left 5 of them, 13 MB, after the build had landed.
Now at most two exist while it checks (the newest, and the one the window may still be reading), none once the build
has landed, and only the last one when the build is stopped at the ceiling. Runs on its own app with `--budget 2`
(and `--ceiling 12` for the stop), as app-long-build does; asserts folder counts, not times."""
import time
from pathlib import Path

from harness import EXAMPLES, App, need, short

BIG = EXAMPLES / 'housing-big.step'


def proved(home):
    return [d for d in Path(home).rglob('proved-*') if d.is_dir()]


def one_build(port, ceiling=None):
    """(the most proved folders seen while checking, those left after, the final build status)"""
    extra = ['--budget', '2'] + (['--ceiling', str(ceiling)] if ceiling else [])
    app = App(port, extra=extra)
    try:
        app.start()
        opened = app.tool('open_file', {'path': str(BIG)})
        need('error' not in opened, f'open_file refused {BIG.name}: {short(opened.get("say"))}')
        app.tool('set_pull', {'direction': [0, 0, 1], 'why': 'self-check: proved checkpoints on disk'})
        guess = app.tool('guess')
        need('error' not in guess, f'guess refused: {short(guess.get("say"))}')
        most, status, until = 0, None, time.time() + 180
        while time.time() < until:
            most = max(most, len(proved(app.home)))
            answer, _ = app.call('wait_build', {'seconds': 2})
            status = answer.get('build_status')
            if status != 'checking':
                break
        time.sleep(1)
        return most, len(proved(app.home)), status
    finally:
        app.cleanup()


def proved_on_disk(ctx):
    need(BIG.is_file(), f'{BIG.name} is missing from examples/')
    shared = ctx['app']
    shared.cleanup()
    most, left, status = one_build(shared.port)
    need(status == 'done', f'the guess build did not land (build_status {status})')
    need(most <= 2, f'{most} proved-checkpoint folders at once while checking (at most 2)')
    need(left == 0, f'{left} proved-checkpoint folders left after the build landed (none should stay)')
    most_s, left_s, status_s = one_build(shared.port, ceiling=12)
    need(status_s == 'ended', f'with a 12 s ceiling the build was not stopped (build_status {status_s})')
    need(left_s == 1, f'{left_s} proved-checkpoint folders left after the stop (only the last proved state should stay)')
    return (f'landed: at most {most} folders while checking, {left} after; stopped at 12 s: at most {most_s} while '
            f'checking, {left_s} after (the last proved state)')
