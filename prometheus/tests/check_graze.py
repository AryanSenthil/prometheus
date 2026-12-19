"""Standalone counterexamples for the graze review. Run with the project's Python and -B."""

import argparse
from math import radians
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from graze import PARTS, PULL, verify

import manifold3d as m
import numpy as np

from prometheus import engine
from prometheus.engine import geometry, worker
from swarm.judge import solids


def describe(result):
    for piece in result['pieces']:
        print(piece['name'], f"moves={len(piece['moves'])}", piece.get('proof', ''), piece.get('note', ''))
    for lump in result['caught']:
        if len(result['caught']) <= 3 or 'Move 1 bites' in lump['note'] or 'grazes' in lump['note']:
            print(lump['name'], f"{lump['mm3']:.6f} mm3", lump['note'])
    print('caught count', len(result['caught']))


def limit():
    part = m.Manifold.cube((40, 40, 5)).translate((0, 0, 20)) + m.Manifold.cube((10, 10, 20)).translate((30, 30, 0))
    halve = geometry.Mold.halves
    for depth, width, height in ((0.34, 2, 1), (2, 2, 1), (20, 20, 10)):
        def put_tab_on_cavity(mold, *args):
            lumps = halve(mold, *args)
            tab = m.Manifold.cube((depth, width, height)).translate((0, 5, 20 - height))
            tab = geometry.turned(tab, mold.R) ^ mold.core
            mold.core -= tab
            mold.cavity += tab
            share = 100 * tab.volume() / mold.cavity.volume()
            print(f'tab {tab.volume():.6f} mm3, {share:.6f}% of cavity, {depth:g} mm deep')
            return lumps

        with patch.object(geometry.Mold, 'halves', put_tab_on_cavity):
            _, result = worker.initial(worker.triangles(part), PULL, float('inf'), lambda *_: None)
        describe(result)
        verify(dict(result, seconds=result.get("seconds", 0.0)))


def core():
    step = PARTS / 'housing.step'
    tri = engine.read(step)[0]['tri']
    # Reverse the pull so the physical sweep which catches the original fins is now the core's sweep.
    pull = [0, 0, -1]
    halve = geometry.Mold.halves

    def put_fins_on_core(mold, *args):
        lumps = halve(mold, *args)
        both = mold.shade[-1] ^ mold.shade[1]
        fins = geometry.slight(both - mold.part - geometry.union(lumps))
        mold.cavity = mold.bare_cavity
        mold.core += fins
        print(f'core fins {fins.volume():.6f} mm3, dust {mold.fin_dust:.6f}, budget {mold.dust_budget:.6f}')
        return lumps

    with patch.object(geometry.Mold, 'halves', put_fins_on_core):
        state, result = worker.initial(tri, pull, float('inf'), lambda *_: None)
    print(f'accepted omission {state.m.omitted_dust:.6f} mm3')
    describe(result)
    verify(dict(result, seconds=result.get("seconds", 0.0)), step)
    print('unmodified carrier policy at the same pull')
    result = engine.build(tri, pull, budget=120, ways=False)
    describe(result)
    verify(dict(result, seconds=result.get("seconds", 0.0)), step)


def thin():
    block = m.Manifold.cube((20, 20, 20))
    for width in (0.003, 0.012):
        cutter = m.Manifold.cube((5, width, 2)).translate((-1, 8, 8))
        part = block - cutter
        steel = block ^ cutter
        bites = [(solids.sweep(steel, (0, 0, sign), 20) ^ part).volume() for sign in (1, -1)]
        print(f'slot {width:g} mm, required steel {steel.volume():.6f} mm3, swept overlaps {bites}')
        state, result = worker.initial(worker.triangles(part), PULL, float('inf'), lambda *_: None)
        mold = state.m
        print(f'dust budget {mold.dust_budget:.6f} mm3, recorded omission {mold.omitted_dust:.6f} mm3')
        describe(result)
        for name in ('pieces', 'caught'):
            exported = geometry.union(solids.from_triangles(item['solid']) for item in result[name])
            print(name, f'contains {(exported ^ steel).volume():.6f} mm3 of slot steel')
        verify(dict(result, seconds=result.get("seconds", 0.0)))


def tilted():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer

    trsf = gp_Trsf()
    trsf.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 2, 0.5)), radians(37))
    axis = trsf.VectorialPart()
    pull = [axis.Value(i, 3) for i in (1, 2, 3)]
    with tempfile.TemporaryDirectory(prefix='prometheus-check-graze-') as folder:
        step = Path(folder, 'housing-37-degrees.step')
        reader = STEPControl_Reader()
        assert reader.ReadFile(str(PARTS / 'housing.step')) == IFSelect_RetDone
        assert reader.TransferRoots() == 1
        rotated = BRepBuilderAPI_Transform(reader.OneShape(), trsf, True).Shape()
        writer = STEPControl_Writer()
        assert writer.Transfer(rotated, STEPControl_AsIs) == IFSelect_RetDone
        assert writer.Write(str(step)) == IFSelect_RetDone
        tri = engine.read(step)[0]['tri']
        print(f'{len(tri)} triangles, pull {np.round(pull, 8).tolist()}')
        result = engine.build(tri, pull, budget=120, ways=False)
        print(f"build {result['seconds']:.3f} s")
        describe(result)
        verify(result, step)


if __name__ == '__main__':
    probes = {'limit': limit, 'core': core, 'thin': thin, 'tilted': tilted}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('probe', choices=probes)
    probes[parser.parse_args().probe]()
