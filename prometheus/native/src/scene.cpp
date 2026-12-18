#include "common.h"
#include "scene.h"
#include "app.h"
#include "bridge.h"
#include "mesh_prs.h"
#include "timeline.h"
#include "viewer.h"

#include <AIS_Shape.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRep_Tool.hxx>
#include <GeomAPI_ProjectPointOnSurf.hxx>
#include <Geom_Surface.hxx>
#include <Poly_Triangulation.hxx>
#include <Prs3d_LineAspect.hxx>
#include <SelectMgr_SortCriterion.hxx>
#include <StdSelect_BRepOwner.hxx>
#include <StdSelect_ViewerSelector3d.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <gp_Trsf.hxx>

// The approved colours (prometheus/window/app.js and the owner's choices): cavity blue, core teal, sliders on a
// purple-to-pink gradient, lifters indigo, ejectors slate; red only for caught steel.
const char* roleHex(const std::string& role, int slot) {
    static const char* slider[] = {"#8b46e6", "#e07ad6", "#5b2fb8", "#efb0ea", "#b45ae0"};
    static const char* lifter[] = {"#4f5bd5", "#aab4f5", "#2f3a9e", "#6c7cf0", "#7f86c9"};
    static const char* ejector[] = {"#5f7489", "#a9b8c8", "#33404f", "#8496ad", "#6d6a8f"};
    if (role == "part") return "#e2d9c8";
    if (role == "cavity") return "#3d7be0";
    if (role == "core") return "#14a394";
    if (role == "caught") return "#e5483f";
    if (role == "caught-no-way") return "#7c1d18";
    int s = ((slot % 5) + 5) % 5;
    if (role == "lifter") return lifter[s];
    if (role == "ejector") return ejector[s];
    return slider[s];
}

static const char* EDGE_HEX = "#1d222b";

void Scene::makeObjects(Part& p, int index) {
    Quantity_Color edge = hexColour(EDGE_HEX);
    if (!p.shape.IsNull()) {
        occ::handle<AIS_Shape> s = new AIS_Shape(p.shape);
        s->SetDisplayMode(AIS_Shaded);
        s->SetMaterial(plainMaterial());
        s->SetColor(hexColour(roleHex("part", 0)));
        s->Attributes()->SetFaceBoundaryDraw(true);
        s->Attributes()->SetFaceBoundaryAspect(new Prs3d_LineAspect(edge, Aspect_TOL_SOLID, 1.25));
        s->Attributes()->SetAutoTriangulation(false);      // meshed on the bridge thread already
        p.prs = s;
    } else if (p.body) {
        p.prs = new MeshPrs(p.body, hexColour(roleHex("part", 0)), edge);
    }
    if (!p.prs.IsNull()) refs_[p.prs.get()] = BodyRef{index, 0, 0};
    for (size_t i = 0; i < p.pieces.size(); ++i) {
        Piece& q = p.pieces[i];
        q.colour = hexColour(roleHex(q.role, q.slot));
        if (!q.mesh) continue;
        q.prs = new MeshPrs(q.mesh, q.colour, edge);
        refs_[q.prs.get()] = BodyRef{index, 1, (int)i};
    }
    for (size_t i = 0; i < p.caught.size(); ++i) {
        Lump& l = p.caught[i];
        if (!l.mesh) continue;
        l.prs = new MeshPrs(l.mesh, hexColour(roleHex(l.noWay() ? "caught-no-way" : "caught", 0)), edge);
        refs_[l.prs.get()] = BodyRef{index, 2, (int)i};
    }
}

void Scene::install(std::unique_ptr<Result> r) {
    State& S = app_.state;
    auto& ctx = app_.viewer->ctx;
    for (auto& p : S.parts) {
        if (!p.prs.IsNull()) ctx->Remove(p.prs, false);
        for (auto& q : p.pieces) if (!q.prs.IsNull()) ctx->Remove(q.prs, false);
        for (auto& l : p.caught) if (!l.prs.IsNull()) ctx->Remove(l.prs, false);
    }
    refs_.clear();
    bool first = !S.shown;
    std::string oldPart = S.part() ? S.part()->name : std::string();
    bool sameFile = r->session == S.session;
    if (!sameFile) { S.hidden.clear(); S.marks.clear(); S.highlighted.clear(); }
    S.version = r->version;
    S.session = r->session;
    S.said = r->said;
    S.stepFile = r->stepFile;
    S.parts = std::move(r->parts);
    S.cur = 0;
    std::string want = !r->current.empty() ? r->current : oldPart;
    for (size_t i = 0; i < S.parts.size(); ++i) if (S.parts[i].name == want) S.cur = (int)i;
    for (size_t i = 0; i < S.parts.size(); ++i) makeObjects(S.parts[i], (int)i);
    if (!S.highlighted.empty() && !byName(S.highlighted).ok()) S.highlighted.clear();
    refresh();
    place();
    Part* p = S.part();
    if (p && (first || p->name != oldPart)) {
        V3 lo = p->envLo, hi = p->envHi;
        if (S.allParts)                     // every part shown: frame them all
            for (auto& q : S.parts)
                for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], q.envLo[k]); hi[k] = std::max(hi[k], q.envHi[k]); }
        app_.viewer->home(lo, hi);
    }
    S.shown = true;
    S.shownAt = nowSeconds();
    app_.say(!S.said.empty() ? S.said : (p ? describeOpening(*p, S.opening) : "No part is built yet."));
    for (auto& m : app_.modules) m->resultArrived(app_);
    app_.dirty = true;
}

bool Scene::hidden(const Part& p, const std::string& body) const {
    return app_.state.hidden.count(p.name + "/" + body) > 0;
}

void Scene::refresh() {
    State& S = app_.state;
    auto& ctx = app_.viewer->ctx;
    auto show = [&](const occ::handle<AIS_InteractiveObject>& o, bool on, int selMode) {
        if (o.IsNull()) return;
        bool shown = ctx->IsDisplayed(o);
        if (on && !shown) {
            ctx->Display(o, o->IsKind(STANDARD_TYPE(AIS_Shape)) ? (int)AIS_Shaded : 0, selMode, false);
        } else if (!on && shown) {
            ctx->Erase(o, false);
        }
    };
    for (size_t i = 0; i < S.parts.size(); ++i) {
        Part& p = S.parts[i];
        bool visible = S.allParts || (int)i == S.cur;
        show(p.prs, visible, p.prs.IsNull() || !p.prs->IsKind(STANDARD_TYPE(AIS_Shape)) ? 0 : AIS_Shape::SelectionMode(TopAbs_FACE));
        for (auto& q : p.pieces) show(q.prs, visible && !hidden(p, q.name), 0);
        for (auto& l : p.caught) show(l.prs, visible && S.issues && !hidden(p, l.name), 0);
    }
    for (auto& m : app_.modules) m->shown(app_);
    app_.viewer->view->Invalidate();
    app_.dirty = true;
}

void Scene::place() {
    State& S = app_.state;
    auto& ctx = app_.viewer->ctx;
    for (auto& p : S.parts) {
        for (size_t i = 0; i < p.pieces.size(); ++i) {
            Piece& q = p.pieces[i];
            if (q.prs.IsNull()) continue;
            double u = pieceU(p, (int)i, S.opening);
            V3 off = offsetAt(q, u);
            gp_Trsf t;
            t.SetTranslation(gp_Vec(off[0], off[1], off[2]));
            ctx->SetLocation(q.prs, TopLoc_Location(t));
            double see = (1 - solidness(q, u, S.section.on)) * 0.72;
            if (std::fabs(see - q.shownAlpha) > 0.01) {
                q.shownAlpha = see;
                occ::down_cast<MeshPrs>(q.prs)->setSeeThrough(see);
            }
        }
    }
    for (auto& m : app_.modules) m->shown(app_);
    app_.viewer->view->Invalidate();
    app_.dirty = true;
}

BodyRef Scene::find(const occ::handle<AIS_InteractiveObject>& o) const {
    auto it = refs_.find(o.get());
    return it == refs_.end() ? BodyRef{} : it->second;
}

std::string Scene::name(const BodyRef& b) const {
    const State& S = app_.state;
    if (!b.ok() || b.part >= (int)S.parts.size()) return {};
    const Part& p = S.parts[b.part];
    if (b.kind == 0) return p.name;
    if (b.kind == 1) return p.pieces[b.index].name;
    return p.caught[b.index].name;
}

occ::handle<AIS_InteractiveObject> Scene::prs(const BodyRef& b) const {
    const State& S = app_.state;
    if (!b.ok() || b.part >= (int)S.parts.size()) return nullptr;
    const Part& p = S.parts[b.part];
    if (b.kind == 0) return p.prs;
    if (b.kind == 1) return p.pieces[b.index].prs;
    return p.caught[b.index].prs;
}

BodyRef Scene::byName(const std::string& n) const {
    const State& S = app_.state;
    if (S.cur < 0 || S.cur >= (int)S.parts.size()) return {};
    const Part& p = S.parts[S.cur];
    for (size_t i = 0; i < p.pieces.size(); ++i) if (p.pieces[i].name == n) return BodyRef{S.cur, 1, (int)i};
    for (size_t i = 0; i < p.caught.size(); ++i) if (p.caught[i].name == n) return BodyRef{S.cur, 2, (int)i};
    return {};
}

void Scene::highlight(const std::string& n) {
    auto& ctx = app_.viewer->ctx;
    ctx->ClearSelected(false);
    app_.state.highlighted.clear();
    BodyRef b = byName(n);
    auto o = prs(b);
    if (!n.empty() && !o.IsNull() && ctx->IsDisplayed(o)) {
        ctx->AddOrRemoveSelected(o, false);
        app_.state.highlighted = n;
    }
    app_.dirty = true;
}

size_t Scene::triangles() const {
    size_t n = 0;
    auto& ctx = app_.viewer->ctx;
    for (auto& p : app_.state.parts) {
        if (!p.prs.IsNull() && ctx->IsDisplayed(p.prs)) {
            for (TopExp_Explorer ex(p.shape, TopAbs_FACE); ex.More(); ex.Next()) {
                TopLoc_Location loc;
                auto t = BRep_Tool::Triangulation(TopoDS::Face(ex.Current()), loc);
                if (!t.IsNull()) n += t->NbTriangles();
            }
            if (p.shape.IsNull() && p.body) n += p.body->nT;
        }
        for (auto& q : p.pieces) if (!q.prs.IsNull() && ctx->IsDisplayed(q.prs) && q.mesh) n += q.mesh->nT;
        for (auto& l : p.caught) if (!l.prs.IsNull() && ctx->IsDisplayed(l.prs) && l.mesh) n += l.mesh->nT;
    }
    return n;
}

// the outward normal of an exact face at a point on it
static bool faceNormal(const TopoDS_Face& f, const gp_Pnt& at, V3& n) {
    occ::handle<Geom_Surface> s = BRep_Tool::Surface(f);
    if (s.IsNull()) return false;
    GeomAPI_ProjectPointOnSurf proj(at, s);
    if (!proj.NbPoints()) return false;
    double u, v;
    proj.LowerDistanceParameters(u, v);
    gp_Pnt p;
    gp_Vec du, dv;
    s->D1(u, v, p, du, dv);
    gp_Vec nn = du.Crossed(dv);
    if (nn.Magnitude() < 1e-12) return false;
    nn.Normalize();
    if (f.Orientation() == TopAbs_REVERSED) nn.Reverse();
    n = {nn.X(), nn.Y(), nn.Z()};
    return true;
}

// what a click on a lump says: caught steel, or a draft lump the exact engine has not checked
std::string draftWords(const Lump& c) {
    if (!c.draft) return c.name + " is caught" + (c.note.empty() ? "." : ": " + c.note);
    std::string what = !c.feature.empty() ? c.feature : c.label;
    std::string t = "Draft " + std::to_string(c.number) + (what.empty() ? std::string() : " (" + what + ")") +
                    " is caught steel in the quick draft, not proved";
    if (!c.action.empty()) t += "; it proposes a " + c.action;
    return t + ".";
}

json Scene::click(int x, int y, bool keep) {
    State& S = app_.state;
    auto& ctx = app_.viewer->ctx;
    auto& view = app_.viewer->view;
    ctx->MoveTo(x, y, view, false);
    auto sel = ctx->MainSelector();
    if (!ctx->HasDetected() || sel->NbPicked() < 1) {
        if (!S.highlighted.empty()) highlight("");
        return nullptr;
    }
    // as the browser window does: a click goes through see-through steel to the part or a caught lump; solid steel
    // stops it; if only see-through steel is under the cursor, that is what is clicked
    int chosen = 0, firstPiece = 0, firstAny = 0;
    BodyRef b;
    for (int rank = 1; rank <= sel->NbPicked() && !chosen; ++rank) {
        occ::handle<AIS_InteractiveObject> o = occ::down_cast<AIS_InteractiveObject>(sel->Picked(rank)->Selectable());
        BodyRef r = find(o);
        if (!r.ok()) continue;
        if (!firstAny) firstAny = rank;
        if (r.kind == 1 && !firstPiece) firstPiece = rank;
        bool solidPiece = r.kind == 1 && S.parts[r.part].pieces[r.index].shownAlpha <= 0.36;
        if (r.kind != 1 || solidPiece) chosen = rank;
    }
    if (!chosen) chosen = firstPiece ? firstPiece : firstAny;
    if (!chosen) return nullptr;                 // only things a module drew (a handle): not a body
    occ::handle<SelectMgr_EntityOwner> owner = sel->Picked(chosen);
    occ::handle<AIS_InteractiveObject> obj = occ::down_cast<AIS_InteractiveObject>(owner->Selectable());
    b = find(obj);
    if (b.part != S.cur) { app_.setPart(b.part, true); return nullptr; }    // another part: it becomes current
    Part& p = S.parts[b.part];
    gp_Pnt shown;
    V3 normal{0, 0, 0};
    occ::handle<Select3D_SensitiveEntity> entity;
    {
        const SelectMgr_SortCriterion& pd = sel->PickedData(chosen);
        shown = pd.Point;
        normal = {pd.Normal.x(), pd.Normal.y(), pd.Normal.z()};
        entity = sel->PickedEntity(chosen);
    }
    V3 off{0, 0, 0};
    if (b.kind == 1) off = offsetAt(p.pieces[b.index], pieceU(p, b.index, S.opening));
    V3 point{shown.X() - off[0], shown.Y() - off[1], shown.Z() - off[2]};
    int face = -1, tri = -1;
    occ::handle<StdSelect_BRepOwner> bo = occ::down_cast<StdSelect_BRepOwner>(owner);
    if (b.kind == 0 && !bo.IsNull() && bo->HasShape()) {
        const TopoDS_Shape& f = bo->Shape();
        for (size_t i = 0; i < p.faces.size(); ++i) if (p.faces[i].IsSame(f)) { face = (int)i; break; }
        if (face >= 0) {
            V3 n;
            if (faceNormal(p.faces[face], gp_Pnt(point[0], point[1], point[2]), n)) normal = n;
            if (face < (int)p.faceRuns.size()) tri = p.faceRuns[face][0];
        }
    } else {
        tri = MeshPrs::pickedTriangle(entity);
        auto mp = occ::down_cast<MeshPrs>(obj);
        if (tri >= 0 && !mp.IsNull() && (size_t)tri < mp->mesh()->nT) {
            const float* t = &mp->mesh()->tri[(size_t)tri * 9];
            V3 a{t[0], t[1], t[2]}, bb{t[3], t[4], t[5]}, c{t[6], t[7], t[8]};
            normal = unit3(cross3(sub3(bb, a), sub3(c, a)));
        }
        if (b.kind == 0)                    // the part drawn from its triangles: the engine's runs give the face
            for (size_t i = 0; i < p.faceRuns.size(); ++i)
                if (tri >= p.faceRuns[i][0] && tri < p.faceRuns[i][0] + p.faceRuns[i][1]) { face = (int)i; break; }
    }
    normal = unit3(normal);
    std::string kind = b.kind == 0 ? "part" : b.kind == 1 ? "piece" : "caught";
    json rec{{"seq", ++S.clickSeq}, {"part", p.name}, {"kind", kind}, {"name", name(b)}, {"point", round3(point, 4)},
             {"normal", round3(normal, 5)}, {"face", face >= 0 ? json(face) : json(nullptr)}, {"tri", tri}, {"onCut", false},
             {"opening", S.opening}};
    if (b.kind == 2 && p.caught[b.index].draft) {          // a lump of the quick draft: its balloon number and name
        rec["draft"] = true;
        rec["n"] = p.caught[b.index].number;
        rec["draft_name"] = p.caught[b.index].label;
    }
    if (b.kind == 0) {
        // a click on the part marks the face (Shift or Ctrl adds); a click on a marked face takes the mark off
        bool had = false;
        for (auto& m : S.marks) if (m.part == p.name && m.face == face) had = true;
        if (!keep) { S.marks.clear(); ctx->ClearSelected(false); }
        if (had) {
            S.marks.erase(std::remove_if(S.marks.begin(), S.marks.end(), [&](const Mark& m) { return m.part == p.name && m.face == face; }), S.marks.end());
            if (keep) ctx->AddOrRemoveSelected(owner, false);
        } else {
            S.marks.push_back(Mark{p.name, face, tri, point, normal});
            ctx->AddOrRemoveSelected(owner, false);
        }
        S.highlighted.clear();
        app_.say(had ? "Mark taken off " + p.name + "." : "Face marked on " + p.name + ", facing " + dirText(normal) + ".");
    } else {
        std::string n = name(b);
        highlight(S.highlighted == n ? std::string() : n);
        if (!S.highlighted.empty()) {
            if (b.kind == 2) app_.say(draftWords(p.caught[b.index]));
            else app_.say(n + " goes " + movesText(p.pieces[b.index]) + ".");
        }
    }
    S.lastClick = rec;
    app_.bridge->post("/bridge/click", rec);
    app_.dirty = true;
    return rec;
}
