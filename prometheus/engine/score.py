"""The demolding score: how hard a caught lump is to get out, 0 to 100, made only from measured facts.

High end: one ordinary piece frees it. Low end: nothing gets it out and the part must be revised (split the part or
change the feature). It is not a probability. Every weight is named here so the owner can change it in a minute;
nothing else in the engine decides the number. Pure: no geometry, no imports.

Facts (measured in facts.py; a fact that was not measured is absent, and its factor is then left out):
  frees      share of the lump the best proved way frees, 0..1
  kind       'slider' (one move) or 'lifter' (a step, then the pull)
  room_deg   how far that way's direction can swing and still free it, degrees
  stroke     travel needed before the steel is clear of the part, as a share of the block along that way
  thin_mm    the moving steel at its thinnest, mm
  closed     (no proved way) share of the lump's skin that lies against the part, 0..1
  blocked_by (no proved way) 'part', or 'tooling' when in some direction only other steel stands in the way
"""

ONE_MOVE = 1.00         # a slider
TWO_MOVES = 0.90        # a lifter
ROOM_FLOOR = 0.90       # factor when only the exact direction works. It was 0.60 at first; measuring showed that a
                        # slider in a bore can never tilt and is still the plainest slider there is, so the floor
                        # is set where a plain slider (90) and a plain hook lifter (about 82) land in 'plain'.
ROOM_FULL_DEG = 30.0    # a swing this wide or wider counts in full
STROKE_EASY = 0.5       # travel up to this share of the block costs nothing
STROKE_FULL = 1.0       # travel of the whole block ...
STROKE_FLOOR = 0.80     # ... costs this factor (and beyond it too)
THIN_MM = 1.0           # moving steel thinner than this ...
THIN = 0.85             # ... costs this factor
NO_WAY_TOP = 15.0       # most a lump with no proved way can score: all of its skin open
TOOLING_ONLY = 15.0     # no proved way, but in some direction only other tooling is in the way
# The owner's words (17 Dec): plain, moderate, hard, revise. All four say how difficult it is.
BANDS = ((80, 'plain'), (50, 'moderate'), (20, 'hard'), (0, 'revise'))


def factors(facts):
    """Each measured fact's factor on 100 (a lump with a proved way)."""
    out = {}
    if 'frees' in facts:
        out['frees'] = max(0.0, min(1.0, float(facts['frees'])))
    if 'kind' in facts:
        out['kind'] = ONE_MOVE if facts['kind'] == 'slider' else TWO_MOVES
    if 'room_deg' in facts:
        out['room_deg'] = ROOM_FLOOR + (1 - ROOM_FLOOR) * min(max(float(facts['room_deg']), 0.0), ROOM_FULL_DEG) / ROOM_FULL_DEG
    if 'stroke' in facts:
        r = float(facts['stroke'])
        out['stroke_mm'] = 1.0 if r <= STROKE_EASY else STROKE_FLOOR if r >= STROKE_FULL else \
            1.0 - (1.0 - STROKE_FLOOR) * (r - STROKE_EASY) / (STROKE_FULL - STROKE_EASY)
    if 'thin_mm' in facts:
        out['thin_mm'] = THIN if float(facts['thin_mm']) < THIN_MM else 1.0
    return out


def value(facts):
    """The score, a whole number 0..100, or None when nothing was measured."""
    if 'frees' in facts and facts['frees'] > 0:
        v = 100.0
        for f in factors(facts).values():
            v *= f
        return int(round(v))
    if 'closed' in facts:
        if facts['closed'] >= 0.999:
            return 0
        if facts.get('blocked_by') == 'tooling':
            return int(round(TOOLING_ONLY))
        return int(round(NO_WAY_TOP * (1.0 - float(facts['closed']))))
    return None


def band(v):
    if v is None:
        return None
    return next(name for low, name in BANDS if v >= low)


def part(scores):
    """A part's score from its caught lumps' scores: the lowest value (None while any is still unknown)."""
    values = [s.get('value') for s in scores]
    low = None if any(v is None for v in values) else min(values, default=None)
    return dict(value=low, band=band(low), of=len(scores))
