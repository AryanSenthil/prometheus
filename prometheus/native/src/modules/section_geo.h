// Faces of any body, as the browser window finds them (prometheus/window/pm-mesh.js buildMesh and app.js faceAt):
// which triangles make the face a triangle belongs to, whether it is flat, and the plane that lies on it at a point.
// A mold piece or lump is only triangles, so its faces are the smooth patches of its mesh; the part, when the STEP
// file was read, has its real faces.
#pragma once
#include "common.h"

#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>

struct MeshData;

struct SectionGeo {
    size_t nT = 0;
    std::vector<float> tri;                // 9 floats a triangle, in the body's own place (before its travel)
    std::vector<float> tn;                 // each triangle's normal (needles take a neighbour's)
    std::vector<float> ta;                 // each triangle's area
    std::vector<int> faceOf;               // triangle -> face
    std::vector<std::vector<int>> faces;   // face -> its triangles
    std::vector<char> flatOf;              // triangle sits in a flat patch (meshes only)
    std::vector<int> cv, vStart, vTri;     // corner -> vertex; vertex -> triangles (meshes only)
    V3 lo{0, 0, 0}, hi{0, 0, 0};
    double diag = 1;
    bool exact = false;                    // the part's real faces: faceOf is the engine's face number
    std::vector<TopoDS_Face> exactFaces;
    double buildMs = 0;
};

// a mesh piece or lump (smooth patches, as the browser), or the part drawn from triangles with the engine's face runs
std::shared_ptr<SectionGeo> geoFromMesh(const MeshData& m, const std::vector<std::array<int, 2>>* faceRuns);
// the part from the STEP file: its faces' own triangles, face number = the engine's order
std::shared_ptr<SectionGeo> geoFromFaces(const std::vector<TopoDS_Face>& faces);

struct FaceFound {
    std::vector<int> tris;                 // the face's triangles to light
    bool flat = true;
    V3 n{0, 0, 1};                         // the plane's normal there (out of the material)
    double share = 1;                      // meshes: how much of the patch lies in the clicked triangle's plane
};
// the face at a triangle (or, for the part's real faces, a face number) and a point on it, in the body's own place
FaceFound faceAt(const SectionGeo& g, int tri, int face, const V3& local);

struct Nearest { int tri = -1; V3 point{0, 0, 0}; double mm = 0; };
Nearest nearestOnGeo(const SectionGeo& g, const V3& q);
