// MODULE: section (job B). Section by clicking a face on any body, ported from the browser window
// (prometheus/window/app.js "section cut, from any angle", its handle, its chips and its words):
//  - Choosing: the Section button or S waits for a face; moving over the model lights the face under the cursor on any
//    shown body (the part's real face from the STEP file; on a mesh, the smooth or flat patch round the triangle).
//  - The cut: a click lays it on that face through the clicked point, looking into the material. It is one
//    Graphic3d_ClipPlane per shown body with capping on, so each cut face is filled in its own body's colour (a shade
//    lighter, as fresh-cut steel), plus a dark outline where the plane meets each body.
//  - The handle on the model: an arrow pushes the cut one to one with the cursor, a ring turns it; the cut bar has
//    the chips (Face, X, Y, Z, Pull, Across, View), the distance box and flip. Double-click another face moves the cut
//    there; Esc or Section again leaves. Some of the part always stays (the browser's Part C rule), said in words.
//  - The agent's door: the view tool's section arguments, answered with the browser's fields and words.
// Nothing here moves the camera or the timeline.
#include "common.h"
#include "app.h"
#include "capture.h"
#include "mesh_prs.h"
#include "module.h"
#include "scene.h"
#include "section.h"
#include "section_geo.h"
#include "timeline.h"
#include "viewer.h"

#include <AIS_InteractiveContext.hxx>
#include <AIS_Shape.hxx>
#include <Graphic3d_ArrayOfSegments.hxx>
#include <Graphic3d_AspectFillArea3d.hxx>
#include <Graphic3d_AspectLine3d.hxx>
#include <NCollection_List.hxx>
#include <Graphic3d_Camera.hxx>
#include <Graphic3d_ClipPlane.hxx>
#include <Graphic3d_Group.hxx>
#include <Graphic3d_Texture2D.hxx>
#include <Image_PixMap.hxx>
#include <Prs3d_Presentation.hxx>
#include <Prs3d_ShadingAspect.hxx>
#include <SelectMgr_EntityOwner.hxx>
#include <SelectMgr_SortCriterion.hxx>
#include <StdSelect_BRepOwner.hxx>
#include <StdSelect_ViewerSelector3d.hxx>
#include <gp_Pln.hxx>
#include <imgui.h>
#include <imgui_internal.h>

#include <algorithm>
#include <chrono>
#include <future>
#include <fstream>

namespace {

const double PI = 3.14159265358979;
// ImGui's font size is the line's height; a CSS font size is the em, about 1/1.33 of Segoe UI's line
const float EM = 1.33f;

std::string fmt(double x) {                           // app.js fmt: one decimal, no ".0", never "-0"
    if (std::fabs(x) < 0.005) x = 0;
    char b[32];
    snprintf(b, sizeof b, "%.1f", x);
    std::string s(b);
    if (s.size() > 2 && s.substr(s.size() - 2) == ".0") s.resize(s.size() - 2);
    if (s == "-0") s = "0";
    return s;
}
std::string signedMm(double x) { return std::string(x > 0.005 ? "+" : x < -0.005 ? "\xE2\x88\x92" : "") + fmt(std::fabs(x)); }
double r3(double x, double k) { return std::round(x * k) / k; }
std::string cap1(std::string s) { if (!s.empty()) s[0] = (char)toupper((unsigned char)s[0]); return s; }

V3 rotateV(const V3& v, const V3& ax, double ang) {   // Rodrigues: v turned by ang about the unit axis ax
    double c = std::cos(ang), s = std::sin(ang), k = dot3(ax, v);
    V3 x = cross3(ax, v);
    return unit3({v[0] * c + x[0] * s + ax[0] * k * (1 - c), v[1] * c + x[1] * s + ax[1] * k * (1 - c), v[2] * c + x[2] * s + ax[2] * k * (1 - c)});
}
V3 neg3(const V3& a) { return {-a[0], -a[1], -a[2]}; }
V3 scale3(const V3& a, double k) { return {a[0] * k, a[1] * k, a[2] * k}; }
V3 jv(const json& a) { return {a[0].get<double>(), a[1].get<double>(), a[2].get<double>()}; }
bool isVec(const json& a) { return a.is_array() && a.size() == 3 && a[0].is_number() && a[1].is_number() && a[2].is_number(); }

ImU32 rgba(int r, int g, int b, double a) { return IM_COL32(r, g, b, (int)std::lround(clampd(a, 0, 1) * 255)); }
const ImU32 ACCENT = IM_COL32(0x2f, 0x6b, 0xff, 255), ACCENT_DARK = IM_COL32(0x1f, 0x4f, 0xd1, 255);
const ImU32 TEXT = IM_COL32(0x1f, 0x29, 0x33, 255), DIM = IM_COL32(0x5d, 0x69, 0x75, 255);

// ---------------------------------------------------------------- the dark outline where the plane meets each body
class CutLines : public AIS_InteractiveObject {
    DEFINE_STANDARD_RTTI_INLINE(CutLines, AIS_InteractiveObject)
public:
    std::vector<float> segs;               // 6 floats a segment, world mm
    bool AcceptDisplayMode(const int mode) const override { return mode == 0; }
private:
    void Compute(const occ::handle<PrsMgr_PresentationManager>&, const occ::handle<Prs3d_Presentation>& prs, const int mode) override {
        if (mode != 0 || segs.size() < 6) return;
        occ::handle<Graphic3d_ArrayOfSegments> a = new Graphic3d_ArrayOfSegments((int)(segs.size() / 3));
        for (size_t i = 0; i + 2 < segs.size(); i += 3) a->AddVertex(segs[i], segs[i + 1], segs[i + 2]);
        occ::handle<Graphic3d_Group> g = prs->NewGroup();
        g->SetGroupPrimitivesAspect(new Graphic3d_AspectLine3d(hexColour("#1d222b"), Aspect_TOL_SOLID, 1.6));
        g->AddPrimitiveArray(a);
    }
    void ComputeSelection(const occ::handle<SelectMgr_Selection>&, const int) override {}
};

struct Hit {
    BodyRef b;
    V3 world{0, 0, 0}, local{0, 0, 0};
    int tri = -1, face = -1;
};

struct FaceInfo {
    std::string name, role;
    bool flat = true;
    V3 point{0, 0, 0}, normal{0, 0, 0};
    double moved = 0;
};

// The cut, as the browser's S.cut. n points at the side taken away; offset is mm along n from the middle of the part.
struct Cut {
    bool on = false, picking = false, picked = false, steer = false;
    V3 n{1, 0, 0};
    double offset = 0;
    std::string axis;                       // "x", "y", "z", "pull", "across", "view", "face" or "" (a vector)
    bool hasAt = false;
    V3 at{0, 0, 0};                         // where it was laid (the clicked point), kept on the plane as it moves
    bool hasBase = false;
    V3 basePt{0, 0, 0}, baseN{0, 0, 0};     // where and how it was laid: depth and turn count from here
    bool hasFace = false;
    FaceInfo face;
    double stop = 0;                        // how short the last move stopped (the Part C rule), mm
};

const char* CUT_NAMES[][2] = {{"x", "X"}, {"y", "Y"}, {"z", "Z"}, {"pull", "along the pull"}, {"across", "across the pull"},
                              {"view", "as you look"}, {"face", "parallel to the face"}};

SectionRects g_rects;                       // where this frame put the button and the bar (sectionRects)

class Section : public Module {
public:
    const char* name() const override { return "section"; }

    // another frame is wanted. Set from inside a frame (the panels, a click), App::frame would overwrite the dirty
    // flag at its end, so the window is also asked to paint (WM_PAINT sets it again).
    static void again(App& app) { app.dirty = true; InvalidateRect(app.hwnd, nullptr, FALSE); }

    // ============================================================ hooks
    void setup(App& app) override {
        app_ = &app;
        lines_ = new CutLines();
        if (!app.opt.sectionTest.empty()) loadTest(app.opt.sectionTest);
        // the window's messages pass here first (a subclass, so no core file changes): the crosshair while a face is
        // being chosen, and during --section-test only the test's own mouse messages
        self_ = this;
        prevProc_ = (WNDPROC)SetWindowLongPtrW(app.hwnd, GWLP_WNDPROC, (LONG_PTR)&Section::windowProc);
    }
    ~Section() override { if (self_ == this) self_ = nullptr; }

    // Marks the mouse messages --section-test posts (a bit no mouse message uses; taken off before anything reads it).
    static const WPARAM TEST_MARK = 0x2000;
    static inline Section* self_ = nullptr;
    static inline WNDPROC prevProc_ = nullptr;

    static LRESULT CALLBACK windowProc(HWND h, UINT m, WPARAM w, LPARAM l) {
        Section* s = self_;
        if (s) {
            bool mouse = (m >= WM_MOUSEFIRST && m <= WM_MOUSELAST) || m == WM_MOUSELEAVE || m == WM_MOUSEHOVER;
            if (mouse && s->testExclusive()) {
                // The one real cursor is shared with every other window on this desktop (other test runs move it too).
                // While the test runs, mouse input it did not post is not the test's: a move from someone else's
                // cursor while this window holds the mouse would turn the camera or break a click, and a "mouse left"
                // would make the panels forget where the test's cursor is. So only marked messages get through.
                if (m != WM_MOUSEHWHEEL && m != WM_MOUSELEAVE && (w & TEST_MARK)) w &= ~TEST_MARK;    // a wheel step's too
                else { ++s->testDropped_; return 0; }
            }
            // choosing a face: a crosshair over the model, as the browser's canvas shows (not over a panel)
            if (m == WM_SETCURSOR && LOWORD(l) == HTCLIENT && s->cross_) {
                SetCursor(LoadCursorW(nullptr, IDC_CROSS));
                return TRUE;
            }
        }
        return CallWindowProcW(prevProc_, h, m, w, l);
    }
    bool cross_ = false;                   // the crosshair is shown (choosing, over the model)
    bool testExclusive() const { return testOn_ && !testDone_ && testExclusive_; }

    void resultArrived(App& app) override {
        geo_.clear();
        // every body's faces are found on a worker thread now, so the first click on a face (or the first cut's
        // outline) does not stall a frame; whatever is not ready when needed is found on the spot
        {
            struct Job { const void* key; std::shared_ptr<MeshData> mesh; std::vector<TopoDS_Face> faces; std::vector<std::array<int, 2>> runs; bool part; };
            std::vector<Job> jobs;
            for (auto& p : app.state.parts) {
                if (!p.shape.IsNull() && !p.faces.empty()) jobs.push_back(Job{p.shape.TShape().get(), nullptr, p.faces, {}, true});
                else if (p.body) jobs.push_back(Job{p.body.get(), p.body, {}, p.faceRuns, true});
                for (auto& q : p.pieces) if (q.mesh) jobs.push_back(Job{q.mesh.get(), q.mesh, {}, {}, false});
                for (auto& c : p.caught) if (c.mesh) jobs.push_back(Job{c.mesh.get(), c.mesh, {}, {}, false});
            }
            if (pendingGeo_.valid()) retiredGeo_.push_back(std::move(pendingGeo_));     // never wait for an old one here
            for (size_t i = 0; i < retiredGeo_.size();)
                if (retiredGeo_[i].wait_for(std::chrono::seconds(0)) == std::future_status::ready) retiredGeo_.erase(retiredGeo_.begin() + i); else ++i;
            pendingGeo_ = std::async(std::launch::async, [jobs]() {
                std::map<const void*, std::shared_ptr<SectionGeo>> out;
                for (auto& j : jobs) {
                    try {
                        out[j.key] = !j.faces.empty() ? geoFromFaces(j.faces) : geoFromMesh(*j.mesh, j.part ? &j.runs : nullptr);
                    } catch (...) {}
                }
                return out;
            });
        }
        planes_.clear();
        partData_.key.clear();
        lit_ = {};
        if (app.viewer->ctx->IsDisplayed(lines_)) app.viewer->ctx->Remove(lines_, false);
        planesDirty_ = true;
        linesDirty_ = true;
        sync(app);
    }

    void shown(App&) override { planesDirty_ = true; linesDirty_ = true; }

    bool viewKey(App&, const std::string& key, const json& value, std::string& error) override {
        if (key != "section") return false;
        if (!value.is_null() && !value.is_object()) { error = "section is a direction, words, or off."; return true; }
        pending_ = value;
        hasPending_ = true;
        return true;
    }

    void viewDone(App& app, std::string& words, json& refusal) override {
        json note;
        if (hasPending_) {
            hasPending_ = false;
            json a = pending_;
            pending_ = nullptr;
            if (a.is_null()) section(app, json(false));
            else {
                if (a.contains("point") && a["point"].is_null()) a.erase("point");
                if (!a.contains("point") && !a.contains("offset") && a.contains("normal")) a["offset"] = 0;
                json st = section(app, a);
                if (st.contains("error")) { refusal = json{{"error", st["error"]}, {"do", st.value("do", std::string())}}; return; }
                if (st.contains("note")) note = st["note"];
            }
        }
        if (cut_.on) words += " Section on.";
        if (note.is_string()) words += " " + note.get<std::string>();
    }

    void addState(App& app, json& st) override { st["section"] = cutState(app); }

    bool input(App& app, const InputEvent& e) override {
        State& S = app.state;
        double s = app.viewer->dpiScale;
        if (e.kind == InputEvent::Key) {
            if (e.key == 'S' && !e.ctrl && !e.alt) { pressButton(app); return true; }
            if (e.key == VK_ESCAPE && (cut_.on || cut_.picking)) { section(app, json(false)); app.say("Section off."); return false; }
            return false;
        }
        if (e.kind == InputEvent::Wheel) {
            if (e.alt && cut_.on && S.part()) {      // Alt+wheel pushes the cut
                cut_.stop = 0;
                pushCut(app, -clampd(-e.wheel * 100, -240, 240) * 0.0004 * partData(app).envR);
                changed(app);
                return true;
            }
            return false;
        }
        if (drag_.on) {                              // the handle is held: every move is the cut's
            if (e.kind == InputEvent::MouseMove) {
                double dx = e.x - drag_.lx, dy = e.y - drag_.ly;
                if (!drag_.moved && std::hypot(e.x - drag_.x0, e.y - drag_.y0) < 6 * s) return true;
                drag_.moved = true;
                drag_.lx = e.x;
                drag_.ly = e.y;
                cutDrag(app, drag_.mode, dx, dy, e.x - drag_.x0, e.y - drag_.y0);
                return true;
            }
            if (e.kind == InputEvent::MouseUp && e.button == drag_.button) {
                bool moved = drag_.moved;
                drag_ = {};
                ReleaseCapture();
                again(app);
                if (moved) app.say(whereWords(app));
                return true;
            }
            return true;
        }
        if (e.kind == InputEvent::MouseMove) {
            mouse_ = ImVec2((float)e.x, (float)e.y);
            mouseIn_ = true;
            if (app.viewer->dragging) return false;
            std::string h = cut_.on ? cutHit(e.x, e.y) : std::string();
            if (h != hover_) { hover_ = h; again(app); }
            if (cut_.picking) {
                if (!h.empty()) setLit(app, Hit{}, false);
                else {
                    Hit hit;
                    if (pick(app, e.x, e.y, hit)) setLit(app, hit, true); else setLit(app, Hit{}, false);
                }
            }
            return false;
        }
        if (e.kind == InputEvent::MouseDown && e.button == 0 && !e.shift && cut_.on) {
            std::string h = cutHit(e.x, e.y);
            if (h.empty() && e.alt) h = "turn";          // Alt+drag turns the cut anywhere
            if (!h.empty()) {
                drag_ = {};
                drag_.on = true;
                drag_.mode = h;
                drag_.button = 0;
                drag_.x0 = drag_.lx = e.x;
                drag_.y0 = drag_.ly = e.y;
                cutGrab(app);
                SetCapture(app.hwnd);
                setLit(app, Hit{}, false);
                again(app);
                return true;
            }
        }
        return false;
    }

    // focus lost with the handle held: the drag ends where it is, as a let-go would end it (the release goes elsewhere)
    void focusLost(App& app) override {
        if (!drag_.on) return;
        bool moved = drag_.moved;
        drag_ = {};
        if (GetCapture() == app.hwnd) ReleaseCapture();
        again(app);
        if (moved) app.say(whereWords(app));
    }

    bool click(App& app, int x, int y, bool) override {
        double now = nowSeconds(), s = app.viewer->dpiScale;
        if (cut_.picking) { layCutAt(app, x, y); lastUp_.t = -1; return true; }
        if (!cut_.on) return false;
        bool dbl = lastUp_.t > 0 && now - lastUp_.t < 0.42 && std::hypot(x - lastUp_.x, y - lastUp_.y) < 8 * s;
        if (dbl) {
            // a double-click with the cut on: the first click's pick or mark is taken back, and the cut goes there
            State& S = app.state;
            S.marks = lastUp_.marks;
            app.viewer->ctx->ClearSelected(false);
            app.scene->highlight(lastUp_.highlighted);
            lastUp_.t = -1;
            layCutAt(app, x, y);
            return true;
        }
        lastUp_.t = now;
        lastUp_.x = x;
        lastUp_.y = y;
        lastUp_.highlighted = app.state.highlighted;
        lastUp_.marks = app.state.marks;
        return false;
    }

    void draw3d(App& app) override {
        runTest(app);
        double t0 = nowSeconds();
        sync(app);
        frameCost_ = (nowSeconds() - t0) * 1000;
        if (!app.opt.report.empty()) {           // for --report: the cut, and how many --spin frames were drawn with it on
            if (app.spinning) { ++spinFrames_; if (cut_.on) ++spinFramesCut_; }
            app.report["section"] = json{{"cut", cutState(app)}, {"spin_frames", spinFrames_}, {"spin_frames_cut_on", spinFramesCut_}};
        }
    }
    int spinFrames_ = 0, spinFramesCut_ = 0;

    void drawPanels(App& app) override {
        double t0 = nowSeconds();
        drawLit(app);
        drawHandle(app);
        drawBar(app);
        // choosing a face: the crosshair over the model, decided here where the panels know this frame what the
        // mouse is over (Windows asks again on the next move, and windowProc answers with this)
        bool cross = cut_.picking && !ImGui::GetIO().WantCaptureMouse && hover_.empty();
        if (cross != cross_) {
            cross_ = cross;
            // leaving: the pointer the panels want now (ImGui sets its own only when that changes)
            ImGuiMouseCursor mc = ImGui::GetMouseCursor();
            LPCWSTR back = mc == ImGuiMouseCursor_TextInput ? IDC_IBEAM : mc == ImGuiMouseCursor_Hand ? IDC_HAND : mc == ImGuiMouseCursor_ResizeAll ? IDC_SIZEALL : IDC_ARROW;
            SetCursor(LoadCursorW(nullptr, cross ? IDC_CROSS : back));
        }
        frameCost_ += (nowSeconds() - t0) * 1000;
        if (drag_.on && drag_.moved) dragCosts_.push_back(frameCost_);     // this module's own time in a drag frame
    }
    double frameCost_ = 0;
    std::vector<double> dragCosts_;

    // ============================================================ the parts' numbers the cut needs
    struct PartData {
        std::string key;
        V3 center{0, 0, 0};                 // the middle of the part (app.js p.center)
        V3 fullLo{0, 0, 0}, fullHi{0, 0, 0}; // everything, every piece at every point of its travel
        double envR = 1;
        std::shared_ptr<SectionGeo> geo;
        V3 extN{0, 0, 0};
        double ext[2] = {0, 0};
        bool hasExt = false;
    };

    PartData& partData(App& app) {
        State& S = app.state;
        Part* p = S.part();
        std::string key = S.version + "|" + std::to_string(S.cur);
        if (!p || partData_.key == key) return partData_;
        partData_ = PartData{};
        partData_.key = key;
        partData_.geo = geoOf(app, BodyRef{S.cur, 0, 0});
        V3 lo{1e300, 1e300, 1e300}, hi{-1e300, -1e300, -1e300};
        auto box = [&](const V3& a, const V3& b, const V3& off) {
            for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], a[k] + off[k]); hi[k] = std::max(hi[k], b[k] + off[k]); }
        };
        if (partData_.geo && partData_.geo->nT) {
            partData_.center = scale3(add3(partData_.geo->lo, partData_.geo->hi), 0.5);
            box(partData_.geo->lo, partData_.geo->hi, {0, 0, 0});
        } else {
            partData_.center = scale3(add3(p->envLo, p->envHi), 0.5);
            box(p->envLo, p->envHi, {0, 0, 0});
        }
        for (auto& c : p->caught) if (c.mesh) box(c.mesh->lo, c.mesh->hi, {0, 0, 0});
        for (auto& q : p->pieces) {
            if (!q.mesh) continue;
            V3 off{0, 0, 0};
            box(q.mesh->lo, q.mesh->hi, off);
            for (auto& m : q.moves) { off = add3(off, m.dir, m.mm); box(q.mesh->lo, q.mesh->hi, off); }
        }
        partData_.fullLo = lo;
        partData_.fullHi = hi;
        V3 c = scale3(add3(p->envLo, p->envHi), 0.5), d = sub3(p->envHi, c);
        partData_.envR = std::max(1e-3, std::sqrt(dot3(d, d)));
        app.state.section.center = partData_.center;
        return partData_;
    }

    // How far the plane may go along n. Never so far that it takes the whole part away: at the near end some of the
    // part (at least 3% of its depth that way) always stays. Pushed the other way it may clear all the tooling.
    std::pair<double, double> cutExtent(App& app, const V3& n) {
        PartData& P = partData(app);
        if (P.hasExt && P.extN == n) return {P.ext[0], P.ext[1]};
        double hi = -1e300, plo = 1e300, phi = -1e300;
        for (int i = 0; i < 8; ++i) {
            V3 c{(i & 1 ? P.fullHi : P.fullLo)[0], (i & 2 ? P.fullHi : P.fullLo)[1], (i & 4 ? P.fullHi : P.fullLo)[2]};
            hi = std::max(hi, dot3(n, sub3(c, P.center)));
        }
        if (P.geo && P.geo->nT) {
            const auto& T = P.geo->tri;
            for (size_t t = 0; t < T.size(); t += 3) {
                double v = n[0] * (T[t] - P.center[0]) + n[1] * (T[t + 1] - P.center[1]) + n[2] * (T[t + 2] - P.center[2]);
                plo = std::min(plo, v);
                phi = std::max(phi, v);
            }
        } else { plo = -1; phi = 1; }
        P.ext[0] = plo + std::max(0.03 * (phi - plo), 0.05);
        P.ext[1] = std::max(hi, phi);
        P.extN = n;
        P.hasExt = true;
        return {P.ext[0], P.ext[1]};
    }

    // ============================================================ bodies
    std::shared_ptr<SectionGeo> geoOf(App& app, const BodyRef& b) {
        State& S = app.state;
        if (!b.ok() || b.part >= (int)S.parts.size()) return nullptr;
        Part& p = S.parts[b.part];
        const void* key = nullptr;
        if (b.kind == 0) key = p.shape.IsNull() ? (const void*)p.body.get() : (const void*)p.shape.TShape().get();
        else if (b.kind == 1) key = p.pieces[b.index].mesh.get();
        else key = p.caught[b.index].mesh.get();
        if (!key) return nullptr;
        if (pendingGeo_.valid() && pendingGeo_.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
            for (auto& [k, g] : pendingGeo_.get()) if (!geo_.count(k) && g) { geo_[k] = g; geoMs_ += g->buildMs; }
        }
        auto it = geo_.find(key);
        if (it != geo_.end()) return it->second;
        std::shared_ptr<SectionGeo> g;
        if (b.kind == 0) g = !p.shape.IsNull() && !p.faces.empty() ? geoFromFaces(p.faces) : p.body ? geoFromMesh(*p.body, &p.faceRuns) : nullptr;
        else if (b.kind == 1) g = geoFromMesh(*p.pieces[b.index].mesh, nullptr);
        else g = geoFromMesh(*p.caught[b.index].mesh, nullptr);
        if (g) {
            geoMs_ += g->buildMs;
            logLine("section: faces of " + app.scene->name(b) + " found in " + std::to_string((int)g->buildMs) + " ms (" + std::to_string(g->nT) + " triangles)");
        }
        geo_[key] = g;
        return g;
    }

    V3 offsetOf(App& app, const BodyRef& b) {
        State& S = app.state;
        if (!b.ok() || b.kind != 1) return {0, 0, 0};
        Part& p = S.parts[b.part];
        return offsetAt(p.pieces[b.index], pieceU(p, b.index, S.opening));
    }

    std::string roleOf(const BodyRef& b) { return b.kind == 0 ? "part" : b.kind == 1 ? "piece" : "caught"; }

    BodyRef findBody(App& app, const std::string& name) {
        State& S = app.state;
        Part* p = S.part();
        if (!p) return {};
        if (name == p->name) return BodyRef{S.cur, 0, 0};
        return app.scene->byName(name);
    }

    bool shownBody(App& app, const BodyRef& b) {
        auto o = app.scene->prs(b);
        return !o.IsNull() && app.viewer->ctx->IsDisplayed(o);
    }

    // What is under the cursor, as scene.cpp's click decides it (through see-through steel to the part or a lump).
    bool pick(App& app, int x, int y, Hit& out) {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        occ::handle<StdSelect_ViewerSelector3d> sel = ctx->MainSelector();
        sel->Pick(x, y, app.viewer->view);
        int n = sel->NbPicked(), chosen = 0, firstPiece = 0, firstAny = 0;
        for (int rank = 1; rank <= n && !chosen; ++rank) {
            occ::handle<AIS_InteractiveObject> o = occ::down_cast<AIS_InteractiveObject>(sel->Picked(rank)->Selectable());
            BodyRef r = app.scene->find(o);
            if (!r.ok()) continue;
            if (!firstAny) firstAny = rank;
            if (r.kind == 1 && !firstPiece) firstPiece = rank;
            bool solidPiece = r.kind == 1 && S.parts[r.part].pieces[r.index].shownAlpha <= 0.36;
            if (r.kind != 1 || solidPiece) chosen = rank;
        }
        if (!chosen) chosen = firstPiece ? firstPiece : firstAny;
        if (!chosen) return false;
        occ::handle<SelectMgr_EntityOwner> owner = sel->Picked(chosen);
        occ::handle<AIS_InteractiveObject> obj = occ::down_cast<AIS_InteractiveObject>(owner->Selectable());
        out = Hit{};
        out.b = app.scene->find(obj);
        if (out.b.part != S.cur) return false;           // another part's faces are not offered (as the browser)
        const SelectMgr_SortCriterion& pd = sel->PickedData(chosen);
        out.world = {pd.Point.X(), pd.Point.Y(), pd.Point.Z()};
        out.local = sub3(out.world, offsetOf(app, out.b));
        occ::handle<StdSelect_BRepOwner> bo = occ::down_cast<StdSelect_BRepOwner>(owner);
        Part& p = S.parts[out.b.part];
        if (out.b.kind == 0 && !bo.IsNull() && bo->HasShape()) {
            for (size_t i = 0; i < p.faces.size(); ++i) if (p.faces[i].IsSame(bo->Shape())) { out.face = (int)i; break; }
            return out.face >= 0;
        }
        out.tri = MeshPrs::pickedTriangle(sel->PickedEntity(chosen));
        if (out.b.kind == 0) {
            auto g = geoOf(app, out.b);
            if (g && out.tri >= 0 && out.tri < (int)g->nT) out.face = g->faceOf[out.tri];
        }
        return out.tri >= 0;
    }

    // ============================================================ the cut (app.js section and its helpers)
    V3 eyeDir(App& app) { return app.viewer->from(); }

    V3 axisVec(App& app, const std::string& a, bool& ok) {
        ok = true;
        Part* p = app.state.part();
        V3 e = eyeDir(app);
        if (a == "x") return {1, 0, 0};
        if (a == "y") return {0, 1, 0};
        if (a == "z") return {0, 0, 1};
        if (a == "pull" && p && p->hasPull) {
            double k = dot3(e, p->pull);
            V3 n = sub3(e, scale3(p->pull, k));
            if (std::sqrt(dot3(n, n)) < 0.05) n = cross3(p->pull, std::fabs(p->pull[2]) < 0.9 ? V3{0, 0, 1} : V3{1, 0, 0});
            return unit3(n);
        }
        if (a == "across" && p && p->hasPull) return p->pull;
        if (a == "view") return e;
        if (a == "face" && app.state.lastClick.is_object() && isVec(app.state.lastClick.value("normal", json()))) {
            V3 n = jv(app.state.lastClick["normal"]);
            if (std::sqrt(dot3(n, n)) > 0.5) return unit3(n);
        }
        ok = false;
        return {0, 0, 0};
    }

    V3 cutAnchor(App& app) {
        PartData& P = partData(app);
        V3 at = cut_.hasAt ? cut_.at : P.center;
        double k = dot3(cut_.n, sub3(at, P.center)) - cut_.offset;
        return sub3(at, scale3(cut_.n, k));
    }

    void turnCut(App& app, const V3& axis, double ang) {
        if (!app.state.part()) return;
        V3 A = cutAnchor(app);
        cut_.n = rotateV(cut_.n, unit3(axis), ang);
        cut_.axis.clear();
        cut_.at = A;
        cut_.hasAt = true;
        cut_.offset = dot3(cut_.n, sub3(A, partData(app).center));
    }

    // Every move of the cut goes through here: as asked, or as near as the Part C rule lets it; how short it stopped
    // is kept in stop (mm), so the window and the agent can both say so.
    double fitOffset(App& app, double to) {
        auto ex = cutExtent(app, cut_.n);
        cut_.offset = clampd(to, ex.first, ex.second);
        double s = std::fabs(to - cut_.offset);
        if (s > 1e-6) cut_.stop = std::max(cut_.stop, s);
        return s;
    }

    // where the cut is now, said when a push or a typed distance ends (app.js, the end of a handle drag)
    std::string whereWords(App& app) {
        double d0 = cutDepth(app);
        std::string w = "Cut faces " + dirText(cut_.n) + ", " +
                        (cut_.hasFace ? fmt(std::fabs(d0)) + (d0 < -0.005 ? " mm out from the face." : " mm in from the face.") : fmt(d0) + " mm.");
        if (cut_.stop > 1e-6) w += " " + stopWords(cut_.stop);
        return w;
    }
    static std::string stopWords(double mm) { return "Stopped " + fmt(mm) + " mm short, so some of the part still shows."; }
    static std::string movedWords(double mm) { return "Moved " + fmt(std::fabs(mm)) + " mm " + (mm > 0 ? "into the part" : "out from the face") + " so some of the part stays."; }

    // the sign that turns mm "in" into mm along the normal (a face cut counts into the material)
    double inSign() { return cut_.hasFace && cut_.hasBase ? (dot3(cut_.n, cut_.baseN) >= 0 ? -1 : 1) : 1; }
    void pushCut(App& app, double mm) { if (app.state.part()) fitOffset(app, cut_.offset + mm); }

    double cutDepth(App& app) {
        if (!app.state.part() || !cut_.hasBase) return cut_.offset;
        double d = dot3(sub3(cutAnchor(app), cut_.basePt), cut_.baseN);
        return cut_.hasFace ? -d : d;
    }
    double cutTurned() {
        if (!cut_.hasBase) return 0;
        return std::acos(clampd(std::fabs(dot3(cut_.n, cut_.baseN)), -1, 1)) * 180 / PI;
    }
    // set the distance from where the cut was laid: into the material for a face cut, along the normal for the others
    std::string setDepth(App& app, double mm) {
        if (!app.state.part() || !std::isfinite(mm)) return "Type a number of millimetres.";
        if (!cut_.hasBase) { cut_.basePt = cutAnchor(app); cut_.baseN = cut_.n; cut_.hasBase = true; }
        double want = cut_.hasFace ? -mm : mm, now = dot3(sub3(cutAnchor(app), cut_.basePt), cut_.baseN), k = dot3(cut_.n, cut_.baseN);
        if (std::fabs(k) < 0.2) return "The cut is turned too far from where it was laid to set that distance.";
        double s = fitOffset(app, cut_.offset + (want - now) / k);
        return s > 1e-6 ? stopWords(s * std::fabs(k)) : std::string();
    }

    // Lay the cut on the face of a body at a point (in the body's own place): through that point, on the face's plane,
    // the side towards the eye taken away, so the eye looks into the material.
    json cutOnFace(App& app, const BodyRef& b, int tri, int face, const V3& local) {
        auto g = geoOf(app, b);
        if (!g) return json{{"error", "That body has no faces to cut on."}};
        FaceFound f = faceAt(*g, tri, face, local);
        // a face of no area (a degenerate mesh) has no direction: a cut on it would have no plane (gp_Dir throws)
        if (!(dot3(f.n, f.n) > 0.25) || !std::isfinite(dot3(f.n, f.n))) return json{{"error", "That body has no faces to cut on."}};
        V3 e = eyeDir(app), n = f.n, P = add3(local, offsetOf(app, b));
        if (dot3(n, e) < 0) n = neg3(n);
        cut_.n = n;
        cut_.axis.clear();
        cut_.at = P;
        cut_.hasAt = true;
        cut_.on = true;
        cut_.picking = false;
        cut_.picked = true;
        cut_.basePt = P;
        cut_.baseN = n;
        cut_.hasBase = true;
        cut_.stop = 0;
        fitOffset(app, dot3(n, sub3(P, partData(app).center)));
        cut_.hasFace = true;
        cut_.face = FaceInfo{app.scene->name(b), roleOf(b), f.flat, P, n, 0};
        cut_.face.moved = cut_.stop ? std::round(cutDepth(app) * 100) / 100 : 0;
        setLit(app, Hit{}, false);
        changed(app);
        return cutState(app);
    }

    // what the agent can name for a face cut: "clicked", or {name, near: [x, y, z]}
    json cutOnNamed(App& app, const json& spec) {
        State& S = app.state;
        Part* p = S.part();
        if (!p) return json{{"error", "Nothing is on screen."}};
        const std::string todo = "Click a face in the window first, or name a body and a point near its face.";
        if (spec.is_string() && spec.get<std::string>() == "clicked") {
            const json& lc = S.lastClick;
            if (!lc.is_object()) return json{{"error", "Nothing has been clicked in the window yet."}, {"do", todo}};
            int tri = lc.value("tri", -1);
            int face = lc.contains("face") && lc["face"].is_number() ? lc["face"].get<int>() : -1;
            if (lc.value("onCut", false) || !isVec(lc.value("point", json())) || (tri < 0 && face < 0))
                return json{{"error", "The last click was not on a face of a body."}, {"do", todo}};
            std::string nm = lc.value("name", std::string());
            BodyRef b = lc.value("kind", std::string()) == "part" ? (lc.value("part", std::string()) == p->name ? BodyRef{S.cur, 0, 0} : BodyRef{}) : findBody(app, nm);
            if (!b.ok() || !shownBody(app, b)) return json{{"error", "The body clicked last (" + nm + ") is not on screen now."}, {"do", "Show it again, or name another body."}};
            auto g = geoOf(app, b);
            if (b.kind == 0 && g && g->exact) tri = -1;          // the part's real face: its number says which
            else if (b.kind == 0 && g && !g->exact) { face = -1; tri = nearestOnGeo(*g, jv(lc["point"])).tri; }
            return cutOnFace(app, b, tri, face, jv(lc["point"]));
        }
        if (!spec.is_object() || !spec.contains("name") || !spec["name"].is_string() || !isVec(spec.value("near", json())))
            return json{{"error", "A face cut needs a body name and a point near its face."}, {"do", "Give {name: \"slider-1\", near: [x, y, z]}, or \"clicked\"."}};
        std::string nm = spec["name"].get<std::string>();
        BodyRef b = findBody(app, nm);
        if (!b.ok() || !shownBody(app, b)) {
            std::string all = p->name;
            for (auto& q : p->pieces) all += ", " + q.name;
            for (auto& c : p->caught) all += ", " + c.name;
            return json{{"error", "There is nothing called \"" + nm + "\" on screen."}, {"do", "On " + p->name + ": " + all + "."}};
        }
        auto g = geoOf(app, b);
        if (!g || !g->nT) return json{{"error", "That body has no faces to cut on."}, {"do", todo}};
        Nearest h = nearestOnGeo(*g, sub3(jv(spec["near"]), offsetOf(app, b)));
        json st = cutOnFace(app, b, h.tri, -1, h.point);
        st["face_from_point_mm"] = std::round(h.mm * 1000) / 1000;
        return st;
    }

    // section(false) | {pick} | {normal, offset, point, flip, turn, push, face, depth} (app.js section)
    json section(App& app, json arg) {
        Part* p = app.state.part();
        V3 e = eyeDir(app);
        std::string note;
        barNote_.clear();
        if (arg.is_boolean() && !arg.get<bool>()) {
            bool was = cut_.on;
            cut_.on = false;
            cut_.picking = false;
            cut_.hasFace = false;
            cut_.stop = 0;
            setLit(app, Hit{}, false);
            changed(app, was);
            return cutState(app);
        }
        if (arg.is_boolean()) arg = json::object();
        if (arg.value("pick", false)) { cut_.picking = true; changed(app, false); return cutState(app); }
        bool laid = false;
        double stop0 = cut_.stop;
        cut_.stop = 0;
        if (arg.contains("face") && !arg["face"].is_null()) {
            json fr = cutOnNamed(app, arg["face"]);
            if (fr.contains("error")) { cut_.stop = stop0; return fr; }
            laid = true;
        } else {
            json nrm = arg.value("normal", json());
            bool fresh = false, hasThrough = false;
            V3 through{0, 0, 0};
            if (isVec(arg.value("point", json()))) { through = jv(arg["point"]); hasThrough = true; }
            bool wordOk = true;
            if (nrm.is_string()) {
                std::string w = nrm.get<std::string>();
                char sign = w.empty() ? 0 : w[0];
                std::string a = w;
                if (sign == '+' || sign == '-') a = a.substr(1);
                for (auto& ch : a) ch = (char)tolower((unsigned char)ch);
                bool ok;
                V3 v = axisVec(app, a, ok);
                if (ok) {
                    cut_.axis = a;
                    cut_.n = sign == '-' ? neg3(v) : sign == '+' ? v : a == "face" ? v : dot3(v, e) < 0 ? neg3(v) : v;
                    fresh = true;
                    if (a == "face" && !hasThrough && !arg.contains("offset") && p) {   // just inside the clicked face
                        V3 lc = clickedWorld(app);
                        through = add3(lc, cut_.n, -std::max(0.05, partData(app).envR * 0.012));
                        hasThrough = true;
                    }
                } else {
                    wordOk = false;
                    note = a == "face" ? "Click a face first, then choose Face." : "No " + a + " to cut along here.";
                }
            } else if (isVec(nrm)) {
                V3 v = jv(nrm);           // no length (app.py's unit() makes [1e308, 0, 0] into [0, 0, 0]): no plane
                if (!(dot3(v, v) > 1e-24) || !std::isfinite(dot3(v, v))) { cut_.stop = stop0; return json{{"error", "That direction has no length."}, {"do", "Give a direction that points somewhere."}}; }
                cut_.axis.clear(); cut_.n = unit3(v); fresh = true;
            }
            else if (!cut_.picked) {
                std::string best = "x";
                double bv = 0;
                for (const char* k : {"x", "y", "z"}) { bool ok; double d = std::fabs(dot3(axisVec(app, k, ok), e)); if (d > bv) { bv = d; best = k; } }
                bool ok;
                V3 v2 = axisVec(app, best, ok);
                cut_.axis = best;
                cut_.n = dot3(v2, e) < 0 ? neg3(v2) : v2;
                fresh = true;
            }
            cut_.picked = true;
            if (hasThrough && p) cut_.offset = dot3(cut_.n, sub3(through, partData(app).center));
            else if (arg.contains("offset") && arg["offset"].is_number()) cut_.offset = arg["offset"].get<double>();
            else if (isVec(nrm) || (nrm.is_string() && wordOk)) cut_.offset = 0;
            if (fresh || !cut_.on) { cut_.hasFace = false; cut_.hasAt = hasThrough; cut_.at = through; }
            cut_.on = true;
            cut_.picking = false;
            setLit(app, Hit{}, false);
            if (p) fitOffset(app, cut_.offset);
            if ((fresh || !cut_.hasBase) && p) { cut_.basePt = cutAnchor(app); cut_.baseN = cut_.n; cut_.hasBase = true; }
        }
        bool turned = false;
        if (arg.contains("turn") && p) {
            const json& t = arg["turn"];
            Viewer& v = *app.viewer;
            gp_Dir up = v.view->Camera()->Up(), dir = v.view->Camera()->Direction();
            gp_Vec right = gp_Vec(dir).Crossed(gp_Vec(up));
            if (t.is_array() && t.size() == 2) {
                turnCut(app, {right.X(), right.Y(), right.Z()}, (t[0].is_number() ? t[0].get<double>() : 0) * PI / 180);
                turnCut(app, {up.X(), up.Y(), up.Z()}, (t[1].is_number() ? t[1].get<double>() : 0) * PI / 180);
                turned = true;
            } else if (t.is_object() && isVec(t.value("axis", json()))) {
                turnCut(app, jv(t["axis"]), t.value("deg", 0.0) * PI / 180);
                turned = true;
            }
        }
        if (arg.value("flip", false)) { cut_.n = neg3(cut_.n); cut_.offset = -cut_.offset; }
        if (arg.contains("steer") && arg["steer"].is_boolean()) cut_.steer = arg["steer"].get<bool>();
        if (p) fitOffset(app, cut_.offset);
        // laid on a face and only flipped (or nothing more): a stop is how far the cut sits from the face
        if (laid && cut_.hasFace && p) cut_.face.moved = cut_.stop ? std::round(cutDepth(app) * 100) / 100 : 0;
        bool push = arg.contains("push") && arg["push"].is_number() && arg["push"].get<double>() != 0;
        bool depth = arg.contains("depth") && arg["depth"].is_number();
        if ((push || depth) && p) cut_.stop = 0;
        if (push && p) pushCut(app, arg["push"].get<double>() * inSign());
        if (depth && p) { std::string dn = setDepth(app, arg["depth"].get<double>()); if (!dn.empty()) note = dn; }
        if (cut_.stop > 1e-6 && note.empty())
            note = laid && cut_.hasFace && cut_.face.moved != 0 && !push && !depth && !turned ? movedWords(cut_.face.moved) : stopWords(cut_.stop);
        changed(app);
        json st = cutState(app);
        if (!note.empty()) st["note"] = note;
        return st;
    }

    V3 clickedWorld(App& app) {
        const json& lc = app.state.lastClick;
        if (!lc.is_object() || !isVec(lc.value("point", json()))) return partData(app).center;
        V3 pt = jv(lc["point"]);
        BodyRef b = lc.value("kind", std::string()) == "piece" ? findBody(app, lc.value("name", std::string())) : BodyRef{};
        return add3(pt, offsetOf(app, b));
    }

    json cutState(App& app) {
        Part* p = app.state.part();
        json o{{"on", cut_.on}, {"picking", cut_.picking}, {"normal", round3(cut_.n, 5)}, {"offset", r3(cut_.offset, 1000)},
               {"axis", cut_.axis.empty() ? json() : json(cut_.axis)}, {"words", dirText(cut_.n)}, {"steer", cut_.steer}};
        if (p) o["point"] = round3(cutAnchor(app), 3);
        if (p && cut_.on) { o["depth"] = r3(cutDepth(app), 1000); o["turned_deg"] = r3(cutTurned(), 100); }
        if (cut_.hasFace) o["face"] = json{{"name", cut_.face.name}, {"role", cut_.face.role}, {"flat", cut_.face.flat},
                                           {"point", round3(cut_.face.point, 4)}, {"normal", round3(cut_.face.normal, 5)}, {"moved", cut_.face.moved}};
        if (cut_.on && cut_.stop > 1e-6) o["stopped_mm"] = r3(cut_.stop, 1000);
        return o;
    }

    // the cut changed: the shared state, the pieces (solid while a cut is on), the planes and the outline
    void changed(App& app, bool replace = true) {
        State& S = app.state;
        bool was = S.section.on;
        S.section.on = cut_.on;
        S.section.picking = cut_.picking;
        S.section.n = cut_.n;
        S.section.offset = cut_.offset;
        planesDirty_ = true;
        linesDirty_ = true;
        barNote_.clear();               // as the browser's syncCut: any change of the cut rewrites the bar's reading
        app.viewer->ctl.SetAllowHighlight(!cut_.picking);      // while choosing, only the face under the cursor lights
        if (cut_.picking) app.viewer->ctx->ClearDetected(false);
        (void)replace;
        if (was != cut_.on) app.scene->place();
        again(app);
    }

    // ============================================================ choosing: the face under the cursor
    struct Lit { BodyRef b; std::vector<int> tris; std::vector<std::array<int, 2>> rim; std::string key; };
    Lit lit_;

    void setLit(App& app, const Hit& h, bool on) {
        if (!on || !h.b.ok()) {
            if (!lit_.key.empty()) { lit_ = {}; again(app); }
            return;
        }
        auto g = geoOf(app, h.b);
        if (!g) return;
        int face = h.face >= 0 ? h.face : (h.tri >= 0 && h.tri < (int)g->nT ? g->faceOf[h.tri] : -1);
        std::string key = std::to_string(h.b.part) + ":" + std::to_string(h.b.kind) + ":" + std::to_string(h.b.index) + ":" + std::to_string(face);
        FaceFound f = faceAt(*g, h.tri, h.face, h.local);
        key += ":" + std::to_string(f.tris.size()) + ":" + std::to_string(f.tris.empty() ? -1 : f.tris[0]);
        if (key == lit_.key) return;
        lit_ = {};
        lit_.b = h.b;
        lit_.tris = f.tris;
        lit_.key = key;
        // its outline: triangle sides that only one of its triangles has
        std::map<std::array<long long, 6>, std::array<int, 2>> seen;
        auto qk = [&](int o) { return std::array<long long, 3>{std::llround(g->tri[o] * 1e3), std::llround(g->tri[o + 1] * 1e3), std::llround(g->tri[o + 2] * 1e3)}; };
        for (int t : f.tris)
            for (int k = 0; k < 3; ++k) {
                int a = t * 9 + k * 3, b = t * 9 + ((k + 1) % 3) * 3;
                auto ka = qk(a), kb = qk(b);
                std::array<long long, 6> key2 = ka < kb ? std::array<long long, 6>{ka[0], ka[1], ka[2], kb[0], kb[1], kb[2]}
                                                        : std::array<long long, 6>{kb[0], kb[1], kb[2], ka[0], ka[1], ka[2]};
                auto it = seen.find(key2);
                if (it != seen.end()) seen.erase(it); else seen.emplace(key2, std::array<int, 2>{a, b});
            }
        for (auto& [k, ab] : seen) lit_.rim.push_back(ab);
        again(app);
    }

    void layCutAt(App& app, int x, int y) {
        Hit h;
        if (!pick(app, x, y, h)) {
            if (!app.state.highlighted.empty()) app.scene->highlight("");
            app.say("No face there. Click a face of the part or of a piece.");     // said, not kept in the bar (app.js layCutAt)
            return;
        }
        cutOnFace(app, h.b, h.tri, h.face, h.local);
        app.say("Cut on a face of " + app.scene->name(h.b) + (cut_.hasFace && !cut_.face.flat ? ", touching the curved face where you clicked." : "."));
    }

    void pressButton(App& app) {
        if (cut_.on || cut_.picking) { section(app, json(false)); app.say("Section off."); }
        else { section(app, json{{"pick", true}}); app.say("Section: click a face to cut on it."); }
    }

    // ============================================================ the planes and the outline, kept in step with the cut
    std::map<const AIS_InteractiveObject*, occ::handle<Graphic3d_ClipPlane>> planes_;
    std::map<const AIS_InteractiveObject*, std::string> capKind_;
    bool planesDirty_ = true, linesDirty_ = true;
    occ::handle<CutLines> lines_;

    // Cut-face colours are worked out as the browser works them: on the sRGB values (#3d7be0 is 61 123 224), not on
    // OpenCASCADE's linear ones, where "0.8 of the colour and 0.2 of white" comes out greyer and paler
    struct Srgb { double r = 0, g = 0, b = 0; };
    static Srgb srgb(const Quantity_Color& c) { Srgb v; c.Values(v.r, v.g, v.b, Quantity_TOC_sRGB); return v; }
    static Quantity_Color fromSrgb(const Srgb& v) { return Quantity_Color(clampd(v.r, 0, 1), clampd(v.g, 0, 1), clampd(v.b, 0, 1), Quantity_TOC_sRGB); }
    static Quantity_Color lighter(const Quantity_Color& c, double k, double shade) {
        Srgb v = srgb(c);
        return fromSrgb({(v.r * (1 - k) + k) * shade, (v.g * (1 - k) + k) * shade, (v.b * (1 - k) + k) * shade});
    }

    // stripes for a cut face: the part hatched like a drawing, caught steel in its red stripes (pm-gl.js CAP_FS)
    static occ::handle<Graphic3d_Texture2D> stripes(const Quantity_Color& bg, const Quantity_Color& line, double lineShare) {
        const int N = 64;
        occ::handle<Image_PixMap> px = new Image_PixMap();
        px->InitZero(Image_Format_RGBA, N, N);
        Srgb a = srgb(bg), b = srgb(line);                  // a colour texture is read as sRGB bytes
        for (int r = 0; r < N; ++r) {
            uint8_t* row = px->ChangeRow(r);
            for (int c = 0; c < N; ++c) {
                double t = std::fmod((double)(r + c) + 0.5, (double)N) / N;          // one diagonal band per tile
                double w = std::fabs(t - 0.5) * 2;                                  // 0 at the band's middle
                double on = clampd((lineShare - w) * N * 0.5 + 0.5, 0, 1);
                row[c * 4] = (uint8_t)std::lround(clampd(a.r + (b.r - a.r) * on, 0, 1) * 255);
                row[c * 4 + 1] = (uint8_t)std::lround(clampd(a.g + (b.g - a.g) * on, 0, 1) * 255);
                row[c * 4 + 2] = (uint8_t)std::lround(clampd(a.b + (b.b - a.b) * on, 0, 1) * 255);
                row[c * 4 + 3] = 255;
            }
        }
        occ::handle<Graphic3d_Texture2D> tex = new Graphic3d_Texture2D(px);
        tex->EnableRepeat();
        tex->DisableModulate();
        tex->EnableSmooth();
        return tex;
    }

    void capping(const occ::handle<Graphic3d_ClipPlane>& pl, const Quantity_Color& col, const occ::handle<Graphic3d_Texture2D>& tex = nullptr) {
        occ::handle<Graphic3d_AspectFillArea3d> asp = new Graphic3d_AspectFillArea3d();
        if (!tex.IsNull()) { asp->SetTextureMap(tex); asp->SetTextureMapOn(); }
        asp->SetInteriorStyle(Aspect_IS_SOLID);
        asp->SetShadingModel(Graphic3d_TypeOfShadingModel_Unlit);
        Graphic3d_MaterialAspect m = plainMaterial();
        m.SetColor(col);
        asp->SetFrontMaterial(m);
        asp->SetBackMaterial(m);
        asp->SetInteriorColor(col);
        asp->SetFaceCulling(Graphic3d_TypeOfBackfacingModel_DoubleSided);
        pl->SetCappingAspect(asp);
    }

    // How bright a cut face is, as the browser lights it (pm-gl.js capLight with the owner's look, LT 0.50 0.08 0.42
    // 0.12): an even light, a little from above, the key light from over the viewer's left shoulder and a weak fill,
    // both fixed to the camera. So a cut face facing the eye reads about as bright as in the browser, not a flat 0.8.
    double capLight(App& app, const V3& n) {
        Cam C = camNow(app);
        auto mixv = [&](double a, double b, double c) { return unit3(add3(add3(scale3(C.right, a), C.up, b), C.eye, c)); };
        V3 L1 = mixv(-0.45, 0.62, 0.64), L2 = mixv(0.7, 0.1, 0.5);
        return 0.50 + 0.08 * (0.5 + 0.5 * n[2]) + 0.42 * std::max(0.0, dot3(n, L1)) + 0.12 * std::max(0.0, dot3(n, L2));
    }
    static Quantity_Color times(const Quantity_Color& c, double k) { Srgb v = srgb(c); return fromSrgb({v.r * k, v.g * k, v.b * k}); }
    static Quantity_Color mixc(const Quantity_Color& a, const Quantity_Color& b, double t) {
        Srgb x = srgb(a), y = srgb(b);
        return fromSrgb({x.r + (y.r - x.r) * t, x.g + (y.g - x.g) * t, x.b + (y.b - x.b) * t});
    }
    // the look of the cut faces now: the light (rounded, so turning the view changes the faces only now and then) and,
    // for caught steel's stripes, their width on screen in mm (8 CSS px, as the browser's, in 4% steps of zoom)
    struct CapLook { double shade = 1, stripeMm = 1; std::string key; };
    CapLook capLook(App& app) {
        CapLook L;
        Cam C = camNow(app);
        L.shade = std::round(capLight(app, cut_.n) * 50) / 50;
        double mm = 8 * app.viewer->dpiScale / std::max(1e-9, C.k);
        L.stripeMm = std::exp(std::round(std::log(mm) / 0.04) * 0.04);
        char b[64];
        snprintf(b, sizeof b, "%.2f|%.5g", L.shade, L.stripeMm);
        L.key = b;
        return L;
    }
    std::string capLookKey_;
    std::map<std::string, occ::handle<Graphic3d_Texture2D>> capTex_;

    void sync(App& app) {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        if (S.part() && cut_.on) {                     // a part switch or a rebuild never leaves the whole part cut away
            auto ex = cutExtent(app, cut_.n);
            double o = clampd(cut_.offset, ex.first, ex.second);
            if (o != cut_.offset) { cut_.offset = o; planesDirty_ = linesDirty_ = true; }
            S.section.offset = cut_.offset;
            S.section.center = partData(app).center;
        }
        CapLook look;
        if (cut_.on && S.part()) {
            look = capLook(app);
            if (look.key != capLookKey_) { capLookKey_ = look.key; planesDirty_ = true; }
        }
        if (planesDirty_) {
            planesDirty_ = false;
            V3 n = cut_.n;
            double d = S.part() ? dot3(n, partData(app).center) + cut_.offset + 0.0137 : 0;     // never exactly on a flat face
            gp_Pln pln(gp_Pnt(n[0] * d, n[1] * d, n[2] * d), gp_Dir(-n[0], -n[1], -n[2]));   // kept: where n . x <= d
            NCollection_List<occ::handle<AIS_InteractiveObject>> shown;
            ctx->DisplayedObjects(shown);
            for (const auto& o : shown) {
                if (o.get() == lines_.get()) continue;
                auto it = planes_.find(o.get());
                if (it == planes_.end()) {
                    if (!cut_.on) continue;
                    occ::handle<Graphic3d_ClipPlane> pl = new Graphic3d_ClipPlane();
                    it = planes_.emplace(o.get(), pl).first;
                    o->AddClipPlane(pl);
                }
                const occ::handle<Graphic3d_ClipPlane>& pl = it->second;
                // capping in the body's own colour, a shade lighter, as the browser fills fresh-cut steel; guessed
                // pieces stay see-through proposals with no cut face; things that are not bodies are only clipped
                BodyRef b = app.scene->find(o);
                std::string kind = "none";
                Quantity_Color col, skin;
                // as pm-gl.js fills each cut face: a piece in its own colour a shade lighter (c * 0.8 + 0.2), the part
                // in its own colour with a dark hatch, caught steel in the red stripes of its held faces; all lit by capLight
                if (b.ok()) {
                    Part& p = S.parts[b.part];
                    if (b.kind == 0) { kind = "part"; col = times(hexColour(roleHex("part", 0)), std::min(1.08, look.shade * 1.02)); }
                    else if (b.kind == 1 && p.pieces[b.index].by != "guess") {
                        kind = "piece";
                        skin = o->Attributes()->HasOwnShadingAspect() ? o->Attributes()->ShadingAspect()->Color() : p.pieces[b.index].colour;
                        col = times(lighter(skin, 0.2, 1.0), std::min(1.08, look.shade * 0.97));
                    } else if (b.kind == 2) {
                        kind = "caught";
                        skin = o->Attributes()->HasOwnShadingAspect() ? o->Attributes()->ShadingAspect()->Color() : hexColour(roleHex("caught", 0));
                        col = times(skin, std::min(1.08, look.shade * 0.97));
                    }
                }
                std::string ck = kind;
                if (kind != "none") {
                    char hx[96];
                    snprintf(hx, sizeof hx, ":%.3f,%.3f,%.3f", srgb(col).r, srgb(col).g, srgb(col).b);
                    ck += hx;
                    if (kind == "caught") ck += "|" + look.key;
                }
                if (capKind_[o.get()] != ck) {
                    capKind_[o.get()] = ck;
                    if (kind == "none") pl->SetCapping(false);
                    else {
                        occ::handle<Graphic3d_Texture2D> tex;
                        char tk[160];
                        if (kind == "part") {            // hatched like a drawing: thin dark lines at 45 degrees
                            double step = std::max(0.5, partData(app).envR / 70);       // pm-gl hatchStep, mm a line
                            snprintf(tk, sizeof tk, "part:%.4g:%.3f,%.3f,%.3f", step, col.Red(), col.Green(), col.Blue());
                            auto& t = capTex_[tk];
                            if (t.IsNull()) {
                                Quantity_Color ink(0.20, 0.22, 0.26, Quantity_TOC_sRGB);
                                t = stripes(col, mixc(col, ink, 0.62), 0.09);
                                t->GetParams()->SetScale(NCollection_Vec2<float>((float)(1 / step), (float)(1 / step)));
                            }
                            tex = t;
                        } else if (kind == "caught") {   // red stripes, half and half, 8 CSS px a period on screen
                            double sh = std::min(1.08, look.shade * 0.97);
                            Quantity_Color line = times(skin, sh), bg = times(mixc(Quantity_Color(1, 1, 1, Quantity_TOC_sRGB), skin, 0.28), sh);
                            snprintf(tk, sizeof tk, "caught:%.5g:%.3f,%.3f,%.3f", look.stripeMm, line.Red(), line.Green(), line.Blue());
                            auto& t = capTex_[tk];
                            if (t.IsNull()) {
                                t = stripes(bg, line, 0.5);
                                float k = (float)(1 / look.stripeMm);
                                t->GetParams()->SetScale(NCollection_Vec2<float>(k, k));
                            }
                            tex = t;
                        }
                        if (capTex_.size() > 64) {       // zooming makes new stripe widths: keep only the ones in use
                            capTex_.clear();
                            capKind_.clear();
                            planesDirty_ = true;
                        }
                        capping(pl, col, tex);
                        pl->SetCapping(true);
                    }
                }
                pl->SetEquation(pln);
                pl->SetOn(cut_.on);
            }
            app.viewer->view->Invalidate();
            again(app);
        }
        if (linesDirty_) {
            linesDirty_ = false;
            rebuildLines(app);
        }
    }

    // where the plane meets each solid body's skin, in the model's own place (the body's travel included)
    void rebuildLines(App& app) {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        double t0 = nowSeconds();
        lines_->segs.clear();
        if (cut_.on && S.part()) {
            V3 n = cut_.n;
            double d = dot3(n, partData(app).center) + cut_.offset + 0.0137;
            double lift = std::max(0.02, partData(app).envR * 2e-4);       // a hair toward the eye side, over the filled face
            for (size_t pi = 0; pi < S.parts.size(); ++pi) {
                Part& p = S.parts[pi];
                auto add = [&](const BodyRef& b) {
                    auto o = app.scene->prs(b);
                    if (o.IsNull() || !ctx->IsDisplayed(o)) return;
                    if (b.kind == 1 && p.pieces[b.index].by == "guess") return;
                    auto g = geoOf(app, b);
                    if (!g) return;
                    V3 off = offsetOf(app, b);
                    double dl = d - dot3(n, off);
                    double mn = 1e300, mx = -1e300;
                    for (int i = 0; i < 8; ++i) {
                        double q = dot3(n, {(i & 1 ? g->hi : g->lo)[0], (i & 2 ? g->hi : g->lo)[1], (i & 4 ? g->hi : g->lo)[2]});
                        mn = std::min(mn, q);
                        mx = std::max(mx, q);
                    }
                    if (dl < mn || dl > mx) return;
                    const float* T = g->tri.data();
                    for (size_t t = 0; t < g->nT; ++t) {
                        const float* v = T + t * 9;
                        double s[3] = {v[0] * n[0] + v[1] * n[1] + v[2] * n[2] - dl, v[3] * n[0] + v[4] * n[1] + v[5] * n[2] - dl,
                                       v[6] * n[0] + v[7] * n[1] + v[8] * n[2] - dl};
                        if ((s[0] > 0 && s[1] > 0 && s[2] > 0) || (s[0] < 0 && s[1] < 0 && s[2] < 0)) continue;
                        int got = 0;
                        for (int k = 0; k < 3 && got < 2; ++k) {
                            int a = k, bb = (k + 1) % 3;
                            if ((s[a] > 0) == (s[bb] > 0)) continue;
                            double f = s[a] / (s[a] - s[bb]);
                            for (int c = 0; c < 3; ++c)
                                lines_->segs.push_back((float)(v[a * 3 + c] + (v[bb * 3 + c] - v[a * 3 + c]) * f + off[c] + n[c] * lift));
                            ++got;
                        }
                        if (got == 1) lines_->segs.resize(lines_->segs.size() - 3);
                    }
                };
                add(BodyRef{(int)pi, 0, 0});
                for (size_t i = 0; i < p.pieces.size(); ++i) add(BodyRef{(int)pi, 1, (int)i});
                for (size_t i = 0; i < p.caught.size(); ++i) add(BodyRef{(int)pi, 2, (int)i});
            }
        }
        linesMs_ = (nowSeconds() - t0) * 1000;
        if (lines_->segs.empty()) { if (ctx->IsDisplayed(lines_)) ctx->Erase(lines_, false); }
        else if (!ctx->IsDisplayed(lines_)) {        // shown again after an erase: its old outline must not come back
            ctx->Display(lines_, 0, -1, false);
            lines_->SetToUpdate();
            ctx->RecomputePrsOnly(lines_, false, true);
        } else { lines_->SetToUpdate(); ctx->RecomputePrsOnly(lines_, false, true); }
        app.viewer->view->Invalidate();
        again(app);
    }

    // ============================================================ screen helpers
    struct Cam {
        occ::handle<Graphic3d_Camera> cam;
        double W = 1, H = 1, k = 1;          // window pixels; pixels per mm
        V3 right{1, 0, 0}, up{0, 0, 1}, eye{0, -1, 0};
    };
    Cam camNow(App& app) {
        Cam c;
        c.cam = app.viewer->view->Camera();
        Viewer::Free f = app.viewer->free();
        c.W = f.W;
        c.H = f.H;
        c.k = c.H / std::max(1e-9, c.cam->ViewDimensions().Y());
        gp_Dir up = c.cam->Up(), dir = c.cam->Direction();
        gp_Vec r = gp_Vec(dir).Crossed(gp_Vec(up));
        c.right = {r.X(), r.Y(), r.Z()};
        c.up = {up.X(), up.Y(), up.Z()};
        c.eye = {-dir.X(), -dir.Y(), -dir.Z()};
        return c;
    }
    static ImVec2 toScreen(const Cam& c, const V3& p) {
        gp_Pnt q = c.cam->Project(gp_Pnt(p[0], p[1], p[2]));
        return ImVec2((float)((q.X() + 1) * 0.5 * c.W), (float)((1 - q.Y()) * 0.5 * c.H));
    }
    static void rayAt(const Cam& c, double px, double py, V3& o, V3& d) {
        gp_Pnt q = c.cam->UnProject(gp_Pnt(px / c.W * 2 - 1, 1 - py / c.H * 2, 0));
        o = {q.X(), q.Y(), q.Z()};
        d = neg3(c.eye);
    }

    // ============================================================ the handle
    struct Drag { bool on = false, moved = false; std::string mode; int button = 0; double x0 = 0, y0 = 0, lx = 0, ly = 0; } drag_;
    struct Grab { double off = 0; V3 n{0, 0, 0}; double sign = 1; } grab_;
    struct Hot { bool ok = false; ImVec2 a, tip; bool hasTip = false; std::vector<ImVec2> ring; V3 A; } hot_;
    std::string hover_;

    // the handle sits at the cut's own point; when that is off screen or under a panel, at the nearest point of the
    // plane that shows (app.js handleAnchor)
    V3 handleAnchor(App& app, const Cam& C) {
        double s = app.viewer->dpiScale, m = 48 * s;
        const auto& cv = app.state.covered;
        V3 A = cutAnchor(app);
        ImVec2 sp = toScreen(C, A);
        double lo[2] = {cv.left + m, cv.top + m}, hi[2] = {C.W - cv.right - m, C.H - cv.bottom - m};
        std::vector<std::array<double, 4>> panels;
        if (g_rects.barShown) panels.push_back({g_rects.bar[0] - m, g_rects.bar[1] - m, g_rects.bar[2] + m, g_rects.bar[3] + m});
        auto freeAt = [&](double x, double y) {
            if (x < lo[0] || x > hi[0] || y < lo[1] || y > hi[1]) return false;
            for (auto& r : panels) if (x > r[0] && x < r[2] && y > r[1] && y < r[3]) return false;
            return true;
        };
        if (freeAt(sp.x, sp.y)) return A;
        double tx = clampd(sp.x, lo[0], std::max(lo[0], hi[0])), ty = clampd(sp.y, lo[1], std::max(lo[1], hi[1]));
        if (!freeAt(tx, ty)) {
            double bd = 1e300, bx = tx, by = ty;
            for (auto& r : panels)
                for (auto q : {std::array<double, 2>{r[0], ty}, {r[2], ty}, {tx, r[1]}, {tx, r[3]}})
                    if (freeAt(q[0], q[1])) { double dd = std::hypot(q[0] - tx, q[1] - ty); if (dd < bd) { bd = dd; bx = q[0]; by = q[1]; } }
            tx = bx;
            ty = by;
        }
        V3 o, d;
        rayAt(C, tx, ty, o, d);
        double dn = dot3(cut_.n, d);
        if (std::fabs(dn) > 0.08) return add3(o, d, dot3(cut_.n, sub3(A, o)) / dn);
        double mmpp = 1 / C.k;
        V3 w = unit3(cross3(cut_.n, C.eye));
        V3 mv = add3(scale3(C.right, (tx - sp.x) * mmpp), C.up, -(ty - sp.y) * mmpp);
        return add3(A, w, dot3(mv, w));
    }

    std::string cutHit(double x, double y) {
        if (!hot_.ok || !app_) return {};
        double s = app_->viewer->dpiScale;
        auto segDist = [](double px, double py, ImVec2 a, ImVec2 b) {
            double dx = b.x - a.x, dy = b.y - a.y, l2 = dx * dx + dy * dy, t = l2 ? clampd(((px - a.x) * dx + (py - a.y) * dy) / l2, 0, 1) : 0;
            return std::hypot(px - a.x - dx * t, py - a.y - dy * t);
        };
        if (std::hypot(x - hot_.a.x, y - hot_.a.y) < 15 * s || (hot_.hasTip && segDist(x, y, hot_.a, hot_.tip) < 10 * s)) return "push";
        for (size_t i = 0; i + 1 < hot_.ring.size(); ++i) if (segDist(x, y, hot_.ring[i], hot_.ring[i + 1]) < 9 * s) return "turn";
        return {};
    }

    void cutGrab(App& app) {
        if (hot_.ok) { cut_.at = hot_.A; cut_.hasAt = true; }
        grab_ = Grab{cut_.offset, cut_.n, inSign()};
    }

    // Push: the cut follows the cursor one to one along the arrow as it shows on screen (up and down when the arrow
    // points at the eye), worked out from the press so it cannot drift. Turn: like rolling a ball under the hand.
    void cutDrag(App& app, const std::string& mode, double dx, double dy, double tx, double ty) {
        Cam C = camNow(app);
        if (mode == "push") {
            double sg = grab_.sign, sx = dot3(grab_.n, C.right) * sg, sy = -dot3(grab_.n, C.up) * sg, L = std::hypot(sx, sy);
            double mm = L > 0.2 ? (tx * sx + ty * sy) / L / (L * C.k) : -ty / C.k;
            cut_.stop = 0;
            fitOffset(app, grab_.off + mm * sg);
            lastPush_ = {tx, ty, mm, L, C.k};
        } else {
            double perPx = 0.0065 / app.viewer->dpiScale;
            turnCut(app, C.up, dx * perPx);
            turnCut(app, C.right, dy * perPx);
        }
        barNote_.clear();
        changed(app);
    }
    struct LastPush { double tx = 0, ty = 0, mm = 0, L = 0, k = 0; } lastPush_;

    void textOutlined(ImDrawList* dl, float size, ImVec2 at, ImU32 col, const std::string& s) {
        ImFont* f = ImGui::GetFont();
        for (int dx = -1; dx <= 1; ++dx)
            for (int dy = -1; dy <= 1; ++dy)
                if (dx || dy) dl->AddText(f, size, ImVec2(at.x + dx * 1.4f, at.y + dy * 1.4f), IM_COL32(255, 255, 255, 235), s.c_str());
        dl->AddText(f, size, at, col, s.c_str());
    }

    void drawHandle(App& app) {
        hot_.ok = false;
        if (!cut_.on || !app.state.part()) { tagWords_.clear(); return; }
        double s = app.viewer->dpiScale;
        Cam C = camNow(app);
        ImDrawList* dl = ImGui::GetBackgroundDrawList();
        V3 A = handleAnchor(app, C), n = cut_.n;
        V3 u = unit3(cross3(n, std::fabs(n[2]) < 0.9 ? V3{0, 0, 1} : V3{1, 0, 0})), v = cross3(n, u);
        double R = 62 * s / C.k;
        std::vector<ImVec2> ring;
        for (int i = 0; i <= 64; ++i) {
            double t = i / 64.0 * 2 * PI;
            ring.push_back(toScreen(C, add3(add3(A, u, std::cos(t) * R), v, std::sin(t) * R)));
        }
        ImVec2 a = toScreen(C, A);
        V3 dir = scale3(n, inSign());
        ImVec2 tip(a.x + (float)(dot3(dir, C.right) * 56 * s), a.y + (float)(-dot3(dir, C.up) * 56 * s));
        std::string hot = drag_.on ? drag_.mode : hover_;
        float sw = (float)s;
        dl->AddConvexPolyFilled(ring.data(), (int)ring.size() - 1, rgba(47, 107, 255, 0.04));
        dl->AddPolyline(ring.data(), (int)ring.size(), rgba(255, 255, 255, 0.7), ImDrawFlags_Closed, (hot == "turn" ? 5.f : 4.f) * sw);
        dl->AddPolyline(ring.data(), (int)ring.size(), rgba(47, 107, 255, hot == "turn" ? 0.95 : 0.7), ImDrawFlags_Closed, (hot == "turn" ? 2.6f : 1.6f) * sw);
        bool longArrow = std::hypot(tip.x - a.x, tip.y - a.y) > 12 * s;
        if (longArrow) {
            float dx = tip.x - a.x, dy = tip.y - a.y, l = std::max(1e-3f, std::hypot(dx, dy)), ux = dx / l, uy = dy / l;
            ImVec2 h1(tip.x - ux * 9 * sw - uy * 5 * sw, tip.y - uy * 9 * sw + ux * 5 * sw), h2(tip.x - ux * 9 * sw + uy * 5 * sw, tip.y - uy * 9 * sw - ux * 5 * sw);
            ImU32 col = hot == "push" ? ACCENT_DARK : ACCENT;
            for (int pass = 0; pass < 2; ++pass) {
                ImU32 c = pass ? col : rgba(255, 255, 255, 0.9);
                float w = (pass ? 2.2f : 5.f) * sw;
                dl->AddLine(a, tip, c, w);
                ImVec2 head[3] = {h1, tip, h2};
                dl->AddPolyline(head, 3, c, 0, w);
            }
        }
        float kr = (float)((hot == "push" ? 8.5 : 7) * s);
        dl->AddCircleFilled(a, kr, IM_COL32(255, 255, 255, 255), 24);
        dl->AddCircle(a, kr, ACCENT, 24, 2.2f * sw);
        dl->AddCircleFilled(a, 2 * sw, ACCENT, 12);
        hot_.ok = true;
        hot_.a = a;
        hot_.tip = tip;
        hot_.hasTip = longArrow;
        hot_.ring = ring;
        hot_.A = A;
        // a small tag by the knob: how far, how turned, how it was laid, and whether the Part C rule stopped it
        std::vector<std::string> words;
        double dd = cutDepth(app);
        bool laidHere = cut_.hasFace && cutTurned() < 0.05 && std::fabs(dd - cut_.face.moved) < 0.005;
        if (drag_.on && drag_.mode == "push") words.push_back(cut_.hasFace ? fmt(std::fabs(dd)) + (dd < -0.005 ? " mm out" : " mm in") : signedMm(dd) + " mm");
        else if (drag_.on && drag_.mode == "turn") words.push_back("turned " + fmt(cutTurned()) + "\xC2\xB0");
        if (!drag_.on && laidHere && !cut_.face.flat) words.push_back("Curved face: the cut touches it where you clicked");
        if (cut_.stop > 1e-6) words.push_back(laidHere && cut_.face.moved != 0 ? "Moved " + fmt(std::fabs(cut_.face.moved)) + " mm so some of the part stays"
                                                                         : "Stopped here so some of the part still shows");
        tagWords_ = words;
        if (!words.empty()) {
            float fs = (float)(11.5 * EM * s);
            float tw = 0;
            for (auto& w : words) tw = std::max(tw, ImGui::GetFont()->CalcTextSizeA(fs, FLT_MAX, 0, w.c_str()).x);
            tw += (float)(6 * s);
            float th = (float)(words.size() * 15 * s + 4 * s);
            const auto& cv = app.state.covered;
            float tries[8][2] = {{14, 12}, {14, -12}, {-14, 12}, {-14, -12}, {24, 30}, {-24, 30}, {24, -30}, {-24, -30}};
            ImVec2 at(a.x + 14 * sw, a.y + 12 * sw);
            for (auto& t : tries) {
                float x = a.x + t[0] * sw - (t[0] < 0 ? tw : 0), y = a.y + t[1] * sw - (t[1] < 0 ? th : 0);
                if (x < cv.left + 2 || x + tw > C.W - cv.right - 4 || y < cv.top + 4 || y + th > C.H - cv.bottom) continue;
                if (g_rects.barShown && x < g_rects.bar[2] && x + tw > g_rects.bar[0] && y < g_rects.bar[3] && y + th > g_rects.bar[1]) continue;
                at = ImVec2(x, y);
                break;
            }
            for (size_t j = 0; j < words.size(); ++j) textOutlined(dl, fs, ImVec2(at.x + 3 * sw, at.y + (float)(2 * s + j * 15 * s)), TEXT, words[j]);
        }
        if (!drag_.on && !hover_.empty()) ImGui::SetMouseCursor(hover_ == "push" ? ImGuiMouseCursor_Hand : ImGuiMouseCursor_ResizeAll);
        if (drag_.on) ImGui::SetMouseCursor(drag_.mode == "push" ? ImGuiMouseCursor_Hand : ImGuiMouseCursor_ResizeAll);
    }
    std::vector<std::string> tagWords_;

    void drawLit(App& app) {
        if (!cut_.picking || lit_.key.empty() || !lit_.b.ok()) return;
        auto g = geoOf(app, lit_.b);
        if (!g) return;
        Cam C = camNow(app);
        V3 off = offsetOf(app, lit_.b);
        ImDrawList* dl = ImGui::GetBackgroundDrawList();
        ImDrawListFlags was = dl->Flags;
        dl->Flags &= ~ImDrawListFlags_AntiAliasedFill;          // no seams between the face's own triangles
        ImU32 fill = rgba(47, 107, 255, 0.30);
        auto P = [&](int o) { return toScreen(C, {g->tri[o] + off[0], g->tri[o + 1] + off[1], g->tri[o + 2] + off[2]}); };
        size_t n = std::min<size_t>(lit_.tris.size(), 6000);
        for (size_t i = 0; i < n; ++i) {
            int t = lit_.tris[i] * 9;
            dl->AddTriangleFilled(P(t), P(t + 3), P(t + 6), fill);
        }
        dl->Flags = was;
        float s = (float)app.viewer->dpiScale;
        for (auto& ab : lit_.rim) dl->AddLine(P(ab[0]), P(ab[1]), rgba(255, 255, 255, 0.8), 3.6f * s);
        for (auto& ab : lit_.rim) dl->AddLine(P(ab[0]), P(ab[1]), ACCENT_DARK, 1.8f * s);
    }

    // ============================================================ the Section button and the cut bar (index.html #cut)
    char box_[32] = "";
    bool boxActive_ = false;
    std::string barNote_;

    bool chip(ImDrawList* dl, const char* id, const std::string& label, ImVec2 at, float h, bool on, float fs, const char* tip, float& w) {
        float s = (float)app_->viewer->dpiScale;
        ImVec2 ts = ImGui::GetFont()->CalcTextSizeA(fs, FLT_MAX, 0, label.c_str());
        w = std::max(26 * s, ts.x + 14 * s);
        ImGui::SetCursorScreenPos(at);
        bool hit = ImGui::InvisibleButton(id, ImVec2(w, h));
        bool hov = ImGui::IsItemHovered();
        if (on) dl->AddRectFilled(at, ImVec2(at.x + w, at.y + h), rgba(47, 107, 255, 0.12), 8 * s);
        else if (hov) dl->AddRectFilled(at, ImVec2(at.x + w, at.y + h), rgba(22, 32, 46, 0.06), 8 * s);
        dl->AddText(ImGui::GetFont(), fs, ImVec2(at.x + (w - ts.x) / 2, at.y + (h - ts.y) / 2), on ? ACCENT : hov ? TEXT : DIM, label.c_str());
        if (hov && tip) ImGui::SetTooltip("%s", tip);
        return hit;
    }

    static void shadowCard(ImDrawList* dl, ImVec2 a, ImVec2 b, float r, float s) {
        for (int i = 3; i >= 1; --i) {
            float g = i * 2.2f * s;
            dl->AddRectFilled(ImVec2(a.x - g * 0.5f, a.y - g * 0.2f + 2 * s), ImVec2(b.x + g * 0.5f, b.y + g + 2 * s), rgba(20, 30, 45, 0.018 * (4 - i)), r + g);
        }
        dl->AddRectFilled(a, b, rgba(255, 255, 255, 0.92), r);
        dl->AddRect(a, b, rgba(22, 32, 46, 0.09), r, 0, s);
    }

    void icon(ImDrawList* dl, const char* which, ImVec2 o, float size, ImU32 col) {
        float k = size / 16.f, s = (float)app_->viewer->dpiScale;
        auto P = [&](float x, float y) { return ImVec2(o.x + x * k, o.y + y * k); };
        if (!strcmp(which, "cut")) {                 // a block with a cut down its middle, hatched on the cut side
            ImVec2 hex[6] = {P(2.5f, 4.5f), P(8, 2), P(13.5f, 4.5f), P(13.5f, 11.5f), P(8, 14), P(2.5f, 11.5f)};
            dl->AddPolyline(hex, 6, col, ImDrawFlags_Closed, 1.3f * s);
            dl->AddLine(P(8, 2), P(8, 14), col, 1.3f * s);
            for (float y : {6.2f, 8.7f, 11.2f}) dl->AddLine(P(9.6f, y), P(12, y - 1.1f), col, 1.1f * s);
        } else {                                     // flip: a dashed line with an arrow each way
            for (float y = 2.5f; y < 13.5f; y += 3.2f) dl->AddLine(P(8, y), P(8, std::min(13.5f, y + 1.6f)), col, 1.2f * s);
            ImVec2 l[3] = {P(6, 5), P(3, 8), P(6, 11)}, r[3] = {P(10, 5), P(13, 8), P(10, 11)};
            dl->AddPolyline(l, 3, col, 0, 1.4f * s);
            dl->AddPolyline(r, 3, col, 0, 1.4f * s);
        }
    }

    void drawBar(App& app) {
        State& S = app.state;
        ImGuiIO& io = ImGui::GetIO();
        float s = (float)app.viewer->dpiScale;
        float W = io.DisplaySize.x, H = io.DisplaySize.y;
        float fs = 12 * EM * s, fsSmall = 11 * EM * s;
        // the Section button: the right end of the bottom bar (46 px high), as in the browser window. Over the thin
        // layer (no panels module yet) it sits just above the timeline strip instead.
        float barH = 46 * s, bh = 30 * s;
        float bottomY = S.panels.replacesThinLayer ? H - (barH - bh) / 2 : (float)(H - S.covered.bottom - 6 * s);
        const char* label = "Section";
        ImVec2 lt = ImGui::GetFont()->CalcTextSizeA(fs, FLT_MAX, 0, label);
        // in a narrow window the panels give the button a slot only wide enough for its icon (joined with job C)
        bool iconOnly = S.panels.replacesThinLayer && S.panels.sectionW > 0 && S.panels.sectionW < 60 * s;
        float bw = iconOnly ? S.panels.sectionW : 9 * s + 16 * s + 6 * s + lt.x + 11 * s;
        ImVec2 b0(W - 8 * s - bw, bottomY - bh), b1(W - 8 * s, bottomY);
        g_rects.button[0] = b0.x; g_rects.button[1] = b0.y; g_rects.button[2] = b1.x; g_rects.button[3] = b1.y;
        bool show = cut_.on || cut_.picking;
        ImGuiWindowFlags flags = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoMove |
                                 ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoNav |
                                 ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoScrollWithMouse;
        ImGui::SetNextWindowPos(b0);
        ImGui::SetNextWindowSize(ImVec2(bw, bh));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0);
        ImGui::Begin("##section-button", nullptr, flags);
        {
            ImDrawList* dl = ImGui::GetWindowDrawList();
            ImGui::SetCursorScreenPos(b0);
            bool hit = ImGui::InvisibleButton("##section", ImVec2(bw, bh));
            bool hov = ImGui::IsItemHovered();
            ImU32 bg = show ? rgba(47, 107, 255, 0.12) : hov ? IM_COL32(244, 246, 248, 255) : IM_COL32(255, 255, 255, 255);
            dl->AddRectFilled(b0, b1, IM_COL32(255, 255, 255, 255), 8 * s);
            dl->AddRectFilled(b0, b1, bg, 8 * s);
            dl->AddRect(b0, b1, show ? rgba(47, 107, 255, 0.35) : rgba(22, 32, 46, 0.09), 8 * s, 0, s);
            ImU32 col = show ? ACCENT : hov ? TEXT : DIM;
            icon(dl, "cut", ImVec2(b0.x + (iconOnly ? (bw - 16 * s) / 2 : 9 * s), b0.y + (bh - 16 * s) / 2), 16 * s, col);
            if (!iconOnly) dl->AddText(ImGui::GetFont(), fs, ImVec2(b0.x + 31 * s, b0.y + (bh - lt.y) / 2), col, label);
            if (hov) ImGui::SetTooltip("Section cut  ( S )");
            if (hit) pressButton(app);
            ImGui::BringWindowToDisplayFront(ImGui::GetCurrentWindow());
        }
        ImGui::End();
        ImGui::PopStyleVar(2);
        g_rects.barShown = show;
        if (!show) { boxActive_ = false; return; }

        // the cut bar, above the bottom bar at the right
        double tw = cutTurned(), dd = cutDepth(app);
        std::string read;
        bool distShown = false, flipShown = cut_.on;
        if (cut_.picking) read = cut_.on ? "Click a face to move the cut there" : "Click a face to cut on it";
        else if (cut_.on && S.part()) {
            read = (cut_.hasFace ? "On a face of " + cut_.face.name : "Faces " + dirText(cut_.n)) +
                   (cut_.hasFace && tw >= 0.05 ? " \xC2\xB7 turned " + fmt(tw) + "\xC2\xB0" : "");
            distShown = true;
        }
        if (!barNote_.empty()) read = barNote_;
        std::string unit = cut_.hasFace ? (dd < -0.005 ? "mm out" : "mm in") : "mm";
        if (!boxActive_) snprintf(box_, sizeof box_, "%s", fmt(cut_.hasFace ? std::fabs(dd) : dd).c_str());

        const char* names[] = {"Face", "X", "Y", "Z", "Pull", "Across", "View"};
        const char* keys[] = {"pick", "x", "y", "z", "pull", "across", "view"};
        const char* tips[] = {"Click a face on the model to lay the cut on it", "Cut across X", "Cut across Y", "Cut across Z",
                              "A cut that contains the pull", "A cut across the pull", "A cut facing you, as you look now"};
        float ch = 24 * s, pad = 5 * s, gap = 6 * s;
        float widths[7], total = 0;
        for (int i = 0; i < 7; ++i) {
            ImVec2 t = ImGui::GetFont()->CalcTextSizeA(fs, FLT_MAX, 0, names[i]);
            widths[i] = std::max(26 * s, t.x + 14 * s);
            total += widths[i] + 1 * s;
        }
        total += 2 * (7 * s);                                          // the two separators
        float readW = std::max(112 * s, ImGui::GetFont()->CalcTextSizeA(fsSmall, FLT_MAX, 0, read.c_str()).x);
        float unitW = ImGui::GetFont()->CalcTextSizeA(fsSmall, FLT_MAX, 0, "mm out").x;
        float distW = distShown ? 52 * s + 4 * s + unitW : 0;
        float flipW = flipShown ? 28 * s : 0;
        float w = pad + total + gap + readW + (distShown ? gap + distW : 0) + (flipShown ? gap + flipW : 0) + pad;
        float h = ch + 2 * 4 * s;
        float bottom = S.panels.replacesThinLayer ? H - barH - 10 * s : b0.y - 8 * s;
        // the panels' nav cluster (zoom, fit, 3D mouse) sits in the middle at the same height. Where the bar at its
        // widest would reach it, the bar goes one row up (decided on the widest bar, so it does not hop as its words
        // change)
        if (S.panels.replacesThinLayer && S.panels.navX1 > S.panels.navX0) {
            float widest = std::max(w, pad + total + gap + 230 * s + gap + (52 * s + 4 * s + unitW) + gap + 28 * s + pad);
            if (W - 10 * s - widest < S.panels.navX1 + 8 * s) bottom = S.panels.navY0 - 8 * s;
        }
        ImVec2 c0(W - 10 * s - w, bottom - h), c1(W - 10 * s, bottom);
        g_rects.bar[0] = c0.x; g_rects.bar[1] = c0.y; g_rects.bar[2] = c1.x; g_rects.bar[3] = c1.y;
        ImGui::SetNextWindowPos(c0);
        ImGui::SetNextWindowSize(ImVec2(w, h));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0);
        ImGui::Begin("##section-bar", nullptr, flags);
        ImDrawList* dl = ImGui::GetWindowDrawList();
        shadowCard(dl, c0, c1, 12 * s, s);
        float x = c0.x + pad, y = c0.y + 4 * s;
        for (int i = 0; i < 7; ++i) {
            bool on = i == 0 ? cut_.picking : cut_.on && !cut_.picking && cut_.axis == keys[i];
            float cw;
            if (chip(dl, (std::string("##chip-") + keys[i]).c_str(), names[i], ImVec2(x, y), ch, on, fs, tips[i], cw)) chipClicked(app, keys[i]);
            chipRects_[keys[i]] = {x, y, x + cw, y + ch};
            x += cw + 1 * s;
            if (i == 0 || i == 3) { dl->AddLine(ImVec2(x + 3 * s, y + 4 * s), ImVec2(x + 3 * s, y + ch - 4 * s), rgba(22, 32, 46, 0.09), s); x += 7 * s; }
        }
        x += gap;
        ImVec2 rt = ImGui::GetFont()->CalcTextSizeA(fsSmall, FLT_MAX, 0, read.c_str());
        dl->AddText(ImGui::GetFont(), fsSmall, ImVec2(x, y + (ch - rt.y) / 2), DIM, read.c_str());
        x += readW;
        if (distShown) {
            x += gap;
            ImGui::SetCursorScreenPos(ImVec2(x, y + 1 * s));
            ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 7 * s);
            ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, s);
            ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, ImVec2(6 * s, (22 * s - fsSmall * 1.2f) / 2));
            ImGui::PushStyleColor(ImGuiCol_FrameBg, IM_COL32(255, 255, 255, 255));
            ImGui::PushStyleColor(ImGuiCol_FrameBgHovered, IM_COL32(255, 255, 255, 255));
            ImGui::PushStyleColor(ImGuiCol_FrameBgActive, IM_COL32(255, 255, 255, 255));
            ImGui::PushStyleColor(ImGuiCol_Border, boxActive_ ? ACCENT : rgba(22, 32, 46, 0.09));
            ImGui::PushFont(nullptr, 11.5f * EM);
            ImGui::SetNextItemWidth(52 * s);
            bool enter = ImGui::InputText("##cut-dist", box_, sizeof box_, ImGuiInputTextFlags_EnterReturnsTrue | ImGuiInputTextFlags_AutoSelectAll);
            boxActive_ = ImGui::IsItemActive();
            if (ImGui::IsItemHovered() && !boxActive_) ImGui::SetTooltip("How far the cut is: type a number and press Enter");
            boxRect_ = {x, y, x + 52 * s, y + ch};
            ImGui::PopFont();
            ImGui::PopStyleColor(4);
            ImGui::PopStyleVar(3);
            if (enter) {
                std::string t(box_);
                for (auto& c : t) if (c == ',') c = '.';
                size_t m = t.find("\xE2\x88\x92");
                if (m != std::string::npos) t.replace(m, 3, "-");
                char* end = nullptr;
                double v = strtod(t.c_str(), &end);
                bool ok = end && end != t.c_str();
                if (cut_.hasFace && unit == "mm out") v = -v;
                cut_.stop = 0;
                // as app.js: a non-number only shows in the bar; a number moves the cut (the bar then reads it, or the
                // stop words). The status line says where the cut now is, as at the end of a push, so it never keeps
                // older words such as "Type a number of millimetres."
                std::string note = ok ? setDepth(app, v) : "Type a number of millimetres.";
                changed(app);
                barNote_ = note;
                if (ok) app.say(whereWords(app));
                ImGui::ClearActiveID();
                boxActive_ = false;
            }
            dl->AddText(ImGui::GetFont(), fsSmall, ImVec2(x + 52 * s + 4 * s, y + (ch - rt.y) / 2), DIM, unit.c_str());
            x += distW;
        }
        if (flipShown) {
            x += gap;
            ImVec2 f0(x, y - 2 * s), f1(x + 28 * s, y + 26 * s);
            ImGui::SetCursorScreenPos(f0);
            bool hit = ImGui::InvisibleButton("##cut-flip", ImVec2(28 * s, 28 * s));
            bool hov = ImGui::IsItemHovered();
            if (hov) { dl->AddRectFilled(f0, f1, rgba(22, 32, 46, 0.06), 8 * s); ImGui::SetTooltip("Keep the other side"); }
            icon(dl, "flip", ImVec2(x + 6 * s, y + 4 * s), 16 * s, hov ? TEXT : DIM);
            chipRects_["flip"] = {f0.x, f0.y, f1.x, f1.y};
            if (hit) {
                json st = section(app, json{{"flip", true}});
                if (st.contains("note")) { app.say(st["note"].get<std::string>()); barNote_ = st["note"].get<std::string>(); }
            }
        }
        ImGui::BringWindowToDisplayFront(ImGui::GetCurrentWindow());
        ImGui::End();
        ImGui::PopStyleVar(2);
    }
    std::map<std::string, std::array<float, 4>> chipRects_;
    std::array<float, 4> boxRect_{0, 0, 0, 0};

    void chipClicked(App& app, const std::string& a) {
        if (a == "pick") {
            if (cut_.picking && cut_.on) { cut_.picking = false; setLit(app, Hit{}, false); changed(app); }
            else section(app, json{{"pick", true}});
            return;
        }
        json st = section(app, json{{"normal", a}});
        std::string nm = a;
        for (auto& c : CUT_NAMES) if (a == c[0]) nm = c[1];
        app.say(st.contains("note") ? st["note"].get<std::string>() : "Cut " + nm + ".");
        if (st.contains("note")) barNote_ = st["note"].get<std::string>();
    }

    // ============================================================ the scripted test (--section-test FILE.json)
    // Steps go through the window's own message queue, one message a frame, as a hand's mouse and keys arrive.
    json test_, testOut_ = json::object();
    size_t testStep_ = 0;
    bool testOn_ = false, testDone_ = false;
    double testWait_ = 0;
    std::deque<MSG> testMsgs_;
    POINT cursorWas_{};
    bool cursorSaved_ = false;
    std::string testWaitPart_;
    double testSettle_ = 0, testSeen_ = 0;
    int testWaitSpace_ = 0, testWaitSpaceN_ = 0;
    std::string testSeenVersion_;
    bool testWaitExact_ = false;
    struct SpaceRun { std::vector<unsigned char> data; unsigned long vendor = 0x256F, product = 0xC62E; int perFrame = 1, frames = 1; bool blocking = true; };
    std::deque<SpaceRun> testSpace_;

    bool testExclusive_ = true;            // "exclusive": false lets other mouse input in, as before (to show the difference)
    int testDropped_ = 0;                  // mouse messages kept out because the test did not post them
    static const WPARAM STRAY_CURSOR = 0x5A;

    void loadTest(const std::string& file) {
        std::ifstream f(wide(file), std::ios::binary);
        try { f >> test_; testOn_ = test_.is_object() && test_.contains("steps"); } catch (...) { testOn_ = false; }
        if (!testOn_) logLine("section test: could not read " + file);
        else testExclusive_ = test_.value("exclusive", true);
    }

    // "stray": [{after: k, msg: "move"|"leave"|"up", at: [x, y]}] on a click, dbl or drag step: an unmarked message put
    // after the step's k-th message, as the shared cursor's own input arrives in the middle of a press (to reproduce it)
    void addStrays(const json& st, size_t start) {
        if (!st.contains("stray")) return;
        std::vector<std::pair<size_t, MSG>> add;
        for (auto& sj : st["stray"]) {
            MSG msg{};
            std::string k = sj.value("msg", std::string("move"));
            // "cursor": the real cursor is taken to `at` (as another program moving it would) and the window is told
            // the mouse left, which is what Windows says then
            msg.message = k == "leave" || k == "cursor" ? WM_MOUSELEAVE : k == "up" ? WM_LBUTTONUP : WM_MOUSEMOVE;
            if (k == "cursor") msg.wParam = STRAY_CURSOR;
            json at = sj.value("at", json::array({0, 0}));
            msg.lParam = MAKELPARAM((int)at[0].get<double>(), (int)at[1].get<double>());
            add.push_back({start + sj.value("after", 0), msg});
        }
        std::sort(add.begin(), add.end(), [](auto& a, auto& b) { return a.first > b.first; });
        for (auto& [i, msg] : add) testMsgs_.insert(testMsgs_.begin() + (long long)std::min(i, testMsgs_.size()), msg);
    }

    bool resolvePoint(App& app, const json& p, double& x, double& y, std::string& why) {
        Cam C = camNow(app);
        if (isVec(p) || (p.is_array() && p.size() == 2)) {
            if (p.size() == 2) { x = p[0].get<double>(); y = p[1].get<double>(); return true; }
        }
        if (p.is_object() && isVec(p.value("world", json()))) { ImVec2 q = toScreen(C, jv(p["world"])); x = q.x; y = q.y; return true; }
        // {"report": ["panels", "corner", "ends", "+X"]}: a point the window's report holds now (another module's place)
        if (p.is_object() && p.contains("report") && p["report"].is_array()) {
            const json* j = &app.report;
            for (auto& k : p["report"]) {
                if (!k.is_string() || !j->is_object() || !j->contains(k.get<std::string>())) { j = nullptr; break; }
                j = &(*j)[k.get<std::string>()];
            }
            if (j && j->is_array() && j->size() >= 2 && (*j)[0].is_number() && (*j)[1].is_number()) {
                x = (*j)[0].get<double>();
                y = (*j)[1].get<double>();
                return true;
            }
        }
        if (p.is_object() && p.contains("body")) {
            BodyRef b = findBody(app, p["body"].get<std::string>());
            auto g = b.ok() ? geoOf(app, b) : nullptr;
            if (!g) { why = "no body " + p["body"].get<std::string>(); return false; }
            V3 mid = add3(scale3(add3(g->lo, g->hi), 0.5), offsetOf(app, b));
            V3 nearPt = isVec(p.value("near", json())) ? jv(p["near"]) : p.value("eye", false) ? add3(mid, C.eye, g->diag) : mid;
            Nearest h = nearestOnGeo(*g, sub3(nearPt, offsetOf(app, b)));
            // a hair out of the face along its normal, so the ray meets this face first
            V3 tn{g->tn[h.tri * 3], g->tn[h.tri * 3 + 1], g->tn[h.tri * 3 + 2]};
            ImVec2 q = toScreen(C, add3(add3(h.point, offsetOf(app, b)), tn, 0.01));
            x = q.x;
            y = q.y;
            return true;
        }
        if (p.is_string()) {
            std::string w = p.get<std::string>();
            if (w == "knob" && hot_.ok) { x = hot_.a.x; y = hot_.a.y; return true; }
            if (w == "tip" && hot_.ok && hot_.hasTip) { x = hot_.tip.x; y = hot_.tip.y; return true; }
            if (w == "ring" && hot_.ok) { x = hot_.ring[8].x; y = hot_.ring[8].y; return true; }
            if (w == "button") { x = (g_rects.button[0] + g_rects.button[2]) / 2; y = (g_rects.button[1] + g_rects.button[3]) / 2; return true; }
            if (w == "box") { x = (boxRect_[0] + boxRect_[2]) / 2; y = (boxRect_[1] + boxRect_[3]) / 2; return true; }
            if (w.rfind("chip:", 0) == 0 && chipRects_.count(w.substr(5))) {
                auto r = chipRects_[w.substr(5)];
                x = (r[0] + r[2]) / 2;
                y = (r[1] + r[3]) / 2;
                return true;
            }
            if (w == "empty") { x = 40 + app.state.covered.left; y = app.viewer->free().H * 0.5; return true; }
        }
        why = "cannot place " + p.dump();
        return false;
    }

    void post(UINT m, WPARAM w, double x, double y) {
        MSG msg{};
        msg.message = m;
        msg.wParam = m >= WM_MOUSEFIRST && m <= WM_MOUSELAST ? w | TEST_MARK : w;
        msg.lParam = MAKELPARAM((int)std::lround(x), (int)std::lround(y));
        testMsgs_.push_back(msg);
    }

    json record(App& app) {
        json st{{"section", cutState(app)}, {"view", app.viewer->viewJson()}, {"opening", app.state.opening}, {"text", app.state.text},
                {"highlighted", app.state.highlighted}, {"marks", (int)app.state.marks.size()}, {"lastClick", app.state.lastClick},
                {"handle", hot_.ok ? json{{"knob", {hot_.a.x, hot_.a.y}}, {"tip", hot_.hasTip ? json{hot_.tip.x, hot_.tip.y} : json()}} : json()},
                {"tag", tagWords_}, {"bar_note", barNote_}, {"lit_triangles", lit_.tris.size()},
                {"lastPush", {{"tx", lastPush_.tx}, {"ty", lastPush_.ty}, {"mm", lastPush_.mm}, {"arrowShare", lastPush_.L}, {"pxPerMm", lastPush_.k}}},
                {"lines", lines_->segs.size() / 6}, {"lines_ms", r3(linesMs_, 100)}, {"faces_ms", r3(geoMs_, 100)},
                {"frame_ms", r3(app.state.lastFrameMs, 100)}, {"mouse_kept_out", testDropped_}, {"space_events", app.viewer->spaceEvents}};
        Part* rp = app.state.part();
        st["part"] = rp ? json(rp->name) : json();
        st["exact"] = rp && !rp->shape.IsNull();            // the part's own STEP faces are in (not only its triangles)
        gp_Dir up = app.viewer->view->Camera()->Up();
        st["view"]["up"] = round3({up.X(), up.Y(), up.Z()}, 5);
        // the panels' own report of the faint globe and the corner axes, as last drawn (globe_window.py reads them)
        if (app.report.contains("panels") && app.report["panels"].is_object())
            for (const char* k : {"globe", "corner"}) if (app.report["panels"].contains(k)) st["panels"][k] = app.report["panels"][k];
        CURSORINFO ci{sizeof ci};               // which pointer Windows shows now (the crosshair while choosing)
        if (GetCursorInfo(&ci)) st["cursor"] = ci.hCursor == LoadCursorW(nullptr, IDC_CROSS) ? "crosshair" : ci.hCursor == LoadCursorW(nullptr, IDC_ARROW) ? "arrow" : "other";
        if (!dragCosts_.empty()) {
            std::vector<double> v = dragCosts_;
            std::sort(v.begin(), v.end());
            st["drag_module_ms"] = json{{"frames", v.size()}, {"median", r3(v[v.size() / 2], 100)}, {"worst", r3(v.back(), 100)}};
            dragCosts_.clear();
        }
        return st;
    }

    void writeTest(App& app) {
        std::string out = test_.value("out", std::string());
        if (out.empty()) return;
        std::ofstream f(wide(out), std::ios::binary);
        f << testOut_.dump(1);
        (void)app;
    }

    void runTest(App& app) {
        if (!testOn_ || testDone_) return;
        State& S = app.state;
        again(app);                               // keep frames coming while the test runs
        double now = nowSeconds();
        if (!testSpace_.empty()) {                // made-up 3D mouse reports, through the function WM_INPUT calls
            SpaceRun& r = testSpace_.front();
            for (int i = 0; i < r.perFrame; ++i)
                app.viewer->spaceMouse(r.vendor, r.product, r.data.data(), (unsigned)r.data.size());
            if (--r.frames <= 0) testSpace_.pop_front();
        }
        if (!testMsgs_.empty()) {
            MSG m = testMsgs_.front();
            testMsgs_.pop_front();
            bool mouse = m.message >= WM_MOUSEFIRST && m.message <= WM_MOUSELAST && m.message != WM_MOUSEWHEEL && (m.wParam & TEST_MARK);
            if (mouse) {                              // the real cursor goes where the made-up one is (ImGui reads it)
                if (!cursorSaved_) {
                    GetCursorPos(&cursorWas_);
                    cursorSaved_ = true;
                    // on top for the test, so the real cursor (which the panels read) is over this window and not
                    // another one; put back at the end
                    SetWindowPos(app.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
                }
                POINT sp{(short)LOWORD(m.lParam), (short)HIWORD(m.lParam)};
                ClientToScreen(app.hwnd, &sp);
                SetCursorPos(sp.x, sp.y);
                if (WindowFromPoint(sp) != app.hwnd) testOut_["cursor-not-over-window"] = (int)testOut_.value("cursor-not-over-window", 0) + 1;
            }
            if (m.message == WM_MOUSELEAVE && m.wParam == STRAY_CURSOR) {
                POINT sp{(short)LOWORD(m.lParam), (short)HIWORD(m.lParam)};
                ClientToScreen(app.hwnd, &sp);
                SetCursorPos(sp.x, sp.y);
                m.wParam = 0;
            }
            PostMessageW(app.hwnd, m.message, m.wParam, m.lParam);
            testWait_ = now + 0.05;
            return;
        }
        if (now < testWait_) return;
        for (auto& r : testSpace_) if (r.blocking) return;      // a "space" step's reports are still going out
        if (testWaitSpace_ > 0) {                  // the 3D mouse test (--space-test) runs beside this one
            if (app.viewer->spaceEvents < testWaitSpaceN_) return;
            testWaitSpace_ = 0;
        }
        if (!testWaitPart_.empty()) {
            Part* p = S.part();
            if (!S.shown || !p || p->name != testWaitPart_ || (testWaitExact_ && p->shape.IsNull())) { testSeen_ = now; return; }
            if (S.version != testSeenVersion_) { testSeenVersion_ = S.version; testSeen_ = now; return; }
            if (now - testSeen_ < testSettle_) return;
            testWaitPart_.clear();
        }
        const json& steps = test_["steps"];
        if (testStep_ >= steps.size()) {
            testDone_ = true;
            if (cursorSaved_) {
                SetCursorPos(cursorWas_.x, cursorWas_.y);
                SetWindowPos(app.hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
            }
            testOut_["done"] = true;
            testOut_["report"] = app.report;         // the window's report as it is at the end (--report is written earlier)
            writeTest(app);
            if (test_.value("quit", false)) PostMessageW(app.hwnd, WM_CLOSE, 0, 0);
            return;
        }
        json st = steps[testStep_++];
        std::string label = st.value("label", std::to_string(testStep_));
        double s = app.viewer->dpiScale;
        std::string why;
        double x = 0, y = 0;
        try {
            if (st.contains("waitFor")) {
                testWaitPart_ = st["waitFor"].get<std::string>();
                testSettle_ = st.value("settle", 3.0);
                testWaitExact_ = st.value("exact", false);       // also wait for the part's STEP faces (they come later)
                testSeenVersion_.clear();
                testSeen_ = now;
            }
            else if (st.contains("space")) {
                // {"space": {"data": [bytes of one HID report], "frames": n, "per_frame": k, "vendor": v, "product": p,
                // "beside": false}}: k reports a frame for n frames; the next steps wait for them unless "beside"
                const json& sp = st["space"];
                SpaceRun r;
                for (auto& b : sp.at("data")) r.data.push_back((unsigned char)b.get<int>());
                if (r.data.empty()) r.data.push_back(0);
                r.frames = std::max(1, sp.value("frames", 1));
                r.perFrame = std::max(1, sp.value("per_frame", 1));
                r.vendor = sp.value("vendor", 0x256FUL);
                r.product = sp.value("product", 0xC62EUL);
                r.blocking = !sp.value("beside", false);
                testSpace_.push_back(std::move(r));
            }
            else if (st.contains("minimize")) {
                // the test goes on once the window is restored (no frames are drawn while it is minimized);
                // {"minimize": {"data": [...]}} also sends that 3D mouse report once it is minimized
                ShowWindow(app.hwnd, SW_MINIMIZE);
                const json& mz = st["minimize"];
                if (mz.is_object() && mz.contains("data")) {
                    std::vector<unsigned char> d;
                    for (auto& b : mz["data"]) d.push_back((unsigned char)b.get<int>());
                    if (!d.empty()) app.viewer->spaceMouse(0x256F, 0xC62E, d.data(), (unsigned)d.size());
                }
            }
            else if (st.contains("focus")) {
                // {"focus": "lost"}: what the window gets when Alt+Tab (or a window that pops up) takes the keyboard
                SendMessageW(app.hwnd, WM_NCACTIVATE, FALSE, 0);
                SendMessageW(app.hwnd, WM_ACTIVATE, WA_INACTIVE, 0);
                SendMessageW(app.hwnd, WM_ACTIVATEAPP, FALSE, 0);
                SendMessageW(app.hwnd, WM_KILLFOCUS, 0, 0);
                testWait_ = now + 0.2;
            }
            else if (st.contains("wait")) testWait_ = now + st["wait"].get<double>();
            else if (st.contains("waitSpaceEvents")) { testWaitSpace_ = 2; testWaitSpaceN_ = st["waitSpaceEvents"].get<int>(); }
            else if (st.contains("key")) {
                std::string k = st["key"].get<std::string>();
                WPARAM vk = k == "ESC" ? VK_ESCAPE : k == "RIGHT" ? VK_RIGHT : k == "LEFT" ? VK_LEFT : k == "RETURN" ? VK_RETURN : (WPARAM)toupper((unsigned char)k[0]);
                post(WM_KEYDOWN, vk, 0, 0);
                post(WM_KEYUP, vk, 1, 0xC000);          // lParam 0xC0000001, as a keyboard's key-up: no second WM_CHAR
                testWait_ = now + 0.3;
            } else if (st.contains("type")) {
                for (char c : st["type"].get<std::string>()) post(WM_CHAR, (WPARAM)c, 0, 0);
                post(WM_KEYDOWN, VK_RETURN, 0, 0);
                post(WM_KEYUP, VK_RETURN, 1, 0xC000);
            } else if (st.contains("move")) {
                if (!resolvePoint(app, st["move"], x, y, why)) throw std::runtime_error(why);
                post(WM_MOUSEMOVE, 0, x, y);
                testOut_[label] = json{{"at", {x, y}}};
            } else if (st.contains("click") || st.contains("dbl")) {
                bool dbl = st.contains("dbl");
                if (!resolvePoint(app, dbl ? st["dbl"] : st["click"], x, y, why)) throw std::runtime_error(why);
                size_t start = testMsgs_.size();
                post(WM_MOUSEMOVE, 0, x, y);
                for (int i = 0; i < (dbl ? 2 : 1); ++i) {
                    post(WM_LBUTTONDOWN, MK_LBUTTON, x, y);
                    post(WM_LBUTTONUP, 0, x, y);
                }
                addStrays(st, start);
                testOut_[label] = json{{"at", {x, y}}};
                testWait_ = now + 0.5;
            } else if (st.contains("drag")) {
                const json& d = st["drag"];
                if (!resolvePoint(app, d["from"], x, y, why)) throw std::runtime_error(why);
                double tx, ty;
                if (d.contains("to")) { if (!resolvePoint(app, d["to"], tx, ty, why)) throw std::runtime_error(why); }    // to a point
                else { tx = x + d["by"][0].get<double>() * s; ty = y + d["by"][1].get<double>() * s; }
                int n = d.value("steps", 20);
                // "button": "middle" or "right" (default left); "shift": true holds Shift; "back": true goes out to the
                // end and back again before the release, so the press and the release are at the same place
                std::string b = d.value("button", std::string("left"));
                UINT down = b == "middle" ? WM_MBUTTONDOWN : b == "right" ? WM_RBUTTONDOWN : WM_LBUTTONDOWN;
                UINT up = b == "middle" ? WM_MBUTTONUP : b == "right" ? WM_RBUTTONUP : WM_LBUTTONUP;
                WPARAM mk = (b == "middle" ? MK_MBUTTON : b == "right" ? MK_RBUTTON : MK_LBUTTON) | (d.value("shift", false) ? MK_SHIFT : 0);
                bool back = d.value("back", false);
                // "button": "none" moves with no button held (no press, no release); "up": false keeps the button held
                // at the end (a hand cut off by focus loss: the release goes to another window)
                bool none = b == "none", letGo = d.value("up", true);
                if (none) mk = d.value("shift", false) ? MK_SHIFT : 0;
                size_t start = testMsgs_.size();
                post(WM_MOUSEMOVE, 0, x, y);
                if (!none) post(down, mk, x, y);
                for (int i = 1; i <= n; ++i) post(WM_MOUSEMOVE, mk, x + (tx - x) * i / n, y + (ty - y) * i / n);
                if (back) for (int i = n - 1; i >= 0; --i) post(WM_MOUSEMOVE, mk, x + (tx - x) * i / n, y + (ty - y) * i / n);
                double ux = back ? x : tx, uy = back ? y : ty;
                if (!none && letGo) post(up, mk & ~(WPARAM)(MK_LBUTTON | MK_MBUTTON | MK_RBUTTON), ux, uy);
                addStrays(st, start);
                testOut_[label] = json{{"from", {x, y}}, {"to", {tx, ty}}, {"up", {ux, uy}}, {"px", std::hypot(tx - x, ty - y)}, {"button", b}};
            } else if (st.contains("wheel")) {      // {"wheel": P, "notches": n}: the cursor to P, then n wheel notches
                if (!resolvePoint(app, st["wheel"], x, y, why)) throw std::runtime_error(why);
                post(WM_MOUSEMOVE, 0, x, y);
                POINT sp{(LONG)std::lround(x), (LONG)std::lround(y)};
                ClientToScreen(app.hwnd, &sp);         // a wheel message carries screen pixels
                int notches = st.value("notches", 1);
                for (int i = 0; i < std::abs(notches); ++i)
                    post(WM_MOUSEWHEEL, MAKEWPARAM(0, (WORD)(short)(notches > 0 ? WHEEL_DELTA : -WHEEL_DELTA)), sp.x, sp.y);
                testOut_[label] = json{{"at", {x, y}}, {"notches", notches}};
            } else if (st.contains("record")) {
                testOut_[st["record"].get<std::string>()] = record(app);
                writeTest(app);                         // kept on disk as it goes, in case the window is closed first
            } else if (st.contains("shot")) {
                app.requestShot(st["shot"].get<std::string>());
                testWait_ = now + 0.3;
            } else if (st.contains("cut")) {          // straight to the module, for setting up a measurement only
                testOut_[label] = section(app, st["cut"]);
            }
        } catch (const std::exception& ex) {
            testOut_[label + "-problem"] = ex.what();
            logLine(std::string("section test: ") + ex.what());
        }
    }

    // ============================================================ members
    App* app_ = nullptr;
    Cut cut_;
    PartData partData_;
    std::map<const void*, std::shared_ptr<SectionGeo>> geo_;
    std::future<std::map<const void*, std::shared_ptr<SectionGeo>>> pendingGeo_;
    std::vector<std::future<std::map<const void*, std::shared_ptr<SectionGeo>>>> retiredGeo_;
    double geoMs_ = 0, linesMs_ = 0;
    json pending_;
    bool hasPending_ = false;
    struct LastUp { double t = -1, x = 0, y = 0; std::string highlighted; std::vector<Mark> marks; } lastUp_;
    ImVec2 mouse_;
    bool mouseIn_ = false;
};
}

SectionRects sectionRects(const App&) { return g_rects; }

std::unique_ptr<Module> makeSectionModule() { return std::make_unique<Section>(); }
