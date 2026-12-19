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
    return _solids(reader.OneShape())


def _solids(shape):
    found, explorer = [], TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


def read(step):
    """(solids, names): what solids_in(step) and names(step, solids) give, from one parse of the file instead of two.
    The XCAF reader that finds the names holds a plain STEP reader of its own; its shape is the one solids_in reads,
    so the solids come in the same order with the same geometry. If that route fails in any way, the two parses."""
    try:
        document, reader = _document(step)
        shapes = _solids(reader.ChangeReader().OneShape()) if document is not None else []
    except Exception:
        shapes = []
    if shapes:
        try:
            return shapes, _names_in(document, shapes)
        except Exception:
            return shapes, [None] * len(shapes)
    shapes = solids_in(step)
    return shapes, names(step, shapes)


def triangles(shape, accuracy, counts=None):
    """Triangles of a solid, (n, 3, 3), outward facing, accurate to `accuracy` mm on curved faces.
    If `counts` is a list, the number of triangles of each face (in the order faces() lists them) is appended."""
    BRepMesh_IncrementalMesh(shape, accuracy, False, 0.2, True)
    out, explorer = [], TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face, location = TopoDS.Face(explorer.Current()), TopLoc_Location()
        mesh = BRep_Tool.Triangulation_s(face, location)
        if counts is not None:
            counts.append(0 if mesh is None else mesh.NbTriangles())
        if mesh is not None:
            move = location.Transformation()
            points = np.array([mesh.Node(i).Transformed(move).Coord() for i in range(1, mesh.NbNodes() + 1)])
            index = np.array([mesh.Triangle(i).Get() for i in range(1, mesh.NbTriangles() + 1)]) - 1
            if face.Orientation() == TopAbs_REVERSED:
                index = index[:, [0, 2, 1]]
            out.append(points[index])
        explorer.Next()
    return np.concatenate(out)

def faces(shape):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.GeomAbs import GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone

    result = []
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        face = TopoDS.Face(explorer.Current())
        props = GProp_GProps()
        BRepGProp.SurfaceProperties_s(face, props)
        surface = BRepAdaptor_Surface(face)
        kind = surface.GetType()
        row = dict(kind='other', area=props.Mass(), point=list(props.CentreOfMass().Coord()))
        if kind == GeomAbs_Plane:
            row['kind'] = 'plane'
        elif kind in (GeomAbs_Cylinder, GeomAbs_Cone):
            cylinder = kind == GeomAbs_Cylinder
            geom = surface.Cylinder() if cylinder else surface.Cone()
            row.update(kind='cylinder' if cylinder else 'cone', point=list(geom.Location().Coord()),
                       axis=list(geom.Axis().Direction().Coord()),
                       radius=geom.Radius() if cylinder else geom.RefRadius())
        result.append(row)
        explorer.Next()
    return result


_PLACEHOLDERS = ('Open CASCADE STEP translator', '=>[')
_GENERIC = ('compound', 'solid', 'shell', 'none', 'unnamed')


def names(step, shapes):
    """The name the STEP file gives each solid in `shapes` (the list solids_in returned), or None.

    A component's own name ("M4Holder:1" in a Fusion export) wins over the name of the product it
    refers to. Solids are matched to the document's by volume and centre, so the order of
    `shapes` is never changed. Names that are only a translator's placeholder (or only a number) counts as none."""
    try:
        return _names(step, shapes)
    except Exception:
        return [None] * len(shapes)


def _names(step, shapes):
    document, _ = _document(step)
    if document is None:
        return [None] * len(shapes)
    return _names_in(document, shapes)


def _document(step):
    """The file read into an XCAF document with its names: (document, reader), or (None, reader) if it fails."""
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFApp import XCAFApp_Application

    document = TDocStd_Document(TCollection_ExtendedString('XmlOcaf'))
    XCAFApp_Application.GetApplication_s().NewDocument(TCollection_ExtendedString('MDTV-XCAF'), document)
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(str(step)) != IFSelect_RetDone or not reader.Transfer(document):
        return None, reader
    return document, reader


def _names_in(document, shapes):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TDataStd import TDataStd_Name
    from OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
    from OCP.TDF import TDF_Label
    from OCP.XCAFDoc import XCAFDoc_DocumentTool

    tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())

    def label_name(label):
        attribute = TDataStd_Name()
        if label.FindAttribute(TDataStd_Name.GetID_s(), attribute):
            text = attribute.Get().ToExtString().strip()
            if text and not text.isdigit() and text.lower() not in _GENERIC \
                    and not text.startswith(_PLACEHOLDERS):
                return text
        return None

    def signature(shape):
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, props)
        return props.Mass(), props.CentreOfMass().Coord()

    found = []          # (name, solid) in the document's own order

    def walk(label, inherited, location):
        reference = TDF_Label()
        if tool.IsReference_s(label) and tool.GetReferredShape_s(label, reference):
            return walk(reference, inherited or label_name(label), location * tool.GetLocation_s(label))
        base = inherited or label_name(label)
        if tool.IsAssembly_s(label):
            parts = TDF_LabelSequence()
            tool.GetComponents_s(label, parts)
            for i in range(1, parts.Length() + 1):
                walk(parts.Value(i), None, location)
            return
        shape = tool.GetShape_s(label).Moved(location)
        explorer = TopExp_Explorer(shape, TopAbs_SOLID)
        while explorer.More():
            solid, sub = explorer.Current(), TDF_Label()
            own = label_name(sub) if tool.FindSubShape(label, solid.Located(TopLoc_Location()), sub) else None
            found.append((own or base, solid))
            explorer.Next()

    roots = TDF_LabelSequence()
    tool.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i), None, TopLoc_Location())
    if len(found) != len(shapes):
        return [None] * len(shapes)

    keys = [signature(solid) for _, solid in found]
    result, taken = [], set()
    for shape in shapes:
        volume, centre = signature(shape)
        for j, (v, c) in enumerate(keys):
            if j not in taken and abs(v - volume) <= 1e-6 * max(abs(volume), 1.) + 1e-9 \
                    and max(abs(a - b) for a, b in zip(c, centre)) <= 1e-5 * max(1., max(map(abs, centre))):
                taken.add(j)
                result.append(found[j][0])
                break
        else:
            result.append(None)
    return result
