// MODULE: caught (job D). The model reads the way the owner approved it in the browser window (prometheus/window/
// app.js and pm-gl.js), ported, not redesigned:
//  1. piece colours: cavity blue, core teal, side pieces by kind (sliders purple to pink, lifters indigo, ejectors
//     slate); touching pieces of one kind never share a shade; a piece keeps its shade across builds; red only for
//     caught steel (caught_geom.cpp: touching, assignColours);
//  2. the caught view (option C with A's stripes and B's lines): each lump faint red glass, diagonal red stripes on
//     the part's faces that hold it (caught_prs.cpp), thin red lines along and against the pull to where the part
//     is in the way, a numbered pin per issue. All of it follows the Issues switch; a lit issue (hovered, picked,
//     its row hovered, a way of it played) reads stronger and the others quieter;
//  3. name tags (the Labels switch): a isSmall pill per piece and the part with a thin leader, never on each other,
//     never on a panel (State::covered), drawn on ImGui's background list so the panels sit above;
//  4. hover cards on a body (and on the picked one);
//  5. a way played on the model: the view tool's show_way (whatever the Ways switch says), a chip the panels hover
//     (CaughtState::chipLump), and with Ways on the green arrows of the ways out.
// Words: with the Ways switch off nothing names an axis ("+X 20°") or an engine's way out; directions are said
// against the pull ("sideways, tilted 20° toward the pull"). With Ways on the browser's own words come back.
#include "common.h"
#include "app.h"
#include "bridge.h"
#include "caught_geom.h"
#include "caught_prs.h"
#include "mesh_prs.h"
#include "module.h"
#include "scene.h"
#include "section.h"
#include "timeline.h"
#include "viewer.h"

#include <Graphic3d_Camera.hxx>
#include <Prs3d_Drawer.hxx>
#include <Prs3d_LineAspect.hxx>
#include <Prs3d_ShadingAspect.hxx>
#include <StdSelect_ViewerSelector3d.hxx>
#include <gp_Trsf.hxx>
#include <imgui.h>
#include <GL/gl.h>

#include <filesystem>

using namespace caught;

namespace {

const char* WAY_HEX = "#1a9e4b";
const double PREV_CYCLE = 1.5;                 // seconds for one trip out (app.js PREV_CYCLE)

// The view draws into an sRGB frame buffer; when the panel layer is drawn with that conversion still on, a colour
// handed to ImGui comes out lighter than written. g_srgb is read from GL each frame, and colours are given in the
// space that brings them out as written (the browser's colours).
bool g_srgb = false;
int lin255(int c) {
    double x = c / 255.0;
    x = x <= 0.04045 ? x / 12.92 : std::pow((x + 0.055) / 1.055, 2.4);
    return (int)std::lround(x * 255);
}
ImU32 rgba(int r, int g, int b, double a) {
    if (g_srgb) { r = lin255(r); g = lin255(g); b = lin255(b); }
    return IM_COL32(r, g, b, (int)std::lround(clampd(a, 0, 1) * 255));
}
ImU32 hexA(const char* hex, double a) {
    unsigned r = 0, g = 0, b = 0;
    sscanf(hex + (hex[0] == '#'), "%02x%02x%02x", &r, &g, &b);
    return rgba(r, g, b, a);
}
ImU32 colA(const Quantity_Color& c, double a, double k = 1) {
    double r, g, b;
    c.Values(r, g, b, Quantity_TOC_sRGB);
    return rgba((int)std::lround(r * k * 255), (int)std::lround(g * k * 255), (int)std::lround(b * k * 255), a);
}
double smoothK(double a, double b, double x) { x = clampd((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }

struct Box { double x, y, w, h; };
bool overlaps(const Box& a, const Box& b, double mx, double my) {
    return a.x < b.x + b.w + mx && b.x < a.x + a.w + mx && a.y < b.y + b.h + my && b.y < a.y + a.h + my;
}

// one run of a card's words: its text, colour and weight
struct Run { std::string text; ImU32 col; bool bold = false; };
using Line = std::vector<Run>;

// what the module keeps for each part of the result
struct PartExtra {
    std::vector<occ::handle<StripePrs>> stripes;        // one per lump (null when nothing of the part holds it)
    std::vector<Hold> holds;                            // per lump
    std::vector<occ::handle<MeshPrs>> xray;             // per lump: its faint copy seen through what hides it
    occ::handle<MeshPrs> ghost;                         // the lump going out a way (made when first played)
    int ghostOf = -1;
    json check;                                         // the colour check for this part
    // the result these were built for: the part's and its lumps' AIS objects (held, so no later object can reuse
    // their addresses). The core shows a new result (Scene::install calls refresh, so shown()) before it calls
    // resultArrived, and then the lists above still belong to the old result.
    occ::handle<AIS_InteractiveObject> partPrs;
    std::vector<occ::handle<AIS_InteractiveObject>> lumpPrs;
    bool fits(const Part& p) const {
        if (partPrs != p.prs || lumpPrs.size() != p.caught.size() || stripes.size() != p.caught.size() || holds.size() != p.caught.size() ||
            xray.size() != p.caught.size()) return false;
        for (size_t i = 0; i < lumpPrs.size(); ++i) if (lumpPrs[i] != p.caught[i].prs) return false;
        return true;
    }
};

class Caught : public Module {
public:
    const char* name() const override { return "caught"; }

    void setup(App& app) override {
        ImGuiIO& io = ImGui::GetIO();
        regular_ = io.Fonts->Fonts.Size ? io.Fonts->Fonts[0] : nullptr;
        wchar_t win[MAX_PATH];
        GetWindowsDirectoryW(win, MAX_PATH);
        std::filesystem::path f = std::filesystem::path(win) / "Fonts" / "seguisb.ttf";        // Segoe UI Semibold
        if (std::filesystem::is_regular_file(f)) bold_ = io.Fonts->AddFontFromFileTTF(utf8(f.wstring()).c_str(), 15.0f);
        if (!bold_) bold_ = regular_;
        s_ = app.viewer->dpiScale;
        setStripePixels(8 * s_);
        auto t = app.opt.test.find("caught.stripe_break");
        watchStripePrograms(t != app.opt.test.end() && t->second != "0");
    }

    // ------------------------------------------------------------------------------------------- a new result
    void resultArrived(App& app) override {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        for (auto& x : extra_) {
            for (auto& s : x.stripes) if (!s.IsNull()) ctx->Remove(s, false);
            for (auto& s : x.xray) if (!s.IsNull()) ctx->Remove(s, false);
            if (!x.ghost.IsNull()) ctx->Remove(x.ghost, false);
        }
        extra_.assign(S.parts.size(), PartExtra{});
        json colours = json::array();
        double t0 = nowSeconds();
        for (size_t pi = 0; pi < S.parts.size(); ++pi) {
            Part& p = S.parts[pi];
            colourPart(app, p, extra_[pi]);
            colours.push_back(extra_[pi].check);
            buildCaught(app, p, extra_[pi]);
        }
        app.report["caught"]["colours"] = colours;
        app.report["caught"]["install_ms"] = std::round((nowSeconds() - t0) * 10000) / 10;
        // every part's draft block as read (drawn only while "draft" and no exact caught steel is drawn), for checks
        json drafts = json::array();
        for (size_t pi = 0; pi < S.parts.size(); ++pi) {
            Part& p = S.parts[pi];
            if (p.draftStatus.empty()) continue;
            json lumps = json::array();
            int exact = 0;
            for (size_t i = 0; i < p.caught.size(); ++i) {
                Lump& c = p.caught[i];
                if (!c.draft) { ++exact; continue; }
                auto& sp = extra_[pi].stripes[i];
                lumps.push_back({{"n", c.number}, {"name", c.label}, {"words", draftLabel(c, S.ways)}, {"mm3", c.mm3},
                                 {"mesh", c.boxed ? "a cube of its volume (no mesh came)" : c.meshUrl}, {"triangles", c.mesh ? (int)c.mesh->nT : 0},
                                 {"object", !c.prs.IsNull()}, {"stripes", sp.IsNull() ? 0 : (int)sp->triangles()},
                                 {"proposed", c.action.empty() ? json() : json(c.action)}, {"dir", c.action.empty() ? json() : json(round3(c.actionDir, 4))}});
            }
            drafts.push_back({{"part", p.name}, {"status", p.draftStatus}, {"drawn", p.draft}, {"checking", p.checking.empty() ? json() : json(p.checking)},
                              {"has_pull", p.hasPull}, {"draft_pull", p.hasDraftPull ? json(round3(p.draftPull, 4)) : json()},
                              {"grid_mm", p.draftGrid}, {"exact_lumps", exact}, {"lumps", lumps}});
        }
        app.report["caught"]["drafts"] = drafts;
        auto& sh = S.caught.showing;
        if (sh.on) {                       // the way being played must still exist in the new result, or it stops
            Lump* L = findLump(app, sh.lump);
            if (!L || sh.way > (int)L->ways.size()) sh = CaughtState::Showing{};
        }
        warmStripes(app);
        logPins_ = true;
        if (!testsDone_) { testsDone_ = true; applyTests(app); }
        app.report["caught"]["words_check"] = wordsCheck(app);
        app.scene->refresh();
    }

    // ------------------------------------------------------------------------------------------- the view tool
    bool viewKey(App& app, const std::string& key, const json& value, std::string& error) override {
        if (key != "show_way") return false;
        State& S = app.state;
        auto& sh = S.caught.showing;
        if (value.is_null() || (value.is_string() && value.get<std::string>() == "off") || (value.is_boolean() && !value.get<bool>())) {
            sh = CaughtState::Showing{};
            app.scene->refresh();
            return true;
        }
        Part* p = S.part();
        json who = value.is_object() ? (value.contains("issue") ? value["issue"] : value.value("lump", json())) : value;
        int li = -1;
        if (p) {
            if (who.is_number_integer()) { for (size_t i = 0; i < p->caught.size(); ++i) if (issueNo(*p, p->caught[i]) == who.get<int>()) li = (int)i; }
            else if (who.is_string()) li = lumpIndex(*p, who.get<std::string>());
        }
        if (li < 0) {
            std::string list;
            if (p) for (auto& c : p->caught) list += (list.empty() ? "" : ", ") + std::string("issue ") + std::to_string(issueNo(*p, c));
            error = "There is no issue \"" + (who.is_string() ? who.get<std::string>() : who.dump()) + "\" on " + (p ? p->name : std::string("screen")) +
                    ".\nIssues: " + (list.empty() ? std::string("none") : list) + ".";      // the browser's error and do
            return true;
        }
        Lump& c = p->caught[li];
        if (c.draft) {
            error = "Draft " + std::to_string(c.number) + " is from the quick draft" +
                    (c.action.empty() ? std::string(": it has no proved way out.") : ": it proposes a " + c.action + ", which is not a proved way out.") +
                    "\nAsk the engineer for the pull; once the exact engine has built it, its caught steel has proved ways to show.";
            return true;
        }
        int n = value.is_object() && value.contains("way") && value["way"].is_number() ? value["way"].get<int>() : 1;
        if (n < 1 || n > (int)c.ways.size()) {
            size_t k = c.ways.size();
            error = "Issue " + std::to_string(issueNo(*p, c)) + " has " +
                    (k ? std::to_string(k) + (k == 1 ? " proved way" : " proved ways") : std::string("no proved way out")) + "; there is no way " + std::to_string(n) + ".";
            return true;
        }
        bool hold = value.is_object() && value.value("hold", false);
        sh = CaughtState::Showing{true, true, hold, c.name, issueNo(*p, c), n, c.ways[n - 1].value("kind", std::string()), nowSeconds(), hold ? 0 : 1};
        showWayAsked_ = true;                      // the answer says so (addState)
        app.scene->refresh();
        app.dirty = true;
        return true;
    }

    void addState(App& app, json& st) override {
        State& S = app.state;
        auto& sh = S.caught.showing;
        json showing = sh.on && sh.agent ? json{{"issue", sh.issue}, {"lump", sh.lump}, {"way", sh.way}, {"kind", sh.kind}, {"hold", sh.hold}} : json();
        st["showing_way"] = showing;
        st["show_way"] = showing;                  // the view tool answers it as showing_way
        // the view answer's words, as the browser's (app.js viewCall), when this call asked for a way
        if (showWayAsked_ && sh.on && sh.agent)
            st["view_words"] = "Showing issue " + std::to_string(sh.issue) + " going out its way " + std::to_string(sh.way) +
                               (sh.hold ? ", until told to stop." : ", once.");
        showWayAsked_ = false;
        json col = json::array();
        for (auto& x : extra_) col.push_back(x.check);
        st["colours"] = col;
        st["hover"] = S.caught.hover.empty() ? json() : json(S.caught.hover);
        st["tags"] = tagsWhy_;
        st["words_check"] = wordsCheck(app);
        app.report["caught"]["words_check"] = st["words_check"];
    }

    // ------------------------------------------------------------------------------------------- looks on the bodies
    void shown(App& app) override {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        auto& sh = S.caught.showing;
        for (size_t pi = 0; pi < S.parts.size(); ++pi) {
            Part& p = S.parts[pi];
            // a result just put in, before resultArrived: the stripes and lines are still the old result's
            bool fit = pi < extra_.size() && extra_[pi].fits(p);
            // caught steel is the current part's only: with All parts on, the others sit quieter without it (app.js)
            bool visible = (int)pi == S.cur;
            for (size_t i = 0; i < p.caught.size(); ++i) {
                Lump& c = p.caught[i];
                if (!visible && !c.prs.IsNull() && ctx->IsDisplayed(c.prs)) ctx->Erase(c.prs, false);
                bool agentHere = sh.on && sh.agent && (int)pi == S.cur && sh.lump == c.name;
                bool hid = app.scene->hidden(p, c.name);
                // Issues off: only a lump the agent is showing stays (app.js sceneItems)
                if (!c.prs.IsNull() && visible && !S.issues && agentHere && !hid && !ctx->IsDisplayed(c.prs)) ctx->Display(c.prs, 0, 0, false);
                if (!fit) continue;
                // its faint copy goes with it (not on a section cut: there the lumps are solid, as the browser)
                if (auto& xr = extra_[pi].xray[i]; !xr.IsNull()) {
                    bool want = !c.prs.IsNull() && ctx->IsDisplayed(c.prs) && !S.section.on, has = ctx->IsDisplayed(xr);
                    if (want && !has) ctx->Display(xr, 0, -1, false);
                    else if (!want && has) ctx->Erase(xr, false);
                }
                auto& sp = extra_[pi].stripes[i];
                if (sp.IsNull()) continue;
                bool on = visible && (S.issues || agentHere) && !hid && !p.prs.IsNull() && ctx->IsDisplayed(p.prs);
                bool is = ctx->IsDisplayed(sp);
                if (on && !is) ctx->Display(sp, 0, -1, false);
                else if (!on && is) ctx->Erase(sp, false);
            }
        }
        applyLooks(app, true);
        // what the stripes are doing on the current part, for checks: triangles, shown, look, the program made
        if (Part* p = S.part(); p && (size_t)S.cur < extra_.size() && extra_[S.cur].fits(*p)) {
            json st = json::array();
            for (size_t i = 0; i < p->caught.size(); ++i) {
                auto& sp = extra_[S.cur].stripes[i];
                st.push_back({{"lump", p->caught[i].name}, {"triangles", sp.IsNull() ? 0 : (int)sp->triangles()},
                              {"shown", !sp.IsNull() && ctx->IsDisplayed(sp)}, {"look", sp.IsNull() ? -1 : sp->look()}});
            }
            app.report["caught"]["stripes"] = st;
            app.report["caught"]["stripe_program_ok"] = StripePrs::shaderOk;
        }
    }

    // ------------------------------------------------------------------------------------------- mouse
    bool input(App& app, const InputEvent& e) override {
        mouse_ = {(double)e.x, (double)e.y};
        if (e.kind == InputEvent::MouseMove) {
            if (!pressPin_.empty()) return true;
            return false;
        }
        if (e.kind == InputEvent::MouseDown && e.button == 0 && !e.shift && !e.ctrl) {
            std::string pin = pinAt(e.x, e.y);
            if (!pin.empty()) { pressPin_ = pin; pressAt_ = {(double)e.x, (double)e.y}; return true; }
        }
        if (e.kind == InputEvent::MouseUp && !pressPin_.empty()) {
            std::string pin = pressPin_;
            pressPin_.clear();
            if (pinAt(e.x, e.y) == pin) clickPin(app, pin);
            return true;
        }
        return false;
    }

    // ------------------------------------------------------------------------------------------- each frame
    void draw3d(App& app) override {
        State& S = app.state;
        Part* p = S.part();
        auto& sh = S.caught.showing;
        // a chip the panels hover plays its way, as resting on a chip does in the browser
        if (!S.caught.chipLump.empty() && S.ways) {
            if (!(sh.on && !sh.agent && sh.lump == S.caught.chipLump && sh.way == S.caught.chipWay)) {
                Lump* c = findLump(app, S.caught.chipLump);
                if (c && S.caught.chipWay >= 1 && S.caught.chipWay <= (int)c->ways.size())
                    sh = CaughtState::Showing{true, false, false, c->name, issueNo(*p, *c), S.caught.chipWay,
                                              c->ways[S.caught.chipWay - 1].value("kind", std::string()), nowSeconds(), 0};
            }
        } else if (sh.on && !sh.agent) sh = CaughtState::Showing{};
        // the ghost of the lump going out its way
        phase_ = -1;
        if (sh.on && p) {
            double cyc = (nowSeconds() - sh.t0) / PREV_CYCLE;
            if (sh.cycles > 0 && cyc >= sh.cycles) { sh = CaughtState::Showing{}; app.scene->refresh(); }
            else phase_ = cyc - std::floor(cyc);
        }
        if (!app.spinning)                                   // what is being played, for checks (--report)
            app.report["caught"]["showing"] = sh.on ? json{{"lump", sh.lump}, {"issue", sh.issue}, {"way", sh.way}, {"agent", sh.agent}, {"hold", sh.hold}} : json();
        placeGhost(app);
        if (!StripePrs::shaderOk && !plainStripes_) {               // a stripe program failed: plain tint, said
            plainStripes_ = true;
            app.problem("The stripe program could not be made; holding faces show a plain red tint. " + StripePrs::shaderProblem.substr(0, 300));
            app.report["caught"]["stripe_program_ok"] = false;
            for (auto& x : extra_) for (auto& sp : x.stripes) if (!sp.IsNull()) sp->setLook(sp->look());
            for (auto& w : warm_) w->setLook(w->look());
            app.viewer->view->Invalidate();
            app.dirty = true;
        }
        applyLooks(app, false);
        if (!warm_.empty() && ++warmFrames_ > 2) {               // the stripe programs are made: the specks go
            for (auto& w : warm_) app.viewer->ctx->Remove(w, false);
            warm_.clear();
        }
        // the slowest frame after the first result is shown (frames are timed by the core)
        if (S.shown && nowSeconds() - S.shownAt > 1.0) {
            slowest_ = std::max(slowest_, S.lastFrameMs);
            app.report["caught"]["slowest_frame_ms_after_first_second"] = std::round(slowest_ * 100) / 100;
        }
        if (phase_ >= 0) InvalidateRect(app.hwnd, nullptr, FALSE);      // keep frames coming while it plays
    }

    void drawPanels(App& app) override {
        State& S = app.state;
        Part* p = S.part();
        ImDrawList* dl = ImGui::GetBackgroundDrawList();
        g_srgb = glIsEnabled(0x8DB9) == GL_TRUE;         // GL_FRAMEBUFFER_SRGB
        RECT rc;
        GetClientRect(app.hwnd, &rc);
        W_ = rc.right - rc.left;
        H_ = rc.bottom - rc.top;
        cam_ = app.viewer->view->Camera();
        pins_.clear();
        tagBoxes_.clear();
        placedTags_.clear();
        wayLabels_.clear();
        if (!p || !S.shown) { S.caught.hover.clear(); return; }
        findHover(app);
        if (!S.section.on) drawIssueLines(app, *p, dl);
        if (!S.section.on) drawDraftMoves(app, *p, dl);
        pinSpots(app, *p);
        if (!app.spinning) {                                  // the balloons drawn this frame, with their numbers (--report)
            Box fb = freeBox(app);
            app.report["caught"]["free"] = {std::lround(fb.x), std::lround(fb.y), std::lround(fb.w), std::lround(fb.h)};
            json pins = json::array();
            for (auto& h : pins_) pins.push_back({{"lump", h.lump}, {"no", h.no}, {"at", {std::lround(h.x), std::lround(h.y)}}, {"r", std::round(h.r * 10) / 10}});
            app.report["caught"]["pins"] = pins;
        }
        if (logPins_ && !pins_.empty()) {                     // where the pins are, once per result (for click checks)
            logPins_ = false;
            std::string t = "caught pins:";
            for (auto& h : pins_) t += " " + h.lump + "@" + std::to_string(std::lround(h.x)) + "," + std::to_string(std::lround(h.y));
            logLine(t);
        }
        for (auto& b : wayLabels_) tagBoxes_.push_back(b);
        for (auto& h : pins_) tagBoxes_.push_back(Box{h.x - h.r - 2 * s_, h.y - h.r - 2 * s_, h.r * 2 + 4 * s_, h.r * 2 + 4 * s_});
        // joined with the other two jobs: the panels' issue list (not part of the covered space) and the section's cut
        // bar are drawn over this layer, so no tag goes under them
        if (S.panels.listX1 > S.panels.listX0)
            tagBoxes_.push_back(Box{S.panels.listX0, S.panels.listY0, S.panels.listX1 - S.panels.listX0, S.panels.listY1 - S.panels.listY0});
        SectionRects sr = sectionRects(app);
        if (sr.barShown) tagBoxes_.push_back(Box{sr.bar[0], sr.bar[1], sr.bar[2] - sr.bar[0], sr.bar[3] - sr.bar[1]});
        int nTags = 0;
        if (S.labels) nTags = drawTags(app, *p, dl);
        lastTags_ = nTags;
        drawPins(app, *p, dl);
        drawGhostPath(app, *p, dl);
        drawPickedArrow(app, *p, dl);
        drawCard(app, *p, dl);
        if (app.spinning) spinStats(app, nTags);
    }

private:
    // ------------------------------------------------------------------------------------------- colours
    void colourPart(App& app, Part& p, PartExtra& x) {
        State& S = app.state;
        std::vector<int> side, all;
        for (size_t i = 0; i < p.pieces.size(); ++i) { all.push_back((int)i); if (!half(p.pieces[i])) side.push_back((int)i); }
        double ms = 0, msAll = 0;
        auto touch = touching(p, side, &ms);
        auto& mem = colourMem_[S.session + "/" + p.name];
        Colouring col = assignColours(p, touch, mem);
        for (size_t i = 0; i < p.pieces.size(); ++i) {
            Piece& q = p.pieces[i];
            q.colour = hexColour(half(q) ? (q.role == "cavity" ? "#3d7be0" : "#14a394") : sideHex(q.role, col.slot[i]));
            if (col.slot[i] >= 0) q.slot = col.slot[i];
            auto m = occ::down_cast<MeshPrs>(q.prs);
            if (m.IsNull()) continue;
            m->setColour(q.colour);
            m->setSeeThrough(std::max(0.0, q.shownAlpha));      // its edges take the new colour too
        }
        // the check, by program: every pair of pieces that touch (the halves too) differs, nothing but caught is red
        auto every = touching(p, all, &msAll);
        json same = json::array(), pairs = json::array(), red = json::array();
        for (auto& e : every) {
            const Piece &a = p.pieces[e.a], &b = p.pieces[e.b];
            double ar, ag, ab, br, bg, bb;
            a.colour.Values(ar, ag, ab, Quantity_TOC_RGB);
            b.colour.Values(br, bg, bb, Quantity_TOC_RGB);
            bool eq = std::fabs(ar - br) < 1e-4 && std::fabs(ag - bg) < 1e-4 && std::fabs(ab - bb) < 1e-4;
            pairs.push_back(json::array({a.name, b.name, e.edge > 0 ? "edge " + fmt(e.edge) + " mm" : fmt(e.mm2) + " mm2"}));
            if (eq) same.push_back(json::array({a.name, b.name}));
        }
        for (auto& q : p.pieces) { std::string f = forbidden(q.colour); if (!f.empty()) red.push_back(json::array({q.name, f})); }
        json colours = json::object();
        for (auto& q : p.pieces) {
            double r, g, b;
            q.colour.Values(r, g, b, Quantity_TOC_sRGB);
            char h[8];
            snprintf(h, sizeof h, "#%02x%02x%02x", (int)std::lround(r * 255), (int)std::lround(g * 255), (int)std::lround(b * 255));
            colours[q.name] = h;
        }
        x.check = {{"part", p.name}, {"pieces", p.pieces.size()}, {"touching", pairs}, {"same_colour_touching", same}, {"red_or_green_pieces", red},
                   {"colours", colours}, {"kept", col.kept}, {"moved", col.moved}, {"clash", col.clash}, {"touch_ms", ms}, {"touch_all_ms", msAll}};
    }

    // ------------------------------------------------------------------------------------------- caught steel
    void buildCaught(App& app, Part& p, PartExtra& x) {
        auto& ctx = app.viewer->ctx;
        x.stripes.assign(p.caught.size(), nullptr);
        x.holds.assign(p.caught.size(), Hold{});
        x.xray.assign(p.caught.size(), nullptr);
        x.partPrs = p.prs;
        x.lumpPrs.clear();
        for (auto& c : p.caught) x.lumpPrs.push_back(c.prs);
        if (p.caught.empty()) return;
        // the lumps: faint red glass, red when picked (not the blue of a picked piece)
        for (size_t i = 0; i < p.caught.size(); ++i) {
            Lump& c = p.caught[i];
            if (c.prs.IsNull()) continue;
            Quantity_Color red = hexColour(c.noWay() ? "#7c1d18" : "#e5483f");
            // the lump itself stays in the model's layer, so solid steel in front hides it as it hides anything.
            // The browser then draws caught steel again, fainter, wherever something hides it (pm-gl.js step 6b,
            // depth test reversed). OpenCASCADE has no reversed depth test for one object, so a faint copy sits in
            // the top layer: seen alone where the lump is hidden, adding a little where it is in view.
            if (c.mesh) {
                occ::handle<MeshPrs> xr = new MeshPrs(c.mesh, red, red);
                xr->SetZLayer(Graphic3d_ZLayerId_Topmost);
                // no edges: full-strength lines drawn over steel were the red rings the browser does not show
                xr->Attributes()->LineAspect()->SetTypeOfLine(Aspect_TOL_EMPTY);
                xr->SynchronizeAspects();
                x.xray[i] = xr;
            }
            for (auto kind : {Prs3d_TypeOfHighlight_Selected, Prs3d_TypeOfHighlight_Dynamic}) {
                occ::handle<Prs3d_Drawer> d = new Prs3d_Drawer();
                d->Link(ctx->HighlightStyle(kind));
                d->SetMethod(Aspect_TOHM_COLOR);
                d->SetColor(red);
                d->SetTransparency(kind == Prs3d_TypeOfHighlight_Selected ? 0.55f : 0.65f);
                d->SetDisplayMode(0);
                // in the model's layer like the lump: solid steel in front hides a picked lump too (its faint copy,
                // stronger while it is lit, still shows it there)
                d->SetZLayer(Graphic3d_ZLayerId_Default);
                if (kind == Prs3d_TypeOfHighlight_Selected) c.prs->SetHilightAttributes(d); else c.prs->SetDynamicHilightAttributes(d);
            }
        }
        // option A: the part's faces that hold each lump
        Held held = heldBy(p);
        heldMs_ = held.ms;
        if (!held.own.empty() && p.body) {
            const MeshData& m = *p.body;
            V3 d = sub3(m.hi, m.lo);
            double push = std::sqrt(dot3(d, d)) * 1e-4;
            std::vector<std::vector<float>> tris(p.caught.size());
            for (size_t t = 0; t < m.nT; ++t) {
                int w = held.own[t];
                if (w < 0 || p.caught[w].draft) continue;            // a draft lump is striped itself (below)
                const float* q = &m.tri[t * 9];
                V3 n = unit3(cross3({q[3] - q[0], q[4] - q[1], q[5] - q[2]}, {q[6] - q[0], q[7] - q[1], q[8] - q[2]}));
                for (int k = 0; k < 9; ++k) tris[w].push_back(q[k] + (float)(n[k % 3] * push));
            }
            for (size_t i = 0; i < p.caught.size(); ++i)
                if (!tris[i].empty()) x.stripes[i] = new StripePrs(std::move(tris[i]), p.caught[i].noWay());
        }
        // the draft look (NEXT.md, the colour rules): a draft lump is only roughly where the steel is, so no face of
        // the part is striped for it; its own mesh carries the caught stripes instead, over its faint red glass
        for (size_t i = 0; i < p.caught.size(); ++i) {
            Lump& c = p.caught[i];
            if (!c.draft || !c.mesh || !c.mesh->nT) continue;
            const MeshData& m = *c.mesh;
            V3 d = sub3(m.hi, m.lo);
            double push = std::max(1e-3, std::sqrt(dot3(d, d)) * 2e-3);
            std::vector<float> t;
            t.reserve(m.tri.size());
            for (size_t k = 0; k < m.nT; ++k) {
                const float* q = &m.tri[k * 9];
                V3 n = unit3(cross3({q[3] - q[0], q[4] - q[1], q[5] - q[2]}, {q[6] - q[0], q[7] - q[1], q[8] - q[2]}));
                for (int j = 0; j < 9; ++j) t.push_back(q[j] + (float)(n[j % 3] * push));
            }
            x.stripes[i] = new StripePrs(std::move(t), false);
        }
        // option B: what holds each lump along the pull. A draft with no decided pull: along the draft's proposed
        // pull, lent to the part only for this (p.hasPull is never set from a draft)
        bool lend = useDraftPull(p);
        V3 kept = p.pull;
        if (lend) { p.hasPull = true; p.pull = p.draftPull; }
        for (size_t i = 0; i < p.caught.size(); ++i) x.holds[i] = holds(p, p.caught[i]);
        if (lend) { p.hasPull = false; p.pull = kept; }
    }

    // every look of the stripes drawn once, as an invisible speck, when the first result arrives: the GPU builds the
    // six small programs then, not on the first hover (that cost one frame of 0.7 s before)
    void warmStripes(App& app) {
        if (warmed_) return;
        Part* p = app.state.part();
        if (!p || !p->body) return;
        warmed_ = true;
        V3 c = meshCentre(*p->body);
        for (int look = 0; look < 3; ++look)
            for (bool none : {false, true}) {
                std::vector<float> t{(float)c[0], (float)c[1], (float)c[2], (float)c[0], (float)c[1], (float)c[2], (float)c[0], (float)c[1], (float)c[2]};
                occ::handle<StripePrs> w = new StripePrs(std::move(t), none);
                w->setLook(look);
                app.viewer->ctx->Display(w, 0, -1, false);
                warm_.push_back(w);
            }
        warmFrames_ = 0;
    }

    // which issue is lit: the one being played, else the hovered one (model or list), else the picked one
    std::string focus(App& app) {
        State& S = app.state;
        Part* p = S.part();
        if (!p) return {};
        auto& sh = S.caught.showing;
        if (sh.on) return sh.lump;
        auto isLump = [&](const std::string& n) { return !n.empty() && lumpIndex(*p, n) >= 0; };
        if (isLump(S.caught.listHover)) return S.caught.listHover;
        if (isLump(S.caught.hover)) return S.caught.hover;
        if (isLump(S.highlighted)) return S.highlighted;
        return {};
    }

    // the stripes' look and the lumps' glass, changed only when the lit issue or a switch changed
    void applyLooks(App& app, bool force) {
        State& S = app.state;
        std::string f = focus(app);
        std::string key = f + "|" + std::to_string(S.cur) + "|" + std::to_string(S.section.on) + "|" + std::to_string(S.issues) + "|" + S.highlighted;
        if (!force && key == looksKey_) return;
        looksKey_ = key;
        for (size_t pi = 0; pi < S.parts.size(); ++pi) {
            Part& p = S.parts[pi];
            bool cur = (int)pi == S.cur;
            bool fit = pi < extra_.size() && extra_[pi].fits(p);
            for (size_t i = 0; i < p.caught.size(); ++i) {
                Lump& c = p.caught[i];
                bool on = cur && f == c.name;
                int look = !cur || f.empty() ? 0 : on ? 1 : 2;
                if (fit) {
                    auto& sp = extra_[pi].stripes[i];
                    if (!sp.IsNull() && sp->look() != look) sp->setLook(look);
                }
                auto m = occ::down_cast<MeshPrs>(c.prs);
                if (m.IsNull()) continue;
                // faint glass, a little stronger when its issue is lit, solid on a section cut (app.js sceneItems)
                // the browser's 0.08 and 0.28 read fainter here (no fresnel rim on the glass): 0.18 and 0.4 read alike.
                // Where the lump is in view the faint copy adds to it, so the lump itself takes the rest: hidden it
                // reads xa (the browser's 6b has 0.16, lit 0.30), in view about 0.18 and 0.4 as before
                double alpha = S.section.on ? 1.0 : on ? 0.4 : 0.18;
                if (auto t = app.opt.test.find("caught.lump_alpha"); t != app.opt.test.end()) alpha = atof(t->second.c_str());
                double xa = on ? 0.30 : 0.14;
                auto xr = fit ? extra_[pi].xray[i] : occ::handle<MeshPrs>();
                if (!xr.IsNull() && !S.section.on) {
                    alpha = std::max(0.0, 1 - (1 - alpha) / (1 - xa));
                    xr->setSeeThrough(1 - xa);
                }
                m->setSeeThrough(1 - alpha);
            }
        }
        app.viewer->view->Invalidate();
    }

    Lump* findLump(App& app, const std::string& name) {
        Part* p = app.state.part();
        if (!p) return nullptr;
        int i = lumpIndex(*p, name);
        return i < 0 ? nullptr : &p->caught[i];
    }
    static int lumpIndex(const Part& p, const std::string& name) {
        for (size_t i = 0; i < p.caught.size(); ++i) if (p.caught[i].name == name) return (int)i;
        std::string s = name;
        for (auto& ch : s) ch = (char)tolower((unsigned char)ch);
        if (s.rfind("issue", 0) == 0) {
            int n = atoi(s.c_str() + 5);
            for (size_t i = 0; i < p.caught.size(); ++i) if (issueNo(p, p.caught[i]) == n) return (int)i;
        }
        return -1;
    }

    // ------------------------------------------------------------------------------------------- the ghost
    void placeGhost(App& app) {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        Part* p = S.part();
        auto& sh = S.caught.showing;
        for (size_t pi = 0; pi < extra_.size(); ++pi) {
            auto& x = extra_[pi];
            bool want = phase_ >= 0 && (int)pi == S.cur && p;
            int li = want ? lumpIndex(*p, sh.lump) : -1;
            if (li < 0 || app.scene->hidden(*p, p->caught[li].name)) want = false;
            if (!want) { if (!x.ghost.IsNull() && ctx->IsDisplayed(x.ghost)) ctx->Erase(x.ghost, false); continue; }
            Lump& c = p->caught[li];
            if (x.ghost.IsNull() || x.ghostOf != li) {
                if (!x.ghost.IsNull()) ctx->Remove(x.ghost, false);
                x.ghost = new MeshPrs(c.mesh, hexColour(WAY_HEX), hexColour(WAY_HEX));
                x.ghostOf = li;
                x.ghost->SetZLayer(Graphic3d_ZLayerId_Topmost);     // seen through the glass halves, as the lumps
            }
            double fade = 1 - smoothK(0.78, 1, phase_), go = smoothK(0, 0.62, phase_);
            if (fade <= 0.01) { if (ctx->IsDisplayed(x.ghost)) ctx->Erase(x.ghost, false); continue; }
            V3 off = previewOffset(*p, c, c.ways[sh.way - 1], go);
            gp_Trsf t;
            t.SetTranslation(gp_Vec(off[0], off[1], off[2]));
            if (!ctx->IsDisplayed(x.ghost)) ctx->Display(x.ghost, 0, -1, false);
            ctx->SetLocation(x.ghost, TopLoc_Location(t));
            x.ghost->setSeeThrough(1 - 0.6 * fade);
        }
    }

    // ------------------------------------------------------------------------------------------- screen helpers
    ImVec2 px(const V3& w) const {
        gp_Pnt n = cam_->Project(gp_Pnt(w[0], w[1], w[2]));
        return ImVec2((float)((n.X() + 1) / 2 * W_), (float)((1 - n.Y()) / 2 * H_));
    }
    // a direction on screen from a point: a fixed length, shorter when it points at or away from the eye
    ImVec2 screenStep(const ImVec2& from, const V3& dir, double len) const {
        gp_Dir D = cam_->Direction(), U = cam_->Up();
        gp_Dir R = D.Crossed(U);
        double dx = dir[0] * R.X() + dir[1] * R.Y() + dir[2] * R.Z(), dy = -(dir[0] * U.X() + dir[1] * U.Y() + dir[2] * U.Z());
        return ImVec2((float)(from.x + dx * len), (float)(from.y + dy * len));
    }
    double pxPerMm() const {                 // orthographic: the same everywhere
        return H_ / std::max(1e-9, cam_->ViewDimensions().Y());
    }
    void dashed(ImDrawList* dl, ImVec2 a, ImVec2 b, ImU32 col, float w, float on, float off) const {
        float dx = b.x - a.x, dy = b.y - a.y, L = std::sqrt(dx * dx + dy * dy);
        if (L < 1e-3f) return;
        dx /= L; dy /= L;
        for (float s = 0; s < L; s += on + off) {
            float e = std::min(L, s + on);
            dl->AddLine(ImVec2(a.x + dx * s, a.y + dy * s), ImVec2(a.x + dx * e, a.y + dy * e), col, w);
        }
    }
    ImFont* font(bool bold) const { return bold ? bold_ : regular_; }
    float textW(const std::string& t, float size, bool bold) const {
        ImFont* f = font(bold);
        return f ? f->CalcTextSizeA(size, FLT_MAX, 0, t.c_str()).x : (float)t.size() * size * 0.5f;
    }
    // the space the panels leave free
    Box freeBox(App& app) const {
        auto& c = app.state.covered;
        return Box{c.left, c.top, W_ - c.left - c.right, H_ - c.top - c.bottom};
    }

    // ------------------------------------------------------------------------------------------- B's lines, ways out
    void drawIssueLines(App& app, Part& p, ImDrawList* dl) {
        State& S = app.state;
        size_t pi = (size_t)S.cur;
        if (!(p.hasPull || useDraftPull(p)) || p.caught.empty() || pi >= extra_.size() || !extra_[pi].fits(p)) return;
        auto& sh = S.caught.showing;
        bool agent = sh.on && sh.agent;
        if (!S.issues && !agent) return;
        std::string lit = focus(app);
        double s = s_, mmpx = pxPerMm(), R = envR(p);
        for (size_t i = 0; i < p.caught.size(); ++i) {
            Lump& c = p.caught[i];
            if (app.scene->hidden(p, c.name) || !c.mesh) continue;
            if (!S.issues && c.name != sh.lump) continue;
            bool on = lit == c.name, quiet = !lit.empty() && !on;
            ImVec2 cs = px(lumpAt(c));
            const char* red = c.noWay() ? "#7c1d18" : "#e5483f";
            V3 ext = sub3(c.mesh->hi, c.mesh->lo);
            double sz = std::max({ext[0], ext[1], ext[2]}) * mmpx / s, k = clampd(0.55 + sz / 120, 0.6, 1);
            for (auto& x : extra_[pi].holds[i].dirs) {
                std::vector<const Ray*> rays;
                if (on) for (auto& r : x.rays) rays.push_back(&r); else rays.push_back(&x.rest);
                for (auto* r : rays) {
                    ImVec2 a = px(r->from), z = px(add3(r->from, x.d, r->hit ? r->t : std::min(r->t, R * 0.8)));
                    double op = on ? (r->hit ? 0.75 : 0.25) : quiet ? 0.08 : (r->hit ? 0.32 : 0.12);
                    float w = (float)((on ? 1.2 : 1.0) * s);
                    if (r->hit) dl->AddLine(a, z, hexA(red, op), w);
                    else dashed(dl, a, z, hexA(red, op), w, (float)(2 * s), (float)(3 * s));
                    if (r->hit) {                       // where the part stops it: a short bar across the line
                        float dx = z.x - a.x, dy = z.y - a.y, l = std::sqrt(dx * dx + dy * dy);
                        if (l > 3 * s) {
                            float nx = (float)(-dy / l * 4 * s), ny = (float)(dx / l * 4 * s);
                            dl->AddLine(ImVec2(z.x - nx, z.y - ny), ImVec2(z.x + nx, z.y + ny), hexA(red, std::min(1.0, op + 0.2)), (float)((on ? 1.8 : 1.4) * s));
                        } else dl->AddCircleFilled(z, (float)(1.8 * s), hexA(red, op));
                    }
                }
            }
            for (size_t wi = 0; wi < c.ways.size(); ++wi) {
                bool agentThis = agent && sh.lump == c.name && sh.way == (int)wi + 1;
                if (!S.ways && !agentThis) continue;          // Ways off: no engine answer on screen, unless the agent shows one
                if (wi && !on) continue;
                const json& w = c.ways[wi];
                V3 d = w.contains("dir") && w["dir"].is_array() ? unit3({w["dir"][0].get<double>(), w["dir"][1].get<double>(), w["dir"][2].get<double>()}) : V3{0, 0, 1};
                bool lifter = w.value("kind", std::string()) == "lifter";
                ImVec2 a1 = screenStep(cs, d, (lifter ? 26 : 58) * k * s);
                std::vector<ImVec2> pts{cs, a1};
                if (lifter) pts.push_back(screenStep(a1, outDir(p, w), 44 * k * s));
                ImVec2 e = pts.back();
                if (std::hypot(e.x - cs.x, e.y - cs.y) < 8 * s) continue;      // pointing at the eye
                wayArrow(dl, pts, on ? 1 : 0.8, on ? (wi ? 0.6 : 1) : quiet ? 0.15 : 0.55);
                if (on && S.ways) {
                    std::string t = wayText(p, w) + (w.contains("whole") && w["whole"] == false ? " (part of it)" : "");
                    outlinedText(dl, ImVec2(e.x + 8 * (float)s, e.y - 7 * (float)s), t, hexA("#137a39", 1), (float)(11 * s), true);
                    wayLabels_.push_back(Box{e.x + 8 * s, e.y - 7 * s, textW(t, (float)(11 * s), true), 14 * s});
                }
            }
        }
    }
    // the quick draft's lumps have no decided pull; their lines go along the draft's own pull instead
    static bool useDraftPull(const Part& p) { return !p.hasPull && p.draft && p.hasDraftPull; }

    // the quick draft's proposed move for each lump: a thin dashed arrow from the lump's point along the move, in the
    // colour the window already gives a proposal (a guessed piece's "proposed by the engine"), labelled with its kind.
    // Never the green arrow of a proved way out, and never put in the lump's ways.
    void drawDraftMoves(App& app, Part& p, ImDrawList* dl) {
        State& S = app.state;
        if (!S.issues || !p.draft) return;
        std::string lit = focus(app);
        float s = (float)s_;
        double mmpx = pxPerMm();
        json drawn = json::array();
        for (auto& c : p.caught) {
            if (!c.draft || c.action.empty() || app.scene->hidden(p, c.name)) continue;
            bool on = lit == c.name, quiet = !lit.empty() && !on;
            double op = on ? 1 : quiet ? 0.35 : 0.85;
            double sz = 0;
            if (c.mesh) { V3 ext = sub3(c.mesh->hi, c.mesh->lo); sz = std::max({ext[0], ext[1], ext[2]}) * mmpx / s; }
            double k = clampd(0.55 + sz / 120, 0.6, 1);
            ImVec2 a = px(lumpAt(c)), e = screenStep(a, c.actionDir, (c.action == "lifter" ? 44 : 58) * k * s);
            float dx = e.x - a.x, dy = e.y - a.y, l = std::sqrt(dx * dx + dy * dy);
            if (l < 8 * s) { drawn.push_back({{"lump", c.name}, {"drawn", false}, {"why", "points at the eye"}}); continue; }
            float ux = dx / l, uy = dy / l;
            ImU32 col = hexA("#b7791f", op), under = rgba(255, 255, 255, 0.8 * op);
            dl->AddLine(a, e, under, 4 * s);
            dashed(dl, a, ImVec2(e.x - ux * 3 * s, e.y - uy * 3 * s), col, 1.8f * s, 5 * s, 3 * s);
            ImVec2 head[3] = {ImVec2(e.x - ux * 10 * s - uy * 5.5f * s, e.y - uy * 10 * s + ux * 5.5f * s), e,
                              ImVec2(e.x - ux * 10 * s + uy * 5.5f * s, e.y - uy * 10 * s - ux * 5.5f * s)};
            dl->AddPolyline(head, 3, under, 0, 4.5f * s);
            dl->AddPolyline(head, 3, col, 0, 1.8f * s);
            std::string t = c.action + "?";
            if (S.ways) t = "proposed " + c.action + " " + dirText(c.actionDir);
            ImVec2 ta(e.x + ux * 6 * s + (ux < -0.3f ? -textW(t, 11 * s, true) - 6 * s : 3 * s), e.y + uy * 6 * s - 7 * s);
            outlinedText(dl, ta, t, hexA("#b7791f", std::max(op, 0.6)), 11 * s, true);
            wayLabels_.push_back(Box{ta.x, ta.y, textW(t, 11 * s, true), 14 * s});
            drawn.push_back({{"lump", c.name}, {"drawn", true}, {"from", {std::lround(a.x), std::lround(a.y)}}, {"to", {std::lround(e.x), std::lround(e.y)}}, {"label", t}});
        }
        if (!app.spinning) app.report["caught"]["draft_moves"] = drawn;
    }

    void wayArrow(ImDrawList* dl, const std::vector<ImVec2>& pts, double k, double op) {
        float s = (float)s_;
        ImVec2 a = pts[pts.size() - 2], b = pts.back();
        float dx = b.x - a.x, dy = b.y - a.y, l = std::max(1e-3f, std::sqrt(dx * dx + dy * dy)), ux = dx / l, uy = dy / l;
        float hl = (float)(12 * k) * s, hw = (float)(7.5 * k) * s;
        ImVec2 bb(b.x - ux * hl, b.y - uy * hl);
        std::vector<ImVec2> sh(pts.begin(), pts.end() - 1);
        sh.push_back(bb);
        dl->AddPolyline(sh.data(), (int)sh.size(), hexA(WAY_HEX, op), ImDrawFlags_RoundCornersAll, (float)(6.5 * k) * s);
        dl->AddPolyline(sh.data(), (int)sh.size(), rgba(255, 255, 255, op), ImDrawFlags_RoundCornersAll, (float)(3.2 * k) * s);
        ImVec2 p1(bb.x - uy * hw, bb.y + ux * hw), p2(bb.x + uy * hw, bb.y - ux * hw);
        dl->AddTriangleFilled(b, p1, p2, rgba(255, 255, 255, op));
        dl->AddTriangle(b, p1, p2, hexA(WAY_HEX, op), 2 * s);
    }
    void outlinedText(ImDrawList* dl, ImVec2 at, const std::string& t, ImU32 col, float size, bool bold) {
        ImFont* f = font(bold);
        ImU32 white = IM_COL32(255, 255, 255, 230);
        float o = 1.3f * (float)s_;
        for (auto d : {ImVec2(-o, 0), ImVec2(o, 0), ImVec2(0, -o), ImVec2(0, o), ImVec2(-o, -o), ImVec2(o, o), ImVec2(-o, o), ImVec2(o, -o)})
            dl->AddText(f, size, ImVec2(at.x + d.x, at.y + d.y), white, t.c_str());
        dl->AddText(f, size, at, col, t.c_str());
    }

    // ------------------------------------------------------------------------------------------- C's pins
    struct Pin { double x, y, r; std::string lump; bool isSmall, none; int no; };
    void pinSpots(App& app, Part& p) {
        State& S = app.state;
        if (!S.issues) return;
        for (auto& c : p.caught) {
            if (app.scene->hidden(p, c.name)) continue;
            ImVec2 a = px(lumpAt(c));
            bool isSmall = tiny(p, c);
            pins_.push_back(Pin{a.x, a.y, (isSmall ? 6.5 : 9.5) * s_, c.name, isSmall, c.noWay(), issueNo(p, c)});
        }
    }
    std::string pinAt(int x, int y) const {
        for (int i = (int)pins_.size() - 1; i >= 0; --i)
            if (std::hypot(x - pins_[i].x, y - pins_[i].y) <= pins_[i].r + 3 * s_) return pins_[i].lump;
        return {};
    }
    void drawPins(App& app, Part&, ImDrawList* dl) {
        std::string lit = focus(app);
        float s = (float)s_;
        for (auto& h : pins_) {
            ImVec2 a((float)h.x, (float)h.y);
            const char* col = h.none ? "#7c1d18" : "#e5483f";
            float r = (float)h.r;
            if (lit == h.lump) {
                if (h.none) dl->AddRect(ImVec2(a.x - r - 5 * s, a.y - r - 5 * s), ImVec2(a.x + r + 5 * s, a.y + r + 5 * s), hexA(col, 0.45), 5 * s, 0, 1.6f * s);
                else dl->AddCircle(a, r + 5 * s, hexA(col, 0.45), 0, 1.6f * s);
            }
            ImU32 fill = h.isSmall ? IM_COL32(255, 255, 255, 255) : hexA(col, 1), stroke = h.isSmall ? hexA(col, 1) : IM_COL32(255, 255, 255, 255);
            float sw = (h.isSmall ? 1.6f : 1.8f) * s;
            if (h.none) {
                dl->AddRectFilled(ImVec2(a.x - r, a.y - r), ImVec2(a.x + r, a.y + r), fill, 3 * s);
                dl->AddRect(ImVec2(a.x - r, a.y - r), ImVec2(a.x + r, a.y + r), stroke, 3 * s, 0, sw);
            } else {
                dl->AddCircleFilled(a, r, fill, 24);
                dl->AddCircle(a, r, stroke, 24, sw);
            }
            std::string t = std::to_string(h.no);
            float size = (h.isSmall ? 9.f : 11.f) * s;
            ImVec2 ts = bold_ ? bold_->CalcTextSizeA(size, FLT_MAX, 0, t.c_str()) : ImVec2(size * 0.5f, size);
            dl->AddText(bold_, size, ImVec2(a.x - ts.x / 2, a.y - ts.y / 2), h.isSmall ? hexA(col, 1) : IM_COL32(255, 255, 255, 255), t.c_str());
        }
    }
    void clickPin(App& app, const std::string& lump) {
        State& S = app.state;
        Part* p = S.part();
        int li = p ? lumpIndex(*p, lump) : -1;
        if (li < 0) return;
        Lump& c = p->caught[li];
        app.scene->highlight(S.highlighted == c.name ? std::string() : c.name);
        if (!S.highlighted.empty()) app.say(draftWords(c));
        json rec{{"seq", ++S.clickSeq}, {"part", p->name}, {"kind", "caught"}, {"name", c.name}, {"point", round3(lumpAt(c), 4)},
                 {"normal", {0, 0, 0}}, {"face", nullptr}, {"tri", -1}, {"onCut", false}, {"onPin", true}, {"opening", S.opening}};
        if (c.draft) { rec["draft"] = true; rec["n"] = c.number; rec["draft_name"] = c.label; }
        S.lastClick = rec;
        app.bridge->post("/bridge/click", rec);
        app.scene->refresh();
        app.dirty = true;
    }

    // ------------------------------------------------------------------------------------------- name tags
    std::string pieceDir(App& app, const Part& p, const Piece& q, const char* sepAxis, const char* sepWords) {
        return app.state.ways ? movesAxis(q, sepAxis) : movesWords(q, p.pull, p.hasPull, sepWords);
    }
    int drawTags(App& app, Part& p, ImDrawList* dl) {
        State& S = app.state;
        float s = (float)s_;
        Box fb = freeBox(app);
        struct T { int k; std::string text; ImVec2 at; Quantity_Color col; bool part, guess; };
        std::vector<T> list;
        std::string sel = S.highlighted, hov = S.caught.hover;
        auto& ctx = app.viewer->ctx;
        if (!p.prs.IsNull() && ctx->IsDisplayed(p.prs) && p.body) {
            std::string t = p.name + (p.hasPull ? " \xC2\xB7 " + (S.ways ? "pull " + dirText(p.pull) : pullWords(p.pull)) : p.draft ? std::string(" \xC2\xB7 draft") : std::string());
            list.push_back(T{(sel == p.name || hov == p.name) ? 0 : 3, t, px(meshCentre(*p.body)), hexColour("#59616b"), true, false});
        }
        for (size_t i = 0; i < p.pieces.size(); ++i) {
            Piece& q = p.pieces[i];
            if (q.prs.IsNull() || !ctx->IsDisplayed(q.prs) || !q.mesh) continue;
            V3 off = offsetAt(q, pieceU(p, (int)i, S.opening));
            std::string t = q.name + " \xC2\xB7 " + pieceDir(app, p, q, " \xE2\x86\x92 ", " then ") + (q.hasStep ? " \xC2\xB7 step " + std::to_string(q.step) : std::string());
            list.push_back(T{(sel == q.name || hov == q.name) ? 0 : 2, t, px(add3(meshCentre(*q.mesh), off)), q.colour, false, q.by == "guess"});
        }
        std::stable_sort(list.begin(), list.end(), [](const T& a, const T& b) { return a.k < b.k; });
        float fs = 11.f * s, h = 20 * s;
        int drawn = 0;
        tagsWhy_ = json::array();
        // every tag's point (its dot) is kept clear of the other tags' pills where a spot allows it, and the pills are
        // drawn after every leader and dot, so no leader or dot runs across a tag's words
        std::vector<Box> dots;
        for (auto& t : list) dots.push_back(Box{t.at.x - 4 * s, t.at.y - 4 * s, 8 * s, 8 * s});
        struct Placed { size_t i; Box spot; };
        std::vector<Placed> placed;
        for (size_t ti = 0; ti < list.size(); ++ti) {
            auto& t = list[ti];
            json why{{"tag", t.text}, {"at", {std::lround(t.at.x), std::lround(t.at.y)}}};
            if (t.at.x < fb.x + 2 * s || t.at.x > fb.x + fb.w - 4 * s || t.at.y < fb.y + 6 * s || t.at.y > fb.y + fb.h) { why["left_out"] = "its point is off the free space"; tagsWhy_.push_back(why); continue; }
            float w = textW(t.text, fs, true) + 24 * s;
            // the browser's six spots, then two further out below (the native anchors are the pieces' middles, which
            // crowd more than the browser's visible points do)
            float tries[8][2] = {{16, -34}, {-1, -34}, {16, 14}, {-1, 14}, {22, -58}, {-2, -58}, {22, 40}, {-2, 40}};
            bool found = false;
            Box spot{};
            for (int strict = 1; strict >= 0 && !found; --strict)        // first keeping off the other dots, then not
                for (auto& tr : tries) {
                    double ox = tr[0] == -1 ? -16 * s - w : tr[0] == -2 ? -22 * s - w : tr[0] * s;
                    Box r{t.at.x + ox, t.at.y + tr[1] * s, w, h};
                    double right = r.y < fb.y + 92 * s ? fb.x + fb.w - 96 * s : fb.x + fb.w - 6 * s;
                    if (r.x < fb.x + 2 * s || r.x + w > right || r.y < fb.y + 6 * s || r.y + h > fb.y + fb.h) continue;
                    bool hit = false;
                    for (auto& o : tagBoxes_) if (overlaps(r, o, 4 * s, 3 * s)) { hit = true; break; }
                    if (!hit && strict)
                        for (size_t di = 0; di < dots.size() && !hit; ++di) if (di != ti && overlaps(r, dots[di], 0, 0)) hit = true;
                    if (!hit) { spot = r; found = true; break; }
                }
            if (!found) { why["left_out"] = "no free spot beside it"; tagsWhy_.push_back(why); continue; }
            why["box"] = {std::lround(spot.x), std::lround(spot.y), std::lround(spot.w), std::lround(spot.h)};
            bool onDot = false;
            for (size_t di = 0; di < dots.size(); ++di) if (di != ti && overlaps(spot, dots[di], 0, 0)) onDot = true;
            if (onDot) why["over_a_dot"] = true;
            tagsWhy_.push_back(why);
            tagBoxes_.push_back(spot);
            ++drawn;
            placedTags_.push_back(spot);
            placed.push_back(Placed{ti, spot});
        }
        for (auto& pl : placed) {                               // leaders and dots under every pill
            auto& t = list[pl.i];
            Box spot = pl.spot;
            float ex = (float)(spot.x < t.at.x ? spot.x + spot.w - 6 * s : spot.x + 6 * s), ey = (float)(spot.y < t.at.y ? spot.y + spot.h : spot.y);
            dl->AddLine(t.at, ImVec2(ex, ey), rgba(0x1f, 0x29, 0x33, 0.55), 1 * s);
            dl->AddCircleFilled(t.at, 2.6f * s, IM_COL32(255, 255, 255, 255), 12);
            dl->AddCircleFilled(t.at, 2.0f * s, colA(t.col, 1), 12);
        }
        for (auto& pl : placed) {                               // then the pills
            auto& t = list[pl.i];
            Box spot = pl.spot;
            ImU32 col = colA(t.col, 1);
            ImVec2 a((float)spot.x, (float)spot.y), b((float)(spot.x + spot.w), (float)(spot.y + spot.h));
            dl->AddRectFilled(a, b, IM_COL32(255, 255, 255, 242), 10 * s);
            if (t.guess) dashedRoundRect(dl, a, b, col, 1.2f * s);
            else dl->AddRect(a, b, col, 10 * s, 0, 1.2f * s);
            dl->AddCircleFilled(ImVec2(a.x + 10 * s, a.y + h / 2), 3.5f * s, col, 12);
            ImVec2 ts = bold_ ? bold_->CalcTextSizeA(fs, FLT_MAX, 0, t.text.c_str()) : ImVec2(0, fs);
            dl->AddText(bold_, fs, ImVec2(a.x + 18 * s, a.y + (h - ts.y) / 2), rgba(0x1f, 0x29, 0x33, 1), t.text.c_str());
        }
        if (!app.spinning) app.report["caught"]["tags"] = tagsWhy_;
        return drawn;
    }
    void dashedRoundRect(ImDrawList* dl, ImVec2 a, ImVec2 b, ImU32 col, float w) {
        // a proposal's tag (app.js stroke-dasharray 3 2): dashes along the straight sides, the round ends drawn whole
        float s = (float)s_, r = (b.y - a.y) / 2;
        dashed(dl, ImVec2(a.x + r, a.y), ImVec2(b.x - r, a.y), col, w, 3 * s, 2 * s);
        dashed(dl, ImVec2(a.x + r, b.y), ImVec2(b.x - r, b.y), col, w, 3 * s, 2 * s);
        dl->PathArcTo(ImVec2(a.x + r, a.y + r), r, 3.14159265f * 0.5f, 3.14159265f * 1.5f, 10);
        dl->PathStroke(col, 0, w);
        dl->PathArcTo(ImVec2(b.x - r, a.y + r), r, -3.14159265f * 0.5f, 3.14159265f * 0.5f, 10);
        dl->PathStroke(col, 0, w);
    }

    // ------------------------------------------------------------------------------------------- the ghost's path
    void drawGhostPath(App& app, Part& p, ImDrawList* dl) {
        auto& sh = app.state.caught.showing;
        if (phase_ < 0) return;
        int li = lumpIndex(p, sh.lump);
        if (li < 0 || app.scene->hidden(p, p.caught[li].name)) return;
        Lump& c = p.caught[li];
        V3 at = lumpAt(c);
        std::vector<ImVec2> pts;
        for (int q = 0; q <= 12; ++q) pts.push_back(px(add3(at, previewOffset(p, c, c.ways[sh.way - 1], smoothK(0, 0.62, phase_) * q / 12))));
        float s = (float)s_;
        dl->AddPolyline(pts.data(), (int)pts.size(), rgba(255, 255, 255, 0.8), 0, 4 * s);
        for (size_t i = 1; i < pts.size(); ++i) dashed(dl, pts[i - 1], pts[i], hexA(WAY_HEX, 1), 2 * s, 4 * s, 3 * s);
    }

    // the picked or hovered piece: an arrow of its moves; the part: its pull (app.js drawOverlay)
    void drawPickedArrow(App& app, Part& p, ImDrawList* dl) {
        State& S = app.state;
        std::string b = !S.highlighted.empty() ? S.highlighted : S.caught.hover;
        if (b.empty() || phase_ >= 0) return;
        float s = (float)s_;
        auto arrow = [&](std::vector<ImVec2> pts, ImU32 col, const char* label) {
            ImVec2 a = pts[pts.size() - 2], e = pts.back();
            float dx = e.x - a.x, dy = e.y - a.y, l = std::max(1e-3f, std::sqrt(dx * dx + dy * dy)), ux = dx / l, uy = dy / l;
            std::vector<ImVec2> head{ImVec2(e.x - ux * 9 * s - uy * 5 * s, e.y - uy * 9 * s + ux * 5 * s), e, ImVec2(e.x - ux * 9 * s + uy * 5 * s, e.y - uy * 9 * s - ux * 5 * s)};
            for (auto [c, w] : {std::pair<ImU32, float>{rgba(255, 255, 255, 0.9), 5 * s}, {col, 2.2f * s}}) {
                dl->AddPolyline(pts.data(), (int)pts.size(), c, 0, w);
                dl->AddPolyline(head.data(), 3, c, 0, w);
            }
            if (label) outlinedText(dl, ImVec2(e.x + ux * 6 * s + 3 * s, e.y + uy * 6 * s - 6 * s), label, col, 11 * s, true);
        };
        for (size_t i = 0; i < p.pieces.size(); ++i) {
            Piece& q = p.pieces[i];
            if (q.name != b || !q.mesh || q.moves.empty() || q.prs.IsNull() || !app.viewer->ctx->IsDisplayed(q.prs)) continue;
            ImVec2 c0 = px(add3(meshCentre(*q.mesh), offsetAt(q, pieceU(p, (int)i, S.opening))));
            std::vector<ImVec2> pts{c0};
            for (size_t m = 0; m < q.moves.size(); ++m) pts.push_back(screenStep(pts.back(), q.moves[m].dir, (q.moves.size() > 1 && m == 0 ? 22 : 62) * s));
            arrow(pts, colA(q.colour, 1, 0.75), nullptr);
        }
        if (b == p.name && p.hasPull && p.body) {
            ImVec2 c0 = px(meshCentre(*p.body));
            arrow({c0, screenStep(c0, p.pull, 62 * s)}, hexA("#3a4652", 1), "pull");
        }
    }

    // ------------------------------------------------------------------------------------------- hover
    void findHover(App& app) {
        State& S = app.state;
        auto& ctx = app.viewer->ctx;
        std::string was = S.caught.hover;
        S.caught.hover.clear();
        hoverPart_ = -1;
        auto t = app.opt.test.find("caught.hover");
        auto td = app.opt.test.find("caught.hover_after");      // seconds after the result is shown
        double after = td == app.opt.test.end() ? 0 : atof(td->second.c_str());
        if (t != app.opt.test.end()) {
            if (nowSeconds() - S.shownAt >= after) S.caught.hover = testHover(app, t->second);
            else InvalidateRect(app.hwnd, nullptr, FALSE);
        }
        else {
            POINT cp;
            GetCursorPos(&cp);
            ScreenToClient(app.hwnd, &cp);
            bool inside = cp.x >= 0 && cp.y >= 0 && cp.x < W_ && cp.y < H_ && GetForegroundWindow() == app.hwnd;
            std::string pin = inside ? pinAt(cp.x, cp.y) : std::string();
            if (!pin.empty()) S.caught.hover = pin;
            else if (inside && !app.viewer->dragging && ctx->HasDetected() && !ImGui::GetIO().WantCaptureMouse) {
                // as a click does: through see-through steel to the part or a lump; solid steel stops it
                auto sel = ctx->MainSelector();
                int chosen = 0, firstPiece = 0;
                for (int rank = 1; rank <= sel->NbPicked() && !chosen; ++rank) {
                    BodyRef r = app.scene->find(occ::down_cast<AIS_InteractiveObject>(sel->Picked(rank)->Selectable()));
                    if (!r.ok()) continue;
                    if (r.kind == 1 && !firstPiece) firstPiece = rank;
                    bool solidPiece = r.kind == 1 && S.parts[r.part].pieces[r.index].shownAlpha <= 0.36;
                    if (r.kind != 1 || solidPiece) chosen = rank;
                }
                if (!chosen) chosen = firstPiece;
                if (chosen) {
                    BodyRef r = app.scene->find(occ::down_cast<AIS_InteractiveObject>(sel->Picked(chosen)->Selectable()));
                    S.caught.hover = app.scene->name(r);
                    hoverPart_ = r.part;
                }
            }
        }
        if (S.caught.hover != was) app.dirty = true;
    }
    std::string testHover(App& app, const std::string& v) {
        Part* p = app.state.part();
        if (!p) return {};
        if (v == "part") { hoverPart_ = app.state.cur; return p->name; }
        int li = lumpIndex(*p, v);
        if (li >= 0) return p->caught[li].name;
        for (auto& q : p->pieces) if (q.name == v) return q.name;
        return {};
    }

    // ------------------------------------------------------------------------------------------- the hover card
    // with Ways off, every card and tag of every part, read back: nothing may name an axis or a way out
    json wordsCheck(App& app) {
        State& S = app.state;
        bool ways = S.ways;
        S.ways = false;
        json bad = json::array();
        int n = 0;
        for (auto& p : S.parts) {
            std::vector<std::string> names{p.name};
            for (auto& q : p.pieces) names.push_back(q.name);
            for (auto& c : p.caught) names.push_back(c.name);
            int keep = S.cur;
            S.cur = (int)(&p - &S.parts[0]);
            for (auto& b : names) {
                std::vector<Line> lines;
                std::string note;
                V3 a{};
                cardContent(app, p, b, false, lines, note, a);
                std::string all;
                for (auto& l : lines) { for (auto& r : l) all += r.text; all += " / "; }
                all += note;
                ++n;
                bool wayWords = all.find("way out") != std::string::npos;
                if (axisy(all) || wayWords) bad.push_back(json::array({p.name, b, all}));
            }
            for (auto& q : p.pieces) {
                std::string t = pieceDir(app, p, q, " ", " then ");
                ++n;
                if (axisy(t)) bad.push_back(json::array({p.name, q.name + " tag", t}));
            }
            S.cur = keep;
        }
        S.ways = ways;
        return json{{"cards_and_tags_read", n}, {"naming_an_axis_or_a_way", bad}};
    }

    // a card's words (app.js drawTag): what it is, then the facts; with Ways off no axis code and no way out
    void cardContent(App& app, Part& p, const std::string& b, bool other, std::vector<Line>& lines, std::string& noteText, V3& anchor) {
        State& S = app.state;
        ImU32 ink = rgba(0x0f, 0x17, 0x20, 1), text = rgba(0x1f, 0x29, 0x33, 1), dim = rgba(0x5d, 0x69, 0x75, 1);
        if (other) {
            lines.push_back({{b, ink, true}, {" part", dim}});
            lines.push_back({{"click to make it current", dim}});
        } else if (b == p.name) {
            lines.push_back({{b, ink, true}, {" part", dim}});
            lines.push_back({{p.hasPull ? (S.ways ? "pull " + dirText(p.pull) : pullWords(p.pull)) : "no pull yet", text}});
            if (p.draft) {
                if (p.hasDraftPull && !p.hasPull) lines.push_back({{"the draft proposes " + (S.ways ? "pull " + dirText(p.draftPull) : pullWords(p.draftPull)), hexA("#b7791f", 1)}});
                lines.push_back({{std::to_string(p.caught.size()) + (p.caught.size() == 1 ? " lump" : " lumps") + " in the draft, not proved", dim}});
            }
            if (p.body) anchor = meshCentre(*p.body);
        } else if (int li = lumpIndex(p, b); li >= 0) {
            Lump& c = p.caught[li];
            anchor = lumpAt(c);
            if (c.draft) {
                lines.push_back({{"Draft " + std::to_string(c.number), hexA("#e5483f", 1), true}, {" about " + mm3Text(c.mm3) + ", draft, not proved", dim}});
                if (!c.action.empty()) {
                    V3 pl = p.hasPull ? p.pull : p.draftPull;
                    lines.push_back({{"proposed " + c.action + ", " + (S.ways ? dirText(c.actionDir) : dirWords(c.actionDir, pl, p.hasPull || p.hasDraftPull)), hexA("#b7791f", 1)}});
                    if (c.frees >= 0) lines.push_back({{c.frees >= 0.995 ? std::string("which frees all of it, by the draft") : "which frees about " + std::to_string((int)std::lround(c.frees * 100)) + "% of it, by the draft", dim}});
                } else lines.push_back({{"no move proposed", dim}});
            } else
            lines.push_back({{"Issue " + std::to_string(issueNo(p, c)), hexA("#e5483f", 1), true}, {" caught steel, " + mm3Text(c.mm3), dim}});
            if (!c.score.is_null()) {
                json v = c.score.is_object() ? c.score.value("value", json()) : c.score;
                if (v.is_number()) {
                    std::string band = c.score.is_object() && c.score.contains("band") && c.score["band"].is_string() ? c.score["band"].get<std::string>() : bandOfValue(v.get<double>());
                    lines.push_back({{"demolding score ", text}, {std::to_string((int)std::lround(v.get<double>())), ink, true}, {" " + bandWord(band), dim}});
                } else lines.push_back({{"demolding score: scoring\xE2\x80\xA6", dim}});
            }
            if (S.ways && !c.draft) {
                if (c.ways.empty()) lines.push_back({{"no way out", hexA("#7c1d18", 1), true}});
                else {
                    std::string w = "way out: ";
                    for (size_t i = 0; i < c.ways.size(); ++i)
                        w += (i ? ", or " : "") + wayText(p, c.ways[i]) + (c.ways[i].contains("whole") && c.ways[i]["whole"] == false ? " (part of it)" : "");
                    lines.push_back({{w, hexA("#137a39", 1)}});
                }
            }
            if ((p.hasPull || useDraftPull(p)) && (size_t)S.cur < extra_.size() && extra_[S.cur].fits(p))
                for (auto& x : extra_[S.cur].holds[li].dirs) {
                    bool dp = !p.hasPull;                  // along the draft's proposed pull
                    std::string nm = x.sg > 0 ? (dp ? "above, along the draft pull," : "above, along the pull,") : (dp ? "below, against the draft pull," : "below, against the pull,");
                    std::string t = x.min >= 1e299 ? "nothing " + nm + " open to the block edge"
                                                   : "part " + nm + " in the way after " + fmt(x.min) + (x.max - x.min > 0.5 ? "\xE2\x80\x93" + fmt(x.max) : std::string()) + " mm";
                    lines.push_back({{t, dim}});
                }
            if (c.draft) noteText = draftLabel(c, S.ways);           // its name, wrapped like an issue's note
            else if (!c.note.empty() && (S.ways || !axisy(c.note))) noteText = c.note;
        } else {
            for (size_t i = 0; i < p.pieces.size(); ++i) {
                Piece& q = p.pieces[i];
                if (q.name != b) continue;
                if (q.mesh) anchor = add3(meshCentre(*q.mesh), offsetAt(q, pieceU(p, (int)i, S.opening)));
                bool hasForms = q.forms.is_array() && !q.forms.empty();
                std::string kind = q.name.rfind("pin-", 0) == 0 ? "core pin" : hasForms ? "chosen " + q.role : q.role;
                lines.push_back({{q.name, ink, true}, {" " + kind, dim}});
                std::string goes = "goes " + pieceDir(app, p, q, " then ", " then ") + ", " + fmt(q.total) + " mm";
                if (q.hasStep) {
                    goes += ", step " + std::to_string(q.step);
                    int seg = i < p.segOf.size() ? p.segOf[i] : -1;
                    size_t with = seg >= 0 && seg < (int)p.segs.size() ? p.segs[seg].size() : 1;
                    if (with > 1) goes += " (moves with " + std::to_string(with - 1) + " more)";
                }
                lines.push_back({{goes, text}});
                if (hasForms) {
                    std::string f = q.forms.size() == 1 ? "forms face " : "forms faces ";
                    for (size_t k = 0; k < q.forms.size(); ++k) f += (k ? ", " : "") + q.forms[k].dump();
                    lines.push_back({{f, text}});
                }
                if (q.by == "guess") lines.push_back({{"proposed by the engine", hexA("#b7791f", 1)}});
                else if (q.by == "pull") lines.push_back({{"from the pull", dim}});
                else lines.push_back({{"decision " + q.by, dim}});
            }
        }
    }

    void drawCard(App& app, Part& p, ImDrawList* dl) {
        State& S = app.state;
        bool hovering = !S.caught.hover.empty();
        std::string b = hovering ? S.caught.hover : S.highlighted;
        if (!app.spinning) app.report["caught"]["card_box"] = nullptr;     // set below when a card is drawn
        if (b.empty() || phase_ >= 0) return;
        float s = (float)s_;
        ImU32 dim = rgba(0x5d, 0x69, 0x75, 1);
        std::vector<Line> lines;
        std::string noteText;
        V3 anchor{0, 0, 0};
        bool other = hovering && hoverPart_ >= 0 && hoverPart_ != S.cur;
        cardContent(app, p, b, other, lines, noteText, anchor);
        if (!app.spinning) {
            std::string all;
            for (auto& l : lines) { for (auto& r : l) all += r.text; all += "\n"; }
            app.report["caught"]["card"] = all + noteText;
        }
        if (lines.empty()) return;
        // lay out: 12 px words, line height 1.45, at most 260 px wide; the note wraps
        float fs = 12 * s, lh = fs * 1.45f, padX = 10 * s, padT = 7 * s, padB = 8 * s, maxW = 260 * s;
        float w = 0;
        for (auto& l : lines) { float lw = 0; for (auto& r : l) lw += textW(r.text, fs, r.bold); w = std::max(w, lw); }
        std::vector<std::string> noteLines;
        if (!noteText.empty()) {
            float room = std::max(w, 180 * s);
            room = std::min(room, maxW - 2 * padX);
            std::string cur;
            size_t i = 0;
            while (i < noteText.size()) {
                size_t j = noteText.find(' ', i);
                std::string word = noteText.substr(i, j == std::string::npos ? std::string::npos : j - i);
                std::string tryLine = cur.empty() ? word : cur + " " + word;
                if (!cur.empty() && textW(tryLine, fs, false) > room) { noteLines.push_back(cur); cur = word; }
                else cur = tryLine;
                if (j == std::string::npos) break;
                i = j + 1;
            }
            if (!cur.empty()) noteLines.push_back(cur);
            for (auto& l : noteLines) w = std::max(w, textW(l, fs, false));
        }
        w = std::min(w, maxW - 2 * padX);
        float cw = w + 2 * padX, ch = padT + padB + lh * (lines.size() + noteLines.size()) + (noteLines.empty() ? 0 : 2 * s);
        ImVec2 at;
        if (hovering && app.opt.test.find("caught.hover") == app.opt.test.end()) at = ImVec2((float)mouse_[0] + 14 * s, (float)mouse_[1] + 14 * s);
        else { ImVec2 a = px(anchor); at = ImVec2(a.x + 16 * s, a.y - 10 * s); }
        Box fb = freeBox(app);
        at.x = (float)clampd(at.x, fb.x + 4 * s, fb.x + fb.w - cw - 4 * s);
        at.y = (float)clampd(at.y, fb.y + 4 * s, fb.y + fb.h - ch - 4 * s);
        // joined with the panels: the issue list is drawn over this layer. Where the card would run under it, the card
        // goes to the other side of what it describes, or as far left as keeps it clear
        const PanelsState& PS = app.state.panels;
        if (PS.listX1 > PS.listX0 && at.x + cw > PS.listX0 - 8 * s && at.y < PS.listY1 + 8 * s && at.y + ch > PS.listY0 - 8 * s) {
            float mirrored = at.x - cw - 30 * s;
            at.x = mirrored >= fb.x + 4 * s ? mirrored : std::max((float)(fb.x + 4 * s), PS.listX0 - 8 * s - cw);
        }
        ImVec2 b2(at.x + cw, at.y + ch);
        for (int k = 3; k >= 1; --k)          // a soft shadow (style.css --shadow)
            dl->AddRectFilled(ImVec2(at.x - k * s * 0.6f, at.y + k * s), ImVec2(b2.x + k * s * 0.6f, b2.y + k * 2 * s), rgba(20, 30, 45, 0.03), (10 + k) * s);
        dl->AddRectFilled(at, b2, rgba(255, 255, 255, 0.97), 10 * s);
        dl->AddRect(at, b2, rgba(22, 32, 46, 0.16), 10 * s, 0, 1 * s);
        float y = at.y + padT;
        for (auto& l : lines) {
            float x = at.x + padX;
            for (auto& r : l) {
                dl->AddText(font(r.bold), fs, ImVec2(x, y + (lh - fs) / 2), r.col, r.text.c_str());
                x += textW(r.text, fs, r.bold);
            }
            y += lh;
        }
        if (!noteLines.empty()) y += 2 * s;
        for (auto& l : noteLines) { dl->AddText(font(false), fs, ImVec2(at.x + padX, y + (lh - fs) / 2), dim, l.c_str()); y += lh; }
        tagBoxes_.push_back(Box{at.x, at.y, cw, ch});
        if (!app.spinning)                                   // where the card went, for checks (--report)
            app.report["caught"]["card_box"] = {{"of", b}, {"box", {std::lround(at.x), std::lround(at.y), std::lround(cw), std::lround(ch)}},
                                                {"window", {W_, H_}}, {"free", {std::lround(fb.x), std::lround(fb.y), std::lround(fb.w), std::lround(fb.h)}},
                                                {"list", {std::lround(PS.listX0), std::lround(PS.listY0), std::lround(PS.listX1), std::lround(PS.listY1)}}};
    }

    // ------------------------------------------------------------------------------------------- --spin numbers
    void spinStats(App& app, int nTags) {
        // every tag drawn this frame, checked again here: never on another tag or a pin, never in the panels' space
        Box fb = freeBox(app);
        int overlap = 0, offFree = 0;
        for (size_t i = 0; i < placedTags_.size(); ++i) {
            const Box& a = placedTags_[i];
            if (a.x < fb.x || a.y < fb.y || a.x + a.w > fb.x + fb.w || a.y + a.h > fb.y + fb.h) ++offFree;
            for (size_t j = i + 1; j < placedTags_.size(); ++j) if (overlaps(a, placedTags_[j], 0, 0)) ++overlap;
            for (auto& h : pins_) if (overlaps(a, Box{h.x - h.r, h.y - h.r, h.r * 2, h.r * 2}, 0, 0)) ++overlap;
        }
        ++spinFrames_;
        spinTagSum_ += nTags;
        spinMaxTags_ = std::max(spinMaxTags_, nTags);
        spinMinTags_ = std::min(spinMinTags_, nTags);
        spinOverlap_ += overlap;
        spinOff_ += offFree;
        app.report["caught"]["tags_spin"] = {{"frames", spinFrames_}, {"labels", app.state.labels}, {"tags_min", spinMinTags_},
                                             {"tags_max", spinMaxTags_}, {"tags_mean", std::round(spinTagSum_ * 10.0 / spinFrames_) / 10},
                                             {"tag_overlaps", spinOverlap_}, {"tags_on_panels", spinOff_},
                                             {"covered", {fb.x, fb.y, W_ - fb.x - fb.w, H_ - fb.y - fb.h}}};
    }

    // ------------------------------------------------------------------------------------------- --test settings
    void applyTests(App& app) {
        State& S = app.state;
        auto& T = app.opt.test;
        auto flag = [&](const char* k, bool& v) { auto it = T.find(k); if (it != T.end()) v = it->second != "0"; };
        flag("caught.labels", S.labels);
        flag("caught.issues", S.issues);
        flag("caught.ways", S.ways);
        auto it = T.find("caught.part");
        if (it != T.end()) for (size_t i = 0; i < S.parts.size(); ++i) if (S.parts[i].name == it->second) app.setPart((int)i, false);
        it = T.find("caught.highlight");
        if (it != T.end()) {
            Part* p = S.part();
            int li = p ? lumpIndex(*p, it->second) : -1;
            app.scene->highlight(li >= 0 ? p->caught[li].name : it->second);
        }
        it = T.find("caught.show_way");                      // issue[:way[:hold]]
        if (it != T.end()) {
            int issue = 0, way = 1, hold = 0;
            sscanf(it->second.c_str(), "%d:%d:%d", &issue, &way, &hold);
            std::string err;
            viewKey(app, "show_way", json{{"issue", issue}, {"way", way}, {"hold", hold != 0}}, err);
            showWayAsked_ = false;                           // not a view call: no words to add
            if (auto nl = err.find('\n'); nl != std::string::npos) err[nl] = ' ';
            if (!err.empty()) app.problem(err);
        }
    }


    std::vector<PartExtra> extra_;
    bool plainStripes_ = false;
    std::map<std::string, std::map<std::string, int>> colourMem_;     // session/part -> piece -> shade (app.js colorMem)
    ImFont *regular_ = nullptr, *bold_ = nullptr;
    double s_ = 1;
    occ::handle<Graphic3d_Camera> cam_;
    int W_ = 1, H_ = 1;
    std::vector<Pin> pins_;
    std::vector<Box> tagBoxes_, placedTags_, wayLabels_;
    std::array<double, 2> mouse_{0, 0}, pressAt_{0, 0};
    std::string pressPin_, looksKey_;
    double phase_ = -1, heldMs_ = 0;
    int hoverPart_ = -1, lastTags_ = 0;
    json tagsWhy_ = json::array();
    std::vector<occ::handle<StripePrs>> warm_;
    int warmFrames_ = 0;
    bool warmed_ = false, logPins_ = false;
    double slowest_ = 0;
    bool testsDone_ = false, showWayAsked_ = false;
    int spinFrames_ = 0, spinTagSum_ = 0, spinMaxTags_ = 0, spinMinTags_ = 1 << 30, spinOverlap_ = 0, spinOff_ = 0;
};
}  // namespace

std::unique_ptr<Module> makeCaughtModule() { return std::make_unique<Caught>(); }
