"""Builds assembly.step (nine components in Fusion's naming style, laid out on a grid) and assembly.json
(each component's name, solid number and a pull). Run from anywhere:
    python -B prometheus/demo/make_assembly.py
Parts are only moved, never turned, so each one keeps the pull its source case gives it."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.gp import gp_Trsf, gp_Vec
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.XCAFApp import XCAFApp_Application
from OCP.XCAFDoc import XCAFDoc_DocumentTool

from prometheus.engine import cad

EX, HP = ROOT / 'examples', ROOT / 'swarm' / 'hard-parts' / 'hard-f' / 'parts'
S2 = math.sqrt(.5)
# (component name, source file, solid in that file, pull from that file's case)
PARTS = [
    ('Lid',          EX / 'lid-45-degrees.step', [0, S2, S2]),
    ('Spout',        EX / 'angled-spout.step',   [0, 0, 1]),
    ('SkewBody',     EX / 'skew-sliders.step',   [0, 0, 1]),
    ('HookRing',     EX / 'six-hook-ring.step',  [0, 0, 1]),
    ('LipCup',       HP / 'lip-cup.step',        [0, 0, 1]),
    ('GroovePost',   HP / 'groove-post.step',    [0, 0, 1]),
    ('MountBlock',   HP / 'hole-15.step',        [0, 0, 1]),
    ('SnapHook',     HP / 'snap-hook.step',      [0, 0, 1]),
    ('RibPlate',     HP / 'thin-rib.step',       [0, 0, 1]),
]
PITCH, COLUMNS = 190.0, 3      # centre to centre, mm; the widest part is about 135 mm across


def main():
    app = XCAFApp_Application.GetApplication_s()
    document = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), document)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())

    def name(label, text):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(text))

    top = tool.NewShape()
    name(top, 'DemoAssembly')
    entries = []
    for index, (part, path, pull) in enumerate(PARTS):
        shape = cad.solids_in(path)[0]
        box = Bnd_Box()
        BRepBndLib.Add_s(shape, box)
        (x0, y0, z0), (x1, y1, z1) = box.CornerMin().Coord(), box.CornerMax().Coord()
        column, row = index % COLUMNS, index // COLUMNS
        move = gp_Vec(column * PITCH - (x0 + x1) / 2, row * PITCH - (y0 + y1) / 2, -z0)    # bbox centre to the grid, base on z = 0
        trsf = gp_Trsf()
        trsf.SetTranslation(move)
        product = tool.AddShape(shape, False)
        name(product, part)
        name(tool.AddComponent(top, product, TopLoc_Location(trsf)), f'{part}:1')
        entries.append(dict(name=f'{part}:1', solid=index, pull=[round(c, 6) for c in pull],
                            source=str(path.relative_to(ROOT)).replace('\\', '/')))
    tool.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.Transfer(document)
    target = HERE / 'assembly.step'
    writer.Write(str(target))
    (HERE / 'assembly.json').write_text(json.dumps(dict(step='assembly.step', parts=entries), indent=1) + '\n')
    print('wrote', target, len(entries), 'parts')


if __name__ == '__main__':
    main()
