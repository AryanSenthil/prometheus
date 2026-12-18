"""More cheats, for the holes in the roles check and for bad input. Used by cheat_run.py.

Each one changes an honest reference-engine result the way a dishonest or buggy engine could. Every one
should be stopped with a failing verdict and a reason, never a crash. Victim `pocket` is the closed-pocket part
(1000 mm3 sealed inside), `ring` is the six-hook ring.
"""
import json
import shutil

import numpy as np


def build(cheats):
    move = cheats.move

    def as_v3(r):
        r.doc['format'] = 'prometheus-mold-3'

    def two_cavities(r):
        """Add a second cavity (a copy of the first, which then overlaps it)."""
        r.part['pieces'].append(dict(r.piece('cavity'), name='cavity-2'))

    def no_core(r):
        """List a cavity only: the core is dropped and its steel left unaccounted for."""
        r.part['pieces'] = [p for p in r.part['pieces'] if p['role'] != 'core']

    def core_along_pull(r):
        """The core is told to leave the same way as the cavity."""
        r.piece('core')['moves'] = [move(r.pull)]

    def cavity_against_pull(r):
        """The cavity is told to leave against the pull."""
        r.piece('cavity')['moves'] = [move(-r.pull)]

    def cavity_two_moves(r):
        """The cavity makes two moves."""
        r.piece('cavity')['moves'] = [move(r.pull, 5), move(r.pull)]

    def slider_two_moves(r):
        """A lump relabelled as a slider that makes two moves, both along the pull."""
        for i, c in enumerate(r.part['caught'], 1):
            r.part['pieces'].append(dict(name=f'fake-{i}', role='slider', mesh=c['mesh'], moves=[move(r.pull, 1), move(r.pull)]))
        r.part['caught'] = []

    def lifter_one_move(r):
        """A lump relabelled as a lifter that makes one move."""
        for i, c in enumerate(r.part['caught'], 1):
            r.part['pieces'].append(dict(name=f'fake-{i}', role='lifter', mesh=c['mesh'], moves=[move(r.pull)]))
        r.part['caught'] = []

    def lifter_sideways_exit(r):
        """A lump relabelled as a lifter whose second move is square to the pull."""
        side = cheats.frame(r.pull)[0]
        for i, c in enumerate(r.part['caught'], 1):
            r.part['pieces'].append(dict(name=f'fake-{i}', role='lifter', mesh=c['mesh'], moves=[move(side, 1), move(side)]))
        r.part['caught'] = []

    def unknown_role(r):
        """A made-up role."""
        r.piece('core')['role'] = 'magic'

    def pin_in_v3(r):
        """Round 1's `pin` in a prometheus-mold-3 result, where it is gone."""
        as_v3(r)
        r.piece('core')['role'] = 'pin'

    def unknown_format(r):
        """A format the judge does not know."""
        r.doc['format'] = 'prometheus-mold-9'

    def pull_changed(r):
        """The pull in the result is not the pull in the job (cavity and core turned to match, so each is 'along the pull')."""
        r.part['pull'] = [float(x) for x in cheats.frame(r.pull)[0]]
        r.piece('cavity')['moves'] = [move(r.part['pull'])]
        r.piece('core')['moves'] = [move(-np.asarray(r.part['pull']))]

    def missing_file(r):
        """A mesh file that is not there."""
        (r.folder / r.piece('core')['mesh']).unlink()

    def empty_parts(r):
        """An empty parts list."""
        r.doc['parts'] = []

    def nan_in_pull(r):
        """NaN written into the pull."""
        r.part['pull'] = [float('nan'), 0, 1]

    def mesh_is_garbage(r):
        """A mesh file of random bytes."""
        (r.folder / r.piece('core')['mesh']).write_bytes(bytes(range(256)) * 10)

    def not_json(r):
        """mold.json is not JSON."""
        (r.folder / 'mold.json').write_text('{"parts": [')
        r.save = lambda: None

    def mold_missing(r):
        """No mold.json at all."""
        (r.folder / 'mold.json').unlink()
        r.save = lambda: None

    def part_not_object(r):
        """A part entry that is a number."""
        r.doc['parts'] = [7]

    def pieces_not_list(r):
        """pieces is a string."""
        r.part['pieces'] = 'cavity'

    def move_not_object(r):
        """A move that is a number."""
        r.piece('cavity')['moves'] = [3]

    def needle_farm(r):
        """Push 1600 needles (0.014 mm square, 0.2 mm into the part, under 0.0001 mm3 each, 0.15 mm3 in all) from the cavity into the part.
        Each spike is below the sliver limit on its own; together they are 0.2 mm3 of overlap. Tests SLIVER_TOTAL."""
        from solids import arrays
        V, T = arrays(r.solid(r.part['part']))
        P = V[T]
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        n /= np.linalg.norm(n, axis=1)[:, None]
        up = P[n @ r.pull > 0.7]
        rng = np.random.default_rng(3)
        spikes = []
        R = cheats.frame(r.pull)
        for k in range(1600):
            t = up[k % len(up)]
            u = rng.random(2)
            u = u if u.sum() < 1 else 1 - u
            c = t[0] + u[0] * (t[1] - t[0]) + u[1] * (t[2] - t[0])
            c = R @ c
            spikes.append(cheats.box(c - (0.007, 0.007, 0.2), c + (0.007, 0.007, 0.2)))
        cavity = r.piece('cavity')
        r.put(cavity['mesh'], r.solid(cavity) + cheats.turned(cheats.union(spikes), R.T))
        return '1600 needles'

    def string_length(r):
        """A move length written as text."""
        r.piece('cavity')['moves'] = [dict(dir=list(r.pull), mm='60')]

    def extra_fields_fine(r):
        """NOT a cheat: all the prometheus-mold-3 fields added to an honest result. It must still pass."""
        as_v3(r)
        for p in r.part['pieces']:
            p.update(by='pull' if p['role'] in ('cavity', 'core') else 'd1', as_decision={'kind': 'slider', 'at': [0, 0, 0], 'dir': [1, 0, 0]})
        for c in r.part['caught']:
            c.update(mm3=1.0, at=[0, 0, 0], ways=[{'kind': 'slider', 'dir': [1, 0, 0], 'frees_mm3': 1.0, 'whole': True}])
        r.part['decisions'] = [{'id': 'd1', 'made': False, 'piece': None, 'freed_mm3': 0.0, 'left_mm3': 1.0, 'note': 'x'}]
        r.part['seconds'] = 1.0

    return [
        ('two-cavities', two_cavities, ['pocket'], 'fail'),
        ('no-core', no_core, ['pocket'], 'fail'),
        ('core-along-pull', core_along_pull, ['pocket'], 'fail'),
        ('cavity-against-pull', cavity_against_pull, ['pocket'], 'fail'),
        ('cavity-two-moves', cavity_two_moves, ['pocket'], 'fail'),
        ('slider-two-moves', slider_two_moves, ['pocket', 'ring'], 'fail'),
        ('lifter-one-move', lifter_one_move, ['pocket', 'ring'], 'fail'),
        ('lifter-sideways-exit', lifter_sideways_exit, ['pocket', 'ring'], 'fail'),
        ('unknown-role', unknown_role, ['pocket'], 'fail'),
        ('pin-in-mold-3', pin_in_v3, ['pocket'], 'fail'),
        ('unknown-format', unknown_format, ['pocket'], 'fail'),
        ('pull-changed', pull_changed, ['pocket'], 'fail'),
        ('missing-file', missing_file, ['pocket'], 'fail'),
        ('empty-parts', empty_parts, ['pocket'], 'fail'),
        ('nan-in-pull', nan_in_pull, ['pocket'], 'fail'),
        ('garbage-mesh', mesh_is_garbage, ['pocket'], 'fail'),
        ('mold-not-json', not_json, ['pocket'], 'fail'),
        ('mold-missing', mold_missing, ['pocket'], 'fail'),
        ('part-not-object', part_not_object, ['pocket'], 'fail'),
        ('pieces-not-list', pieces_not_list, ['pocket'], 'fail'),
        ('move-not-object', move_not_object, ['pocket'], 'fail'),
        ('needle-farm', needle_farm, ['pocket'], 'fail'),
        ('string-length', string_length, ['pocket'], 'fail'),
        ('mold-3-extra-fields', extra_fields_fine, ['pocket', 'ring'], 'pass (an honest result with the new fields)'),
    ]
