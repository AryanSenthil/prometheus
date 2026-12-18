#include "common.h"
#include "mesh_prs.h"

#include <Graphic3d_ArrayOfSegments.hxx>
#include <Graphic3d_ArrayOfTriangles.hxx>
#include <Graphic3d_AspectFillArea3d.hxx>
#include <Graphic3d_AspectLine3d.hxx>
#include <Graphic3d_Group.hxx>
#include <Prs3d_LineAspect.hxx>
#include <Prs3d_Presentation.hxx>
#include <Prs3d_ShadingAspect.hxx>
#include <Select3D_SensitiveTriangulation.hxx>
#include <SelectMgr_EntityOwner.hxx>
#include <SelectMgr_Selection.hxx>

#include <unordered_map>

Quantity_Color hexColour(const char* hex) {
    unsigned r = 0, g = 0, b = 0;
    sscanf(hex + (hex[0] == '#'), "%02x%02x%02x", &r, &g, &b);
    return Quantity_Color(r / 255.0, g / 255.0, b / 255.0, Quantity_TOC_sRGB);
}

// The browser window's surface: the colour itself under the light (no material darkening it), a faint highlight.
// The light's own numbers are in Viewer::init.
Graphic3d_MaterialAspect plainMaterial() {
    Graphic3d_MaterialAspect m(Graphic3d_NameOfMaterial_UserDefined);
    m.SetMaterialType(Graphic3d_MATERIAL_ASPECT);       // the colour comes from the aspect, these are weights
    m.SetAmbientColor(Quantity_Color(1, 1, 1, Quantity_TOC_RGB));
    m.SetDiffuseColor(Quantity_Color(1, 1, 1, Quantity_TOC_RGB));
    m.SetSpecularColor(Quantity_Color(0.08, 0.08, 0.08, Quantity_TOC_RGB));
    m.SetEmissiveColor(Quantity_Color(0, 0, 0, Quantity_TOC_RGB));
    m.SetShininess(40.0f / 128.0f);
    return m;
}

MeshPrs::MeshPrs(std::shared_ptr<MeshData> mesh, const Quantity_Color& colour, const Quantity_Color& edge)
    : mesh_(std::move(mesh)), edge_(edge), colour_(colour) {
    Graphic3d_MaterialAspect mat = plainMaterial();
    mat.SetColor(colour);
    myDrawer->SetShadingAspect(new Prs3d_ShadingAspect());
    myDrawer->ShadingAspect()->SetMaterial(mat);
    myDrawer->ShadingAspect()->SetColor(colour);
    myDrawer->ShadingAspect()->Aspect()->SetInteriorStyle(Aspect_IS_SOLID);
    myDrawer->SetLineAspect(new Prs3d_LineAspect(edge_, Aspect_TOL_SOLID, 1.25));
    myDrawer->SetColor(colour);
    SetDisplayMode(0);
}

void MeshPrs::setColour(const Quantity_Color& c) {
    colour_ = c;
    myDrawer->ShadingAspect()->SetColor(c);
    myDrawer->SetColor(c);
    SynchronizeAspects();
}

void MeshPrs::setSeeThrough(double t) {
    myDrawer->ShadingAspect()->SetTransparency(t);
    myDrawer->SetTransparency((float)t);
    // see-through steel keeps its own colour in its edges, as the browser window draws glass (pm-gl.js: the
    // piece's colour at 0.55), so a closed cavity still reads as blue and a core as teal; solid steel has ink edges
    Quantity_Color e = edge_;
    if (t > 0.01) {
        NCollection_Vec3<float> ink = (NCollection_Vec3<float>)edge_.Rgb(), own = (NCollection_Vec3<float>)colour_.Rgb() * 0.55f;
        float k = (float)std::min(1.0, t / 0.5);
        NCollection_Vec3<float> m = ink * (1 - k) + own * k;
        e = Quantity_Color(m.r(), m.g(), m.b(), Quantity_TOC_RGB);
    }
    // only the near side of see-through steel is drawn: its far side, lit from behind, greyed the colour
    myDrawer->ShadingAspect()->Aspect()->SetFaceCulling(t > 0.01 ? Graphic3d_TypeOfBackfacingModel_BackCulled
                                                                 : Graphic3d_TypeOfBackfacingModel_Auto);
    myDrawer->LineAspect()->SetColor(e);
    SynchronizeAspects();
}

namespace {
struct Key {
    float x, y, z;
    bool operator==(const Key& o) const { return x == o.x && y == o.y && z == o.z; }
};
struct KeyHash {
    size_t operator()(const Key& k) const {
        uint32_t a, b, c;
        memcpy(&a, &k.x, 4); memcpy(&b, &k.y, 4); memcpy(&c, &k.z, 4);
        return ((size_t)a * 73856093u) ^ ((size_t)b * 19349663u) ^ ((size_t)c * 83492791u);
    }
};
}

void MeshPrs::Compute(const occ::handle<PrsMgr_PresentationManager>&, const occ::handle<Prs3d_Presentation>& prs, const int mode) {
    if (mode != 0 || !mesh_ || !mesh_->nT) return;
    const auto& T = mesh_->tri;
    const size_t nT = mesh_->nT;
    // weld corners that share a position, so normals can be smoothed across curved faces but not across creases
    std::unordered_map<Key, int, KeyHash> ids;
    std::vector<int> vid(nT * 3);
    for (size_t c = 0; c < nT * 3; ++c) {
        Key k{T[c * 3], T[c * 3 + 1], T[c * 3 + 2]};
        auto it = ids.emplace(k, (int)ids.size()).first;
        vid[c] = it->second;
    }
    std::vector<NCollection_Vec3<float>> fn(nT);
    std::vector<float> area(nT);
    for (size_t t = 0; t < nT; ++t) {
        NCollection_Vec3<float> a(T[t * 9], T[t * 9 + 1], T[t * 9 + 2]), b(T[t * 9 + 3], T[t * 9 + 4], T[t * 9 + 5]),
            c(T[t * 9 + 6], T[t * 9 + 7], T[t * 9 + 8]);
        NCollection_Vec3<float> n = NCollection_Vec3<float>::Cross(b - a, c - a);
        float l = n.Modulus();
        area[t] = l;
        fn[t] = l > 1e-20f ? n / l : NCollection_Vec3<float>(0, 0, 1);
    }
    std::vector<std::vector<int>> around(ids.size());
    for (size_t c = 0; c < nT * 3; ++c) around[vid[c]].push_back((int)(c / 3));
    const float crease = std::cos(32.0f * 3.14159265f / 180.0f);

    occ::handle<Graphic3d_ArrayOfTriangles> tris = new Graphic3d_ArrayOfTriangles((int)(nT * 3), 0, Graphic3d_ArrayFlags_VertexNormal);
    for (size_t t = 0; t < nT; ++t) {
        for (int k = 0; k < 3; ++k) {
            size_t c = t * 3 + k;
            NCollection_Vec3<float> n(0, 0, 0);
            for (int u : around[vid[c]]) if (fn[u].Dot(fn[t]) > crease) n += fn[u] * area[u];
            float l = n.Modulus();
            n = l > 1e-20f ? n / l : fn[t];
            tris->AddVertex(gp_Pnt(T[c * 3], T[c * 3 + 1], T[c * 3 + 2]), gp_Dir(n.x(), n.y(), n.z()));
        }
    }
    occ::handle<Graphic3d_Group> g = prs->NewGroup();
    g->SetClosed(true);                     // a closed volume: a capped section fills it
    g->SetGroupPrimitivesAspect(myDrawer->ShadingAspect()->Aspect());
    g->AddPrimitiveArray(tris);

    // feature edges: open edges and edges where the faces meet at more than the crease angle
    std::unordered_map<uint64_t, std::array<int, 2>> edges;
    for (size_t t = 0; t < nT; ++t)
        for (int k = 0; k < 3; ++k) {
            int a = vid[t * 3 + k], b = vid[t * 3 + (k + 1) % 3];
            uint64_t key = a < b ? ((uint64_t)a << 32) | (uint32_t)b : ((uint64_t)b << 32) | (uint32_t)a;
            auto it = edges.find(key);
            if (it == edges.end()) edges.emplace(key, std::array<int, 2>{(int)t, -1});
            else if (it->second[1] < 0) it->second[1] = (int)t;
        }
    std::vector<std::pair<int, int>> lines;
    std::vector<size_t> corner(ids.size());
    for (size_t c = 0; c < nT * 3; ++c) corner[vid[c]] = c;
    for (auto& [key, ts] : edges) {
        if (ts[1] >= 0 && fn[ts[0]].Dot(fn[ts[1]]) > crease) continue;
        lines.emplace_back((int)(key >> 32), (int)(key & 0xffffffffu));
    }
    if (!lines.empty()) {
        occ::handle<Graphic3d_ArrayOfSegments> seg = new Graphic3d_ArrayOfSegments((int)lines.size() * 2);
        for (auto& [a, b] : lines) {
            size_t ca = corner[a], cb = corner[b];
            seg->AddVertex(T[ca * 3], T[ca * 3 + 1], T[ca * 3 + 2]);
            seg->AddVertex(T[cb * 3], T[cb * 3 + 1], T[cb * 3 + 2]);
        }
        occ::handle<Graphic3d_Group> lg = prs->NewGroup();
        lg->SetGroupPrimitivesAspect(myDrawer->LineAspect()->Aspect());
        lg->AddPrimitiveArray(seg);
    }
}

void MeshPrs::ComputeSelection(const occ::handle<SelectMgr_Selection>& sel, const int mode) {
    if (mode != 0 || !mesh_ || !mesh_->nT) return;
    if (picking_.IsNull()) {
        const size_t nT = mesh_->nT;
        picking_ = new Poly_Triangulation((int)(nT * 3), (int)nT, false);
        const auto& T = mesh_->tri;
        for (size_t c = 0; c < nT * 3; ++c) picking_->SetNode((int)c + 1, gp_Pnt(T[c * 3], T[c * 3 + 1], T[c * 3 + 2]));
        for (size_t t = 0; t < nT; ++t) picking_->SetTriangle((int)t + 1, Poly_Triangle((int)t * 3 + 1, (int)t * 3 + 2, (int)t * 3 + 3));
    }
    occ::handle<SelectMgr_EntityOwner> owner = new SelectMgr_EntityOwner(this, 5);
    occ::handle<Select3D_SensitiveTriangulation> s = new Select3D_SensitiveTriangulation(owner, picking_, TopLoc_Location(), true);
    sel->Add(s);
}

int MeshPrs::pickedTriangle(const occ::handle<Select3D_SensitiveEntity>& e) {
    occ::handle<Select3D_SensitiveTriangulation> s = occ::down_cast<Select3D_SensitiveTriangulation>(e);
    if (s.IsNull()) return -1;
    Poly_Triangle tri;
    if (!s->LastDetectedTriangle(tri)) return -1;
    int a, b, c;
    tri.Get(a, b, c);
    return (a - 1) / 3;
}
