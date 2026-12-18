"""Reading a STEP file into triangles. Kept apart so Open CASCADE is only loaded when a file is new."""
import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS


def solids_in(step):
    """Every solid in a STEP file, in file order."""
    reader = STEPControl_Reader()
    if reader.ReadFile(str(step)) != IFSelect_RetDone:
        raise ValueError(f'cannot read {step}')
    reader.TransferRoots()
    found, explorer = [], TopExp_Explorer(reader.OneShape(), TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def triangles(shape, accuracy):
    """Triangles of a solid, (n, 3, 3), outward facing, accurate to `accuracy` mm on curved faces."""
    BRepMesh_IncrementalMesh(shape, accuracy, False, 0.2, True)
    out, explorer = [], TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face, location = TopoDS.Face(explorer.Current()), TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, location)
        if mesh is not None:
            move = location.Transformation()
            points = np.array([mesh.Node(i).Transformed(move).Coord() for i in range(1, mesh.NbNodes() + 1)])
            index = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)]) - 1
            if face.Orientation() == TopAbs_REVERSED:
                index = index[:, [0, 2, 1]]
            out.append(points[index])
        explorer.Next()
    return np.concatenate(out)
