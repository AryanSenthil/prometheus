"""The part card: one screen of plain words and numbers for an engineer who has not seen the part."""

import numpy as np

_MAX_LUMPS = 18         # one screen; the rest (the smallest, since lumps come biggest first) are counted


def _direction(d):
    """+Z; "-Y, 27 degrees toward +Z" when it leans toward one other axis; else the vector to two decimals."""
    d = np.asarray(d, dtype=float)
    d = d / np.linalg.norm(d)
    i = int(np.argmax(np.abs(d)))
    main = f"{'+' if d[i] > 0 else '-'}{'XYZ'[i]}"
    if abs(d[i]) > 0.9994:          # within 2 degrees
        return main
    rest = d.copy()
    rest[i] = 0.0
    j = int(np.argmax(np.abs(rest)))
    rest[j] = 0.0
    if np.abs(rest).max() < 0.035:  # leans toward one axis only
        angle = np.degrees(np.arctan2(abs(d[j]), abs(d[i])))
        return f"{main}, {angle:.0f} degrees toward {'+' if d[j] > 0 else '-'}{'XYZ'[j]}"
    return '(' + ', '.join(f'{round(v, 2) + 0.0:.2f}' for v in d) + ')'


def _axis_word(d):
    """An axis without its sense: X, or the vector with its largest component positive."""
    d = np.asarray(d, dtype=float)
    d = d / np.linalg.norm(d)
    i = int(np.argmax(np.abs(d)))
    if d[i] < 0:
        d = -d
    return 'XYZ'[i] if d[i] > 0.9994 else '(' + ', '.join(f'{round(v, 2) + 0.0:.2f}' for v in d) + ')'


def _mm(v):
    return f'{v:.0f}' if v >= 20 else f'{v:.1f}'


def _volume(v):
    return f'{v:,.0f} mm3' if v >= 10 else f'{v:.1f} mm3'


def _lumps(n):
    return f'{n} lump' if n == 1 else f'{n} lumps'


def _what(part, size):
    fill, flat, curved = part.get('fill'), part.get('flat_share'), part.get('round_share')
    if flat is None:
        shape = 'a part'
    elif curved >= 0.5:
        shape = 'a round part'
    elif flat >= 0.6:
        shape = 'a boxy part'
    else:
        shape = 'a part of flat and round faces'
    if fill is not None and fill < 0.35:
        shape += ', thin-walled (it fills {:.0%} of its box)'.format(fill)
    elif fill is not None:
        shape += ' that fills {:.0%} of its box'.format(fill)
    dims = ' x '.join(_mm(v) for v in size)
    line = f'{shape}, {dims} mm (X x Y x Z)'
    volume = part.get('volume_mm3')
    if volume:
        amount = f'{volume:.3g}' if volume < 1 else f"{float(f'{volume:.3g}'):,.0f}"
        line += f', about {amount} mm3 of plastic'
    return line


_ROUND_WORDS = {'hole': ('hole', 'holes'), 'boss': ('boss or pin', 'bosses or pins'),
                'rounded end': ('rounded end (a slot or a partial bore)', 'rounded ends (slots or partial bores)'),
                'rounded edge': ('rounded outer edge', 'rounded outer edges')}


def card(result, part_name, size_mm=None):
    """One screen of text: the part, its main axes, the ranked pulls, each lump numbered as in the pictures."""
    part = result.get('part') or {}
    size = size_mm if size_mm is not None else part.get('size_mm')
    if size is None:
        size = [0.0, 0.0, 0.0]
    elif np.ndim(size) == 0:
        size = [float(size)] * 3
    lines = [f'{part_name}: {_what(part, size)}.']
    if part.get('flat_share') is not None:
        lines.append(f"Faces: {part.get('faces', 0)}, {part['flat_share']:.0%} of the area flat, "
                     f"{part['round_share']:.0%} round.")
    axes = part.get('axes') or []
    if axes:
        lines.append('Main axes (share of the face area facing along them): ' +
                     ', '.join(f"{_axis_word(a['dir'])} {a['share']:.0%}" for a in axes) + '.')
    rounds = part.get('rounds') or []
    if rounds:
        words = []
        for r in rounds[:6]:
            kind = _ROUND_WORDS[r['kind']][r['count'] > 1]
            words.append(f"{r['count']} {kind} {r['across_mm']:g} mm across, along {_axis_word(r['axis'])}")
        more = f'; and {len(rounds) - 6} more sizes' if len(rounds) > 6 else ''
        lines.append('Round features: ' + '; '.join(words) + more + '.')

    lines.append('')
    chosen = result['pulls'][0] if result.get('pulls') else None
    specified = chosen is not None and chosen.get('note') == 'Specified pull.'
    if specified:
        lines.append(f"Pull {_direction(result['pull'])} (as given): {_lumps(chosen.get('lumps', 0))} caught, "
                     f"{_volume(chosen.get('caught_mm3', 0.0))}.")
    else:
        lines.append('Pulls, best first (coarse estimate of the steel each one catches):')
        for i, p in enumerate(result.get('pulls', [])[:5]):
            tail = '  <- the draft uses this one' if i == 0 else ''
            lines.append(f"  {i + 1}. {_direction(p['dir']):<28} {_lumps(p.get('lumps', 0))}, "
                         f"{_volume(p.get('caught_mm3', 0.0))}{tail}")
        if chosen is not None:
            lines.append(f"  Measured finer at {_direction(result['pull'])}: {_lumps(chosen.get('lumps', 0))}, "
                         f"{_volume(chosen.get('caught_mm3', 0.0))}.")

    lumps = result.get('lumps', [])
    lines.append('')
    if not lumps:
        lines.append(f"Nothing caught at {_direction(result['pull'])} on this grid: the part looks free to pull "
                     'straight (the grid can miss catches smaller than about two cells).')
    else:
        lines.append(f"Caught at {_direction(result['pull'])}, numbered as in the pictures "
                     '(sizes across, across, along the pull):')
        for i, lump in enumerate(lumps[:_MAX_LUMPS]):
            n = lump.get('n', i + 1)
            words = lump.get('feature') or lump.get('name') or f'undercut {n}'
            size = lump.get('size_mm')
            dims = f"; {' x '.join(_mm(v) for v in size)} mm" if size else ''
            action = lump.get('action') or {}
            if action.get('kind') in ('slider', 'lifter'):
                way = (f"{action['kind']} toward {_direction(action['dir'])} "
                       f"(frees about {action.get('frees', 0):.0%} on the grid)")
            else:
                way = 'no straight slider or lifter found; needs the engineer'
            lines.append(f"  {n}. {words}. {_volume(lump['mm3'])}{dims}. Proposed: {way}.")
        if len(lumps) > _MAX_LUMPS:
            rest = lumps[_MAX_LUMPS:]
            lines.append(f"  ... and {len(rest)} smaller lumps, {_volume(sum(l['mm3'] for l in rest))} in all.")
        if not result.get('named', True):
            lines.append('  (No faces were given, so the lumps are not named as features.)')
    lines.append('')
    lines.append(f"This is a draft from a grid of about {result.get('grid_mm', 0):.2g} mm; nothing here is proved.")
    return '\n'.join(lines)
