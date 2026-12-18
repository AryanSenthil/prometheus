"""The part card: one screen of plain words and numbers for an engineer who has not seen the part."""

import numpy as np

_MAX_LUMPS = 18         # one screen; the rest (the smallest, since lumps come biggest first) are counted


def _direction(d):
    """+Z, -X, or the vector to two decimals when it is not near an axis."""
    d = np.asarray(d, dtype=float)
    d = d / np.linalg.norm(d)
    i = int(np.argmax(np.abs(d)))
    if abs(d[i]) > 0.9994:          # within 2 degrees
        return f"{'+' if d[i] > 0 else '-'}{'XYZ'[i]}"
    return '(' + ', '.join(f'{v:.2f}' for v in d) + ')'


def _axis_word(d):
    d = np.abs(np.asarray(d, dtype=float))
    i = int(np.argmax(d))
    return 'XYZ'[i] if d[i] > 0.9994 else _direction(d)


def _mm(v):
    return f'{v:.0f}' if v >= 20 else f'{v:.1f}'


def _volume(v):
    return f'{v:,.0f} mm3' if v >= 10 else f'{v:.1f} mm3'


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
    if part.get('volume_mm3'):
        line += f', about {part["volume_mm3"]:,.0f} mm3 of plastic'
    return line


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
            many = r['count'] > 1
            kind = ('holes' if many else 'hole') if r['kind'] == 'hole' else ('bosses or pins' if many else 'boss or pin')
            words.append(f"{r['count']} {kind} {r['across_mm']:g} mm across along {_axis_word(r['axis'])}")
        more = f' and {len(rounds) - 6} more sizes' if len(rounds) > 6 else ''
        lines.append('Round features: ' + '; '.join(words) + more + '.')

    lines.append('')
    chosen = result['pulls'][0] if result.get('pulls') else None
    specified = chosen is not None and chosen.get('note') == 'Specified pull.'
    if specified:
        lines.append(f"Pull {_direction(result['pull'])} (as given): {result['pulls'][0].get('lumps', 0)} lumps "
                     f"caught, {_volume(result['pulls'][0].get('caught_mm3', 0.0))}.")
    else:
        lines.append('Pulls, best first (coarse estimate of the steel each one catches):')
        for i, p in enumerate(result.get('pulls', [])[:5]):
            tail = '  <- the draft uses this one' if i == 0 else ''
            lines.append(f"  {i + 1}. {_direction(p['dir']):<22} {p.get('lumps', 0):>3} lumps, "
                         f"{_volume(p.get('caught_mm3', 0.0))}{tail}")
        if chosen is not None:
            lines.append(f"  Measured finer at {_direction(result['pull'])}: {chosen.get('lumps', 0)} lumps, "
                         f"{_volume(chosen.get('caught_mm3', 0.0))}.")

    lumps = result.get('lumps', [])
    lines.append('')
    if not lumps:
        lines.append(f"Nothing caught at {_direction(result['pull'])} on this grid: the part looks free to pull "
                     'straight (the grid can miss catches smaller than about two cells).')
    else:
        lines.append(f"Caught at {_direction(result['pull'])}, numbered as in the pictures:")
        for i, lump in enumerate(lumps[:_MAX_LUMPS]):
            n = lump.get('n', i + 1)
            words = lump.get('feature') or lump.get('name') or f'undercut {n}'
            size = lump.get('size_mm')
            dims = f", {' x '.join(_mm(v) for v in size)} mm" if size else ''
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
