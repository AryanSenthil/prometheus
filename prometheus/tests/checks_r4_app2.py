"""Round 4 checks of tester app2 (the tool server's tools, part 2, and the three doors). In-process where it can be,
so nothing here depends on the machine's speed."""
import math

from checks_harden import app_module
from harness import need


def finite_directions(ctx):
    """A direction that is not three finite numbers, or whose squares overflow, is refused before anything is recorded.
    Old code: [NaN, 0, 1] and "1e999,0,0" were recorded as a pull read as "-X" and wrote NaN into session.json and
    mold.json (not JSON for the window); [1e200, 0, 0] became [0, 0, 0], recorded while the answer said refused."""
    mod = app_module()
    for bad in ([math.nan, 0, 1], [math.inf, 0, 0], [0, -math.inf, 1]):
        try:
            got = mod.unit(bad)
        except mod.Refusal as refusal:
            need(refusal.do, f'the refusal of {bad} has no do')
            continue
        need(False, f'unit({bad}) gave {got}, not a refusal')
    big = mod.unit([1e200, 0, 0])
    need(big == [1.0, 0.0, 0.0], f'unit([1e200, 0, 0]) gave {big}, not [1, 0, 0]')
    tiny = mod.unit([3e-160, 4e-160, 0])
    need(all(abs(a - b) < 1e-12 for a, b in zip(tiny, [0.6, 0.8, 0.0])), f'unit of a tiny direction gave {tiny}')
    return 'NaN and infinite directions refused with a do; 1e200 and 1e-160 directions keep their way'
