// MODULE: panels (job "C"). The window the owner approved in the browser (prometheus/window: index.html, style.css,
// app.js), ported to the native window: the parts bar, the four switches as pills, the "what is hidden" chip, the
// faint globe and the axes in the corner with the home button, the issue list with the demolding score, the nav
// cluster, and the bottom bar (transport, the Fusion-style timeline, the part switcher, a slot for Section).
//
// Everything is drawn with ImGui's draw list in the browser's sizes (CSS pixels times the window's scale). Each
// panel is one ImGui window without background, so ImGui knows where the panels are: the mouse over a panel is the
// panel's (a drag that starts there never moves the model; the wheel over a list scrolls the list), and a drag that
// starts on the model keeps turning when it crosses a panel (main.cpp, Viewer::dragging).
//
// It sets State::covered each frame from where the panels are, as the browser's measure() does.
//
// The Comment button (C, top right beside the home button) is new here, not ported: a card to write a tester's
// comment, sent to the tool server's `comment` tool, which saves it with a picture of the window in feedback\.
#include "common.h"
#include "app.h"
#include "helper.h"
#include "module.h"
#include "scene.h"
#include "timeline.h"
#include "viewer.h"
#include "panels_draw.h"
#include "panels_comment.h"
#include "caught_geom.h"

#include <imgui.h>
#include <shellapi.h>
#include <GL/gl.h>

#include <BRepBndLib.hxx>
#include <Bnd_Box.hxx>
#include <Graphic3d_Camera.hxx>

#include <algorithm>
#include <cfloat>
#include <fstream>
#include <sstream>
#include <thread>

using namespace pm;

namespace {

// ------------------------------------------------------------------ words (app.js, ported)
std::string cap1(std::string s) { if (!s.empty()) s[0] = (char)toupper((unsigned char)s[0]); return s; }
std::string lower1(std::string s) { if (!s.empty()) s[0] = (char)tolower((unsigned char)s[0]); return s; }

std::string commas(long long v) {
    std::string d = std::to_string(v < 0 ? -v : v), out;
    for (size_t i = 0; i < d.size(); ++i) { if (i && (d.size() - i) % 3 == 0) out += ','; out += d[i]; }
    return (v < 0 ? "-" : "") + out;
}
std::string fixed(double x, int n) { char b[64]; snprintf(b, sizeof b, "%.*f", n, x); return b; }
// app.js fmt: one decimal, no trailing .0
std::string fmt(double x) {
    if (std::fabs(x) < 0.005) x = 0;
    std::string s = fixed(x, 1);
    if (s.size() > 2 && s.compare(s.size() - 2, 2, ".0") == 0) s.resize(s.size() - 2);
    return s == "-0" ? "0" : s;
}
std::string mm3(double v) {
    std::string n;
    if (v < 1) { char b[64]; if (v >= 0.1) snprintf(b, sizeof b, "%.2f", v); else snprintf(b, sizeof b, "%.2g", v); n = b; }
    else n = v >= 100 ? commas(std::llround(v)) : fixed(v, 1);
    return n + " mm\xC2\xB3";
}
std::string lumps(size_t n) { return std::to_string(n) + (n == 1 ? " lump" : " lumps"); }

bool wordChar(unsigned char c) { return std::isalnum(c) || c == '_'; }
// app.js axisy: text that names an axis ("+X", "−Y 20°"); with Ways off it is not shown
bool axisy(const std::string& t) {
    for (size_t i = 0; i < t.size(); ++i) {
        size_t sign = 0;
        if (t[i] == '+' || t[i] == '-') sign = 1;
        else if (i + 2 < t.size() && (unsigned char)t[i] == 0xE2 && (unsigned char)t[i + 1] == 0x88 && (unsigned char)t[i + 2] == 0x92) sign = 3;
        if (!sign) continue;
        if (i > 0 && wordChar((unsigned char)t[i - 1])) continue;
        size_t j = i + sign;
        if (j < t.size() && std::isspace((unsigned char)t[j])) ++j;
        if (j >= t.size() || (t[j] != 'X' && t[j] != 'Y' && t[j] != 'Z')) continue;
        if (j + 1 >= t.size() || !wordChar((unsigned char)t[j + 1])) return true;
    }
    return false;
}
bool containsCI(const std::string& s, const std::string& w) {
    auto it = std::search(s.begin(), s.end(), w.begin(), w.end(), [](char a, char b) { return tolower((unsigned char)a) == tolower((unsigned char)b); });
    return it != s.end();
}
int issueNo(const Part& p, const Lump& c) {
    size_t e = c.name.size(), b = e;
    while (b > 0 && std::isdigit((unsigned char)c.name[b - 1])) --b;
    if (b < e) return std::atoi(c.name.c_str() + b);
    for (size_t i = 0; i < p.caught.size(); ++i) if (&p.caught[i] == &c) return (int)i + 1;
    return 0;
}
std::string shortReason(const Lump& c, bool ways) {
    if (c.draft) return caught::draftLabel(c, ways);    // the quick draft's name for it (the list says "draft" once)
    std::string n = c.note;
    if (!ways && axisy(n)) return "held by the part";
    if (containsCI(n, "closed in")) return "closed in on every side";
    if (containsCI(n, "above and below")) return "held above and below along the pull";
    size_t cut = n.find_first_of(".:");
    if (cut != std::string::npos) n = n.substr(0, cut);
    for (const char* lead : {"the part ", "part "}) {
        size_t L = strlen(lead);
        if (n.size() >= L && containsCI(n.substr(0, L), lead)) { n = n.substr(L); break; }
    }
    while (!n.empty() && std::isspace((unsigned char)n.back())) n.pop_back();
    while (!n.empty() && std::isspace((unsigned char)n.front())) n.erase(0, 1);
    if (n.empty()) return "held by the part";
    return lower1(n.substr(0, 44));
}
bool tiny(const Part& p, const Lump& c) {
    double tot = 0;
    for (auto& x : p.caught) tot += x.mm3;
    return c.mm3 < 1 || c.mm3 < tot * 0.0005;
}
V3 jv(const json& a) { return a.is_array() && a.size() == 3 ? V3{a[0].get<double>(), a[1].get<double>(), a[2].get<double>()} : V3{0, 0, 1}; }
std::string wayText(const Part& p, const json& w) {
    std::string kind = w.value("kind", std::string("way"));
    std::string t = kind + " " + (w.contains("goes") && w["goes"].is_string() ? w["goes"].get<std::string>() : dirText(unit3(jv(w.value("dir", json())))));
    if (kind == "lifter") {
        V3 out = w.value("leaves_with", std::string()) == "core" ? V3{-p.pull[0], -p.pull[1], -p.pull[2]} : p.pull;
        t += ", then " + dirText(out);
    }
    return t;
}
std::string wayChip(const Part& p, const Lump& c, const json& w) {
    std::string t = wayText(p, w);
    if (w.contains("whole") && w["whole"].is_boolean() && !w["whole"].get<bool>() && c.mm3 > 0)
        t += " \xC2\xB7 frees " + std::to_string((int)std::lround(w.value("frees_mm3", 0.0) / c.mm3 * 100)) + "%";
    return t;
}

// the demolding score (brief score.md): the window's own words for the engine's bands
struct Band { const char* word; const char* means; int steps; };
Band band(std::string b) {
    if (b == "clever") b = "moderate";
    if (b == "break") b = "revise";
    if (b == "plain") return {"Plain", "One ordinary slider or lifter frees all of it.", 4};
    if (b == "moderate") return {"Moderate", "There is a way, with a catch: it frees only part, or the steel is thin, or the travel is long.", 3};
    if (b == "hard") return {"Hard", "No single piece frees it. It would take several pieces working together.", 2};
    if (b == "revise") return {"Revise", "Nothing gets it out. Revise the part: split it or change the feature.", 1};
    return {"", "", 0};
}
std::string bandOf(double v) { return v >= 80 ? "plain" : v >= 50 ? "moderate" : v >= 20 ? "hard" : "revise"; }
bool scoredPart(const Part& p) { for (auto& c : p.caught) if (c.score.is_object()) return true; return false; }
// a lump has a score once the part has any; a lump without one then is still being scored
bool hasScore(const Part& p, const Lump& c) { return c.score.is_object() || (scoredPart(p) && c.score.is_null()); }
bool pending(const Lump& c) { return !c.score.is_object() || !c.score.contains("value") || !c.score["value"].is_number(); }
int scoreValue(const Lump& c) { return (int)std::lround(c.score["value"].get<double>()); }
std::string scoreBand(const Lump& c) {
    if (c.score.contains("band") && c.score["band"].is_string()) return c.score["band"].get<std::string>();
    return bandOf(c.score["value"].get<double>());
}
struct Lowest { bool ok = false; int value = 0; std::string band; bool pending = false; };
Lowest lowest(const Part& p) {
    Lowest L;
    if (p.caught.empty() || !scoredPart(p)) return L;
    for (auto& c : p.caught) if (hasScore(p, c) && pending(c)) L.pending = true;
    if (p.score.is_object() && p.score.contains("value") && p.score["value"].is_number()) {
        L.ok = true;
        L.value = (int)std::lround(p.score["value"].get<double>());
        L.band = p.score.contains("band") && p.score["band"].is_string() ? p.score["band"].get<std::string>() : bandOf(L.value);
        return L;
    }
    for (auto& c : p.caught)
        if (!pending(c) && (!L.ok || scoreValue(c) < L.value)) { L.ok = true; L.value = scoreValue(c); L.band = scoreBand(c); }
    return L;
}
// app.js factText: one fact under an opened row; with Ways off a fact that names the answer is said without it
std::string factText(const json& f, bool ways) {
    std::string t = f.contains("text") && f["text"].is_string() ? f["text"].get<std::string>()
                                                              : f.value("fact", std::string()) + ": " + (f.contains("value") ? f["value"].dump() : std::string());
    if (ways) return t;
    std::string fact = f.value("fact", std::string());
    if (fact == "frees" && f.contains("value") && f["value"].is_number()) {
        double v = f["value"].get<double>();
        return v >= 0.9995 ? "One piece can free all of it." : "One piece can free at most " + std::to_string((int)std::lround(v * 100)) + "% of it.";
    }
    if (fact == "blocked_by" && f.contains("value") && f["value"] == "tooling")
        return "Along one way only other tooling is in the way (caught steel or a piece that leaves later), not the part.";
    return axisy(t) ? std::string() : t;
}
std::string roleIcon(const Piece& q) { return q.name.rfind("pin-", 0) == 0 ? "r-pin" : "r-" + q.role; }
double smooth(double a, double b, double x) { x = clampd((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }

ImU32 colourOf(const Quantity_Color& c) {
    double r, g, b;
    c.Values(r, g, b, Quantity_TOC_sRGB);
    return IM_COL32((int)std::lround(clampd(r, 0, 1) * 255), (int)std::lround(clampd(g, 0, 1) * 255), (int)std::lround(clampd(b, 0, 1) * 255), 255);
}

// one line of a card: pieces of text, each with its own colour and weight
struct Bit { std::string text; ImU32 col; int weight; };       // weight 0 regular, 1 semibold, 2 bold
using Line = std::vector<Bit>;

#ifndef GL_FRAMEBUFFER_SRGB
#define GL_FRAMEBUFFER_SRGB 0x8DB9
#endif
bool g_srgbWas = false;
void srgbOff(const ImDrawList*, const ImDrawCmd*) {
    g_srgbWas = glIsEnabled(GL_FRAMEBUFFER_SRGB) == GL_TRUE;
    if (g_srgbWas) glDisable(GL_FRAMEBUFFER_SRGB);
}
void srgbBack(const ImDrawList*, const ImDrawCmd*) { if (g_srgbWas) glEnable(GL_FRAMEBUFFER_SRGB); }

class Panels : public Module {
public:
    const char* name() const override { return "panels"; }

    void setup(App& app) override {
        app.state.panels.replacesThinLayer = true;
        ImGuiIO& io = ImGui::GetIO();
        s_ = (float)app.viewer->dpiScale;
        if (const char* e = getenv("PROMETHEUS_UI_SCALE")) {       // a test of other scalings (README, job C)
            float k = (float)atof(e);
            if (k >= 0.5f && k <= 4.f) { s_ = k; ImGui::GetStyle().FontScaleDpi = k; }
        }
        reg_ = io.Fonts->Fonts.Size ? io.Fonts->Fonts[0] : nullptr;
        wchar_t win[MAX_PATH];
        GetWindowsDirectoryW(win, MAX_PATH);
        std::string fonts = utf8(win) + "\\Fonts\\";
        auto load = [&](const char* f) -> ImFont* {
            std::string path = fonts + f;
            if (GetFileAttributesW(wide(path).c_str()) == INVALID_FILE_ATTRIBUTES) return nullptr;
            return io.Fonts->AddFontFromFileTTF(path.c_str(), 15.0f);
        };
        semi_ = load("seguisb.ttf");
        bold_ = load("segoeuib.ttf");
        if (!semi_) semi_ = bold_ ? bold_ : reg_;
        if (!bold_) bold_ = semi_;
        ImGuiStyle& st = ImGui::GetStyle();
        st.ScrollbarSize = 6 * s_;
        st.ScrollbarRounding = 3 * s_;
        st.Colors[ImGuiCol_ScrollbarBg] = ImVec4(0, 0, 0, 0);
        st.Colors[ImGuiCol_ScrollbarGrab] = ImVec4(22 / 255.f, 32 / 255.f, 46 / 255.f, 0.18f);
        st.Colors[ImGuiCol_ScrollbarGrabHovered] = ImVec4(22 / 255.f, 32 / 255.f, 46 / 255.f, 0.30f);
        st.Colors[ImGuiCol_ScrollbarGrabActive] = ImVec4(22 / 255.f, 32 / 255.f, 46 / 255.f, 0.40f);
        settingsFile_ = exeFolder() + "\\prometheus-panels.json";
        loadSettings(app);
        // the build's name, from prometheus\VERSION in the repository folder (found as the helper finds it): the title
        // shows it; without the file the title stays "Prometheus"
        {
            std::string root = findRoot(exeFolder());
            std::ifstream v(wide(root + "\\prometheus\\VERSION"), std::ios::binary);
            std::string line;
            if (!root.empty() && v && std::getline(v, line)) {
                if (line.size() >= 3 && line.compare(0, 3, "\xEF\xBB\xBF") == 0) line.erase(0, 3);
                while (!line.empty() && std::isspace((unsigned char)line.back())) line.pop_back();
                while (!line.empty() && std::isspace((unsigned char)line.front())) line.erase(0, 1);
                version_ = line.substr(0, 80);
            }
            if (!version_.empty()) { SetWindowTextW(app.hwnd, wide(version_).c_str()); titleFile_ = version_; }
            app.report["title"] = version_.empty() ? "Prometheus" : version_;
        }
    }

    void resultArrived(App& app) override {
        State& S = app.state;
        // a new result never moves the timeline (the core keeps State::opening); forget what no longer exists
        if (!S.panels.hover.empty() && !app.scene->byName(S.panels.hover).ok()) S.panels.hover.clear();
        partR_.clear();
        partC_.clear();
        for (auto& p : S.parts) {
            double r = 0;
            V3 mid{0, 0, 0};
            if (!p.shape.IsNull()) {
                Bnd_Box b;
                BRepBndLib::Add(p.shape, b);
                if (!b.IsVoid()) {
                    double x0, y0, z0, x1, y1, z1;
                    b.Get(x0, y0, z0, x1, y1, z1);
                    r = std::sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0) + (z1 - z0) * (z1 - z0)) / 2;
                    mid = {(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2};
                }
            } else if (p.body) {
                V3 d = sub3(p.body->hi, p.body->lo);
                r = std::sqrt(dot3(d, d)) / 2;
                mid = add3(p.body->lo, sub3(p.body->hi, p.body->lo), 0.5);
            }
            partR_.push_back(r);
            partC_.push_back(mid);
        }
        // the title: the STEP file's name, then the build's name. The window knows the file once it has read the
        // session; when it has not (joined to a server with another --home), the server's mold.json names it
        if (S.stepFile.empty() && !S.session.empty() && S.session != askedSession_) {
            askedSession_ = S.session;
            nameAsked_ = fetchFileName(app.opt.port, S.session, app.hwnd);
        }
        updateTitle(app);
        lit_.Nullify();
        litName_.clear();
        again(app);
    }

    void shown(App& app) override { saveIfChanged(app); }

    void addState(App& app, json& st) override {
        State& S = app.state;
        json open = json::array();
        for (auto& o : open_) open.push_back(o);
        st["shown"] = shownWords(app);
        st["panels"] = json{{"bar", barOpen_}, {"issues_list", issuesShut_ ? "folded" : "open"}, {"open_rows", open},
                            {"hover", S.panels.hover.empty() ? json() : json(S.panels.hover)}, {"playing", S.panels.playing},
                            {"zoom_drag", zoomDrag_}, {"settings", settingsFile_},
                            {"covered", {{"left", std::lround(S.covered.left)}, {"top", std::lround(S.covered.top)},
                                         {"right", std::lround(S.covered.right)}, {"bottom", std::lround(S.covered.bottom)}}},
                            {"scale", s_}};
        st["playing"] = S.panels.playing;
        st["comment"] = json{{"open", commentOpen_}, {"saving", pending_ != nullptr}, {"last", lastSaved_ ? json(lastSaved_) : json()}};
    }

    bool input(App& app, const InputEvent& e) override {
        if (e.kind != InputEvent::Key || e.ctrl || e.alt) return false;
        State& S = app.state;
        switch (e.key) {
        case 'L': setSwitch(app, S.labels, !S.labels); return true;
        case 'I': setSwitch(app, S.issues, !S.issues); return true;
        case 'W': setSwitch(app, S.ways, !S.ways); return true;
        case 'A': setSwitch(app, S.allParts, !S.allParts); return true;
        case 'B': toggleBar(app); return true;
        case 'C': openComment(app, true); return true;
        case VK_SPACE: togglePlay(app); return true;
        case VK_ESCAPE:
            // first close what is open, then show all
            if (!open_.empty()) { open_.clear(); again(app); return true; }
            if (!S.hidden.empty() || !S.highlighted.empty()) { showAll(app); return true; }
            return false;
        case VK_LEFT: case VK_RIGHT: case VK_HOME: case VK_END: S.panels.playing = false; return false;     // the core steps
        default: return false;
        }
    }

    void draw3d(App& app) override {
        State& S = app.state;
        Part* p = S.part();
        double now = nowSeconds();
        // a drag on the corner axes turns the view here, before the view draws, so the model, the axes and the globe
        // drawn in one frame agree
        if (grab_.pending) { grab_.pending = false; app.viewer->dragTurn(grab_.yaw, grab_.pitch, grab_.dx, grab_.dy); }
        // the playhead under the cursor while it is dragged: read the cursor now, so the model and the playhead
        // drawn in this frame agree
        if (scrub_ && p && nSeg(*p)) {
            POINT pt;
            GetCursorPos(&pt);
            ScreenToClient(app.hwnd, &pt);
            S.glide.on = false;
            app.setOpening(tAt(*p, (float)pt.x, GetKeyState(VK_MENU) < 0));
        }
        // play: the browser's speed, 1.6 s a segment
        if (S.panels.playing) {
            if (!p || !nSeg(*p) || S.glide.on || scrub_) S.panels.playing = false;
            else {
                double dt = std::min(0.1, now - playT_);
                playT_ = now;
                app.setOpening(S.opening + dt / (nSeg(*p) * 1.6));
                if (S.opening >= 1) S.panels.playing = false;
                again(app);
            }
        }
        // the body under the cursor in a panel lights on the model
        std::string want = S.panels.hoverFromPanel ? S.panels.hover : std::string();
        if (want != litName_) {
            auto& ctx = app.viewer->ctx;
            if (!lit_.IsNull() && ctx->IsDisplayed(lit_) && !ctx->IsSelected(lit_)) ctx->Unhilight(lit_, false);
            lit_.Nullify();
            litName_ = want;
            if (!want.empty()) {
                auto o = app.scene->prs(app.scene->byName(want));
                if (!o.IsNull() && ctx->IsDisplayed(o) && !ctx->IsSelected(o)) {
                    ctx->HilightWithColor(o, ctx->HighlightStyle(Prs3d_TypeOfHighlight_Dynamic), false);
                    lit_ = o;
                }
            }
            app.viewer->view->Invalidate();
        }
        // the globe shows a little more for a moment after the view turns
        V3 f = app.viewer->from();
        if (dot3(sub3(f, lastFrom_), sub3(f, lastFrom_)) > 1e-10) { turnedAt_ = now; lastFrom_ = f; }
    }

    void drawPanels(App& app) override {
        State& S = app.state;
        ImGuiIO& io = ImGui::GetIO();
        W_ = io.DisplaySize.x;
        H_ = io.DisplaySize.y;
        now_ = nowSeconds();
        tipWanted_.clear();
        hov_.clear();
        wayLump_.clear();
        wayIdx_ = -1;
        cardLines_.clear();
        if (S.highlighted != lastHighlighted_) { lastHighlighted_ = S.highlighted; }
        // app.js: in a narrow pane the issue list starts folded (the markers carry the numbers) and the parts bar closed
        if (!sized_ && W_ > 0) {
            sized_ = true;
            if (narrow(900)) issuesShut_ = true;
            if (narrow(640)) barOpen_ = false;              // app.js: the parts bar starts closed under 640 px (not remembered)
        }

        // OpenCASCADE leaves the frame buffer converting to sRGB; the panels' colours are already sRGB (as css), so
        // the conversion is off while ImGui draws them and back as it was afterwards
        ImGui::GetBackgroundDrawList()->AddCallback(srgbOff, nullptr);
        drawGlobe(app);
        drawBar(app);
        drawParts(app);
        placeCommentPill();
        drawPills(app);
        drawShown(app);
        drawCorner(app);
        drawIssues(app);
        drawNav(app);
        drawStatus(app);
        drawCommentPill(app);

        // the body under the cursor: a panel's first, else the model's
        State::Covered c{};
        bool fromPanel = !hov_.empty();
        std::string h = hov_;
        if (h.empty() && !io.WantCaptureMouse && !app.viewer->dragging) {
            auto& ctx = app.viewer->ctx;
            if (ctx->HasDetected()) {
                BodyRef b = app.scene->find(ctx->DetectedInteractive());
                if (b.ok() && b.part == S.cur && b.kind > 0) h = app.scene->name(b);
            }
        }
        if (h != S.panels.hover || fromPanel != S.panels.hoverFromPanel) again(app);
        S.panels.hover = h;
        S.panels.hoverFromPanel = fromPanel;
        S.panels.wayLump = wayLump_;
        S.panels.wayIndex = wayIdx_;
        // the caught job's hooks (joined): the issue row or marker the cursor rests on lights that issue on the model,
        // and the way chip under the cursor (Ways on) plays that way there. Its ways count from 1.
        S.caught.listHover = fromPanel ? h : std::string();
        S.caught.chipLump = wayLump_;
        S.caught.chipWay = wayIdx_ >= 0 ? wayIdx_ + 1 : 0;

        drawCard();
        if (nameAsked_) updateTitle(app);
        drawComment(app);
        drawTip(app);
        ImGui::GetForegroundDrawList()->AddCallback(srgbBack, nullptr);

        // the space the panels take (app.js measure)
        c.left = partsRight_ > 0 ? partsRight_ + 4 * s_ : 0;
        c.top = 44 * s_;
        c.right = 0;
        c.bottom = H_ - navTop_ + 4 * s_;
        if (c.top + c.bottom > H_ * 0.6) { c.top = 0; c.bottom = 46 * s_; }
        if (c.left > W_ * 0.45) c.left = 0;
        S.covered = c;
        saveIfChanged(app);
    }

private:
    // ---------------------------------------------------------------- basics
    float s_ = 1, W_ = 0, H_ = 0;
    double now_ = 0;
    ImFont *reg_ = nullptr, *semi_ = nullptr, *bold_ = nullptr;
    ImFont* font(int weight) const { return weight == 2 ? bold_ : weight == 1 ? semi_ : reg_; }
    float px(float v) const { return v * s_; }
    // style.css @media (max-width: N): the window narrower than N css pixels
    bool narrow(float cssW) const { return W_ < cssW * s_; }
    bool sized_ = false;

    // a frame is wanted after this one (the core's loop draws only on events): WM_PAINT sets App::dirty
    void again(App& app) { InvalidateRect(app.hwnd, nullptr, FALSE); }

    ImVec2 tsize(int weight, float size, const std::string& t, float wrap = 0) const {
        ImFont* f = font(weight);
        return f ? f->CalcTextSizeA(size * s_, FLT_MAX, wrap, t.c_str()) : ImVec2(0, 0);
    }
    // text with its middle at y
    void textMid(ImDrawList* dl, int weight, float size, float x, float midY, ImU32 col, const std::string& t) const {
        dl->AddText(font(weight), size * s_, ImVec2(x, std::round(midY - size * s_ * 0.5f - 0.5f * s_)), col, t.c_str());
    }
    void textTop(ImDrawList* dl, int weight, float size, float x, float y, ImU32 col, const std::string& t, float wrap = 0) const {
        dl->AddText(font(weight), size * s_, ImVec2(x, y), col, t.c_str(), nullptr, wrap);
    }
    // cut to a width, with an ellipsis
    std::string fit(int weight, float size, std::string t, float w) const {
        if (tsize(weight, size, t).x <= w) return t;
        while (!t.empty()) {
            do t.pop_back(); while (!t.empty() && ((unsigned char)t.back() & 0xC0) == 0x80);
            if (tsize(weight, size, t + "\xE2\x80\xA6").x <= w) return t + "\xE2\x80\xA6";
        }
        return t;
    }

    void shadow(ImDrawList* dl, ImVec2 a, ImVec2 b, float r) const {
        // style.css --shadow: 0 1px 2px rgba(20,30,45,.06), 0 6px 18px rgba(20,30,45,.08), drawn as a few soft layers
        dl->PushClipRectFullScreen();
        const float spread[] = {9, 6, 3.5f, 1.5f}, alpha[] = {.012f, .02f, .03f, .035f}, dy[] = {6, 5, 3.5f, 1};
        for (int i = 0; i < 4; ++i)
            dl->AddRectFilled(ImVec2(a.x - px(spread[i]), a.y - px(spread[i]) + px(dy[i])), ImVec2(b.x + px(spread[i]), b.y + px(spread[i]) + px(dy[i])),
                              rgba(20, 30, 45, alpha[i]), r + px(spread[i]));
        dl->PopClipRect();
    }
    void card(ImDrawList* dl, ImVec2 a, ImVec2 b, float r, ImU32 bg = PANEL, bool withShadow = true) const {
        if (withShadow) shadow(dl, a, b, r);
        dl->AddRectFilled(a, b, bg, r);
        dl->AddRect(a, b, LINE, r, 0, std::max(1.f, s_));
    }

    // one ImGui window with no look of its own, where a panel is
    bool begin(const char* id, float x, float y, float w, float h, bool wheel = false) {
        ImGui::SetNextWindowPos(ImVec2(x, y));
        ImGui::SetNextWindowSize(ImVec2(std::max(1.f, w), std::max(1.f, h)));
        ImGuiWindowFlags f = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoSavedSettings |
                             ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoMove |
                             ImGuiWindowFlags_NoBringToFrontOnFocus;
        if (!wheel) f |= ImGuiWindowFlags_NoScrollWithMouse;
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0);
        ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(0, 0));
        bool open = ImGui::Begin(id, nullptr, f);
        ImGui::PopStyleVar(3);
        return open;
    }
    struct Hit { bool hovered = false, clicked = false, active = false, activated = false, released = false; };
    Hit hit(const char* id, float x, float y, float w, float h, int n = 0) {
        ImGui::SetCursorScreenPos(ImVec2(x, y));
        ImGui::PushID(n);
        Hit r;
        r.clicked = ImGui::InvisibleButton(id, ImVec2(std::max(1.f, w), std::max(1.f, h)));
        r.hovered = ImGui::IsItemHovered();
        r.active = ImGui::IsItemActive();
        r.activated = ImGui::IsItemActivated();
        r.released = ImGui::IsItemDeactivated();
        ImGui::PopID();
        if (r.hovered) ImGui::SetMouseCursor(ImGuiMouseCursor_Hand);
        return r;
    }
    void tip(const std::string& t) { tipWanted_ = t; }

    // ---------------------------------------------------------------- switches and remembering them
    void setSwitch(App& app, bool& flag, bool on) {
        State& S = app.state;
        if (flag == on) return;
        flag = on;
        if (&flag == &S.issues && !on && !S.highlighted.empty()) {
            Part* p = S.part();
            if (p) for (auto& c : p->caught) if (c.name == S.highlighted) app.scene->highlight("");
        }
        app.scene->refresh();
        saveIfChanged(app);
        again(app);
    }
    void loadSettings(App& app) {
        State& S = app.state;
        std::ifstream f(wide(settingsFile_), std::ios::binary);
        if (f) {
            try {
                json j = json::parse(f);
                S.labels = j.value("labels", S.labels);
                S.issues = j.value("issues", S.issues);
                S.ways = j.value("ways", S.ways);
                S.allParts = j.value("all_parts", S.allParts);
                barOpen_ = barChoice_ = j.value("bar_open", barOpen_);
                words_ = j.value("words", words_);
                commentName_ = j.value("name", std::string());
                snprintf(nameBuf_, sizeof nameBuf_, "%s", commentName_.c_str());
            } catch (...) { logLine("panels: the settings file could not be read; using the defaults"); }
        }
        allPartsFlag_ = app.opt.allParts;
        if (allPartsFlag_) S.allParts = true;              // --all-parts wins for this run (and is not remembered)
        saved_ = settingsJson(app);
    }
    json settingsJson(App& app) const {
        const State& S = app.state;
        return json{{"labels", S.labels}, {"issues", S.issues}, {"ways", S.ways}, {"all_parts", allPartsFlag_ ? savedAll_() : S.allParts},
                    {"bar_open", barChoice_}, {"words", words_}, {"name", commentName_}};
    }
    bool savedAll_() const { return saved_.is_object() ? saved_.value("all_parts", false) : false; }
    void saveIfChanged(App& app) {
        json now = settingsJson(app);
        if (now == saved_) return;
        saved_ = now;
        // written off the window's thread: the window never waits for the disk
        std::string file = settingsFile_, text = now.dump(1);
        std::thread([file, text] {
            std::string tmp = file + ".tmp";
            { std::ofstream o(wide(tmp), std::ios::binary | std::ios::trunc); o << text; }
            MoveFileExW(wide(tmp).c_str(), wide(file).c_str(), MOVEFILE_REPLACE_EXISTING);
        }).detach();
    }

    void showAll(App& app) {
        app.state.hidden.clear();
        app.scene->highlight("");
        app.scene->refresh();
        app.say("Showing everything.");
        again(app);
    }
    void togglePlay(App& app) {
        State& S = app.state;
        Part* p = S.part();
        if (S.panels.playing) { S.panels.playing = false; again(app); return; }
        if (!p || !nSeg(*p)) return;
        S.glide.on = false;
        if (S.opening >= 1 - 1e-6) app.setOpening(0);
        S.panels.playing = true;
        playT_ = nowSeconds();
        again(app);
    }
    void pick(App& app, const std::string& n) {             // a click on a row or marker picks it out (again: off)
        State& S = app.state;
        Part* p = S.part();
        if (!p || app.scene->hidden(*p, n)) return;
        app.scene->highlight(S.highlighted == n ? std::string() : n);
        again(app);
    }

    // ---------------------------------------------------------------- what is hidden, in words (app.js shownWords)
    std::string shownWords(App& app) const {
        const State& S = app.state;
        const Part* p = S.cur >= 0 && S.cur < (int)S.parts.size() ? &S.parts[S.cur] : nullptr;
        if (!p) return {};
        std::vector<std::string> bits, hid;
        auto said = [&](const std::string& n) {
            for (auto& c : p->caught) if (c.name == n) return "issue " + std::to_string(issueNo(*p, c));
            return n;
        };
        std::vector<std::string> all;
        for (auto& q : p->pieces) all.push_back(q.name);
        for (auto& c : p->caught) all.push_back(c.name);
        for (auto& n : all) if (S.hidden.count(p->name + "/" + n)) hid.push_back(said(n));
        if (!hid.empty() && hid.size() == all.size()) bits.push_back("Showing only the part");
        else if (!hid.empty() && all.size() - hid.size() == 1) {
            for (auto& n : all) if (!S.hidden.count(p->name + "/" + n)) bits.push_back("Showing only " + said(n) + " and the part");
        } else if (!hid.empty()) {
            if (hid.size() <= 3) { std::string t; for (auto& h : hid) t += (t.empty() ? "" : ", ") + h; bits.push_back("Hidden: " + t); }
            else bits.push_back(std::to_string(hid.size()) + " hidden");
        }
        if (!S.highlighted.empty()) bits.push_back(cap1(said(S.highlighted)) + " picked out");
        std::string out;
        for (auto& b : bits) out += (out.empty() ? "" : " \xC2\xB7 ") + b;
        return out;
    }

    // ---------------------------------------------------------------- the faint globe round the part
    std::vector<double> partR_;
    std::vector<V3> partC_;                                  // the middle of each part's box
    double turnedAt_ = -10;
    V3 lastFrom_{0, 0, 0};
    // the report (prometheus\native\tests\globe_window.py): where the globe was drawn this frame, round what, and the
    // camera it was drawn with, so a test can project the part's middle itself and compare
    void globeReport(App& app, json j) { if (!app.spinning) app.report["panels"]["globe"] = std::move(j); }
    void drawGlobe(App& app) {
        State& S = app.state;
        Part* p = S.part();
        if (!p || S.cur >= (int)partR_.size() || partR_[S.cur] <= 0) { globeReport(app, json{{"shown", false}, {"why", "no part"}}); return; }
        auto cam = app.viewer->view->Camera();
        double R = partR_[S.cur] * 1.06;
        double mmPerPx = cam->ViewDimensions().Y() / std::max(1.f, H_);
        double rpx = R / mmPerPx;
        if (rpx < 12 * s_) { globeReport(app, json{{"shown", false}, {"why", "too small"}, {"r_px", rpx}}); return; }
        double since = now_ - turnedAt_;
        double k = 1 - smooth(0.15, 0.7, since);
        if (since < 0.75) again(app);
        float front = (float)(0.10 + 0.20 * k), back = (float)(0.045 + 0.08 * k);
        // round the current part's own middle (not the mold's, not the middle of the view): it follows the part
        // through a pan, a zoom and a turn, so it shows where the part is
        const V3& C = partC_[S.cur];
        gp_Dir d = cam->Direction();
        V3 eye{-d.X(), -d.Y(), -d.Z()};
        auto toPx = [&](const V3& q) {
            gp_Pnt n = cam->Project(gp_Pnt(q[0], q[1], q[2]));
            return ImVec2((float)((n.X() + 1) * 0.5 * W_), (float)((1 - n.Y()) * 0.5 * H_));
        };
        ImDrawList* dl = ImGui::GetBackgroundDrawList();
        ImU32 ink = hex(0x3a4a5c);
        ImVec2 c0 = toPx(C);
        dl->AddCircle(c0, (float)rpx, fade(ink, front), 96, 1.0f * s_);
        for (int a = 0; a < 3; ++a) {
            V3 n{0, 0, 0};
            n[a] = 1;
            V3 u = unit3(cross3(n, std::fabs(n[2]) < 0.9 ? V3{0, 0, 1} : V3{1, 0, 0})), v = cross3(n, u);
            ImVec2 prev;
            bool prevFront = false;
            for (int i = 0; i <= 72; ++i) {
                double ang = i / 72.0 * 2 * 3.14159265358979;
                V3 q = add3(add3(C, u, std::cos(ang) * R), v, std::sin(ang) * R);
                ImVec2 sc = toPx(q);
                bool f = dot3(sub3(q, C), eye) >= 0;
                if (i > 0) {
                    if (f && prevFront) dl->AddLine(prev, sc, fade(ink, front), 0.9f * s_);
                    else if (!f && !prevFront && (i % 2 == 0)) dl->AddLine(prev, sc, fade(ink, back), 0.8f * s_);   // dashed behind
                }
                prev = sc;
                prevFront = f;
            }
        }
        dl->AddCircleFilled(c0, 2 * s_, fade(ink, front + 0.05f));
        gp_Pnt ce = cam->Eye(), cc = cam->Center();
        gp_Dir cu = cam->Up();
        globeReport(app, json{{"shown", true}, {"centre", {c0.x, c0.y}}, {"r_px", rpx}, {"on", {C[0], C[1], C[2]}}, {"r_mm", R},
                              {"part", p->name}, {"part_middle", {partC_[S.cur][0], partC_[S.cur][1], partC_[S.cur][2]}},
                              {"alpha", {front, back}},
                              {"camera", {{"eye", {ce.X(), ce.Y(), ce.Z()}}, {"at", {cc.X(), cc.Y(), cc.Z()}}, {"up", {cu.X(), cu.Y(), cu.Z()}},
                                          {"dir", {d.X(), d.Y(), d.Z()}}, {"mm_high", cam->ViewDimensions().Y()}, {"size", {W_, H_}}}}});
    }

    // ---------------------------------------------------------------- the bottom bar: transport, timeline, switcher
    static constexpr float MK = 24, PAD = 8, GAP = 14;
    float tlOx_ = 0, tlScroll_ = 0, tlAreaX_ = 0, tlAreaW_ = 0, barTop_ = 0;
    bool scrub_ = false;
    struct Down { bool on = false; float x = 0; int mk = -1; bool scrub = false; } down_;
    double playT_ = 0, lastHead_ = -1;
    float segX(const Part& p, int k) const { float x = PAD - 2; for (int i = 0; i < k; ++i) x += p.segs[i].size() * MK; return x; }
    float headX(const Part& p, double t) const {
        int n = nSeg(p);
        if (!n) return PAD - 2;
        double x = t * n;
        int k = std::min(n - 1, (int)std::floor(x));
        return segX(p, k) + (float)((x - k) * p.segs[k].size() * MK);
    }
    double tAtX(const Part& p, float x) const {
        int n = nSeg(p);
        float a = PAD - 2;
        for (int k = 0; k < n; ++k) {
            float w = p.segs[k].size() * MK;
            if (x < a + w || k == n - 1) return clampd((k + clampd((x - a) / w, 0, 1)) / n, 0, 1);
            a += w;
        }
        return 0;
    }
    // the timeline position under window pixel x; snaps to a step's end within 2 px unless Alt is held
    double tAt(const Part& p, float wx, bool alt) const {
        float x = (wx - tlOx_) / s_;
        double t = tAtX(p, x);
        if (!alt) {
            int n = nSeg(p);
            for (int i = 0; i <= n; ++i) if (std::fabs(headX(p, i / (double)n) - x) < 2) t = i / (double)n;
        }
        return t;
    }
    // which marker is at a point: piece i, or 1000 + lump k, or -1
    int markerAt(const Part& p, float wx, float wy) const {
        float x = (wx - tlOx_) / s_, y = (wy - barTop_) / s_;
        if (y < 12 - 3 || y > 34 + 2) return -1;
        int n = (int)p.pieces.size();
        for (int i = 0; i < n; ++i) { float l = PAD + i * MK; if (x >= l && x <= l + MK - 4) return i; }
        float c0 = PAD + n * MK + (n ? GAP : 0);
        for (int k = 0; k < (int)p.caught.size(); ++k) { float l = c0 + k * MK; if (x >= l && x <= l + MK - 4) return 1000 + k; }
        return -1;
    }
    std::string markerName(const Part& p, int mk) const {
        if (mk >= 1000 && mk - 1000 < (int)p.caught.size()) return p.caught[mk - 1000].name;
        if (mk >= 0 && mk < (int)p.pieces.size()) return p.pieces[mk].name;
        return {};
    }

    void transportButton(App& app, ImDrawList* dl, const char* id, const char* ic, float x, float midY, bool enabled, bool on, const char* words,
                         const std::function<void()>& act) {
        float w = px(24), h = px(26), y = midY - h / 2;
        Hit r = hit(id, x, y, w, h);
        ImU32 col = on ? ACCENT : DIM;
        if (enabled && r.hovered) { dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h), rgba(22, 32, 46, .06f), px(7)); col = on ? ACCENT : TEXT; tip(words); }
        if (!enabled) col = fade(col, .35f);
        icon(dl, ic, x + (w - px(13)) / 2, midY - px(13) / 2, px(13), col);
        if (enabled && r.clicked) act();
    }

    void drawBar(App& app) {
        State& S = app.state;
        Part* p = S.part();
        float bh = px(46);
        barTop_ = H_ - bh;
        if (!begin("##bar", 0, barTop_, W_, bh)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        dl->PushClipRectFullScreen();
        for (int i = 1; i <= 4; ++i) dl->AddRectFilled(ImVec2(0, barTop_ - px(i * 1.5f)), ImVec2(W_, barTop_), rgba(20, 30, 45, .008f));
        dl->PopClipRect();
        dl->AddRectFilled(ImVec2(0, barTop_), ImVec2(W_, H_), PANEL_SOLID);
        dl->AddLine(ImVec2(0, barTop_ + 0.5f), ImVec2(W_, barTop_ + 0.5f), LINE, std::max(1.f, s_));
        float mid = barTop_ + bh / 2;
        int n = p ? nSeg(*p) : 0;
        bool any = p && !p->pieces.empty();

        // transport
        float x = px(8);
        transportButton(app, dl, "##tp-start", "t-start", x, mid, any, false, "To the start: mold closed  ( Home )", [&] { S.panels.playing = false; app.glideTo(0); again(app); });
        transportButton(app, dl, "##tp-back", "t-back", x + px(24), mid, any, false, "Step back one piece  ( \xE2\x86\x90 )", [&] { S.panels.playing = false; app.stepBy(-1); again(app); });
        transportButton(app, dl, "##tp-play", S.panels.playing ? "t-pause" : "t-play", x + px(48), mid, any, S.panels.playing,
                        S.panels.playing ? "Pause  ( Space )" : "Play  ( Space )", [&] { togglePlay(app); });
        transportButton(app, dl, "##tp-fwd", "t-fwd", x + px(72), mid, any, false, "Step forward one piece  ( \xE2\x86\x92 )", [&] { S.panels.playing = false; app.stepBy(1); again(app); });
        transportButton(app, dl, "##tp-end", "t-end", x + px(96), mid, any, false, "To the end: mold open  ( End )", [&] { S.panels.playing = false; app.glideTo(1); again(app); });
        float tlX = x + px(120 + 4 + 6);

        // right side: the Section slot (the section job draws its button there), then the part switcher
        float right = W_ - px(8);
        // style.css @media (max-width: 640px): Section shows its icon only (#btn-cut 30 px), the part's name is
        // shorter and "N of M" goes
        bool slim = narrow(640);
        float secW = slim ? px(30) : px(92), secH = px(30);
        S.panels.sectionX = right - secW;
        S.panels.sectionY = mid - secH / 2;
        S.panels.sectionW = secW;
        S.panels.sectionH = secH;
        right -= secW + px(6);
        if (S.parts.size() >= 2 && p) {
            std::string of = slim ? std::string() : std::to_string(S.cur + 1) + " of " + std::to_string(S.parts.size());
            float ofW = slim ? 0 : tsize(0, 12, of).x;
            std::string nm = fit(1, 12, p->name, slim ? px(110 - 4 - 14 - 6 - 4) : px(190) - px(14 + 6 + 6) - ofW);
            float nameW = px(4 + 14 + 6) + tsize(1, 12, nm).x + (slim ? 0 : px(6) + ofW) + px(4);
            float sw = px(1) + px(24) + nameW + px(24) + px(1);
            float sx = right - sw, sh = px(30), sy = mid - sh / 2;
            dl->AddRectFilled(ImVec2(sx, sy), ImVec2(sx + sw, sy + sh), WHITE, px(10));
            dl->AddRect(ImVec2(sx, sy), ImVec2(sx + sw, sy + sh), LINE, px(10), 0, std::max(1.f, s_));
            transportButton(app, dl, "##sw-prev", "i-left", sx + px(1), mid, S.cur > 0, false, "Previous part  ( [ )", [&] { app.setPart(S.cur - 1, true); again(app); });
            float nx = sx + px(25);
            Hit nh = hit("##sw-name", nx, sy, nameW, sh);
            if (nh.hovered) { ImGui::SetMouseCursor(ImGuiMouseCursor_Arrow); tip(p->name); }
            icon(dl, "i-part", nx + px(4), mid - px(7), px(14), ACCENT);
            textMid(dl, 1, 12, nx + px(4 + 14 + 6), mid, TEXT, nm);
            if (!slim) textMid(dl, 0, 12, nx + px(4 + 14 + 6) + tsize(1, 12, nm).x + px(6), mid, FAINT, of);
            transportButton(app, dl, "##sw-next", "i-right", nx + nameW, mid, S.cur < (int)S.parts.size() - 1, false, "Next part  ( ] )",
                            [&] { app.setPart(S.cur + 1, true); again(app); });
            right = sx - px(6);
        }

        // the timeline
        tlAreaX_ = tlX;
        tlAreaW_ = std::max(px(60), right - tlX);
        int np = p ? (int)p->pieces.size() : 0, nc = p ? (int)p->caught.size() : 0;
        float c0 = PAD + np * MK + (np ? GAP : 0);
        float contentW = px(c0 + nc * MK + 24);
        float maxScroll = std::max(0.f, contentW - tlAreaW_);
        Hit th = hit("##timeline", tlAreaX_, barTop_, tlAreaW_, bh);
        if (th.hovered && (io().MouseWheel != 0 || io().MouseWheelH != 0)) tlScroll_ -= (io().MouseWheel + io().MouseWheelH) * px(48);
        tlScroll_ = (float)clampd(tlScroll_, 0, maxScroll);
        if (p && n) {                                         // keep the playhead in sight (not while it is dragged)
            float hx = px(headX(*p, S.opening));
            if (std::fabs(hx - lastHead_) > 0.5 && !scrub_) {
                if (hx < tlScroll_ + px(8)) tlScroll_ = std::max(0.f, hx - px(40));
                else if (hx > tlScroll_ + tlAreaW_ - px(8)) tlScroll_ = std::min(maxScroll, hx - tlAreaW_ + px(40));
            }
            lastHead_ = hx;
        }
        tlOx_ = tlAreaX_ - tlScroll_;
        if (p) drawTimeline(app, dl, *p, th);
        ImGui::End();
    }
    ImGuiIO& io() const { return ImGui::GetIO(); }

    void drawTimeline(App& app, ImDrawList* dl, Part& p, const Hit& th) {
        State& S = app.state;
        int n = nSeg(p), np = (int)p.pieces.size(), nc = (int)p.caught.size();
        dl->PushClipRect(ImVec2(tlAreaX_, barTop_), ImVec2(tlAreaX_ + tlAreaW_, H_), true);
        auto X = [&](float v) { return tlOx_ + px(v); };
        auto Y = [&](float v) { return barTop_ + px(v); };
        ImVec2 m = io().MousePos;
        bool overTl = th.hovered || th.active;

        // the mouse: a press on the playhead, the rail or a marker; the empty bar does nothing
        int under = overTl ? markerAt(p, m.x, m.y) : -1;
        if (th.activated) {
            float hx = X(headX(p, S.opening));
            bool onHead = n && m.x >= hx - px(11) && m.x <= hx + px(11) && m.y >= Y(-1) && m.y <= Y(12);
            bool onRail = n && m.x >= X(PAD - 2 - 4) && m.x <= X(PAD - 2 + np * MK + 4) && m.y >= Y(38 - 3) && m.y <= Y(41 + 5);
            if (under >= 0 || onHead || onRail) {
                down_ = Down{true, m.x, under, under < 0 || onHead};
                if (onHead) down_.mk = -1;
                if (down_.scrub && n) { S.panels.playing = false; scrub_ = true; S.glide.on = false; app.setOpening(tAt(p, m.x, io().KeyAlt)); }
            }
        }
        if (th.active && down_.on && !down_.scrub && std::fabs(m.x - down_.x) > px(3) && n) {
            down_.scrub = true;
            scrub_ = true;
            S.panels.playing = false;
        }
        if (scrub_) { ImGui::SetMouseCursor(ImGuiMouseCursor_ResizeEW); again(app); }
        if (th.released) {
            if (down_.on && !down_.scrub && down_.mk >= 0) {           // a click on a marker picks it out; the playhead stays
                std::string nm = markerName(p, down_.mk);
                pick(app, nm);
                if (down_.mk >= 1000 && hasScore(p, p.caught[down_.mk - 1000]) && S.highlighted == nm) { open_.insert(p.name + "/" + nm); issuesShut_ = false; }
            }
            down_ = Down{};
            scrub_ = false;
        }
        if (!th.active && scrub_) scrub_ = false;
        bool railHot = false;
        // a marker under the cursor wins: its card is the one tip there (the marker's box and the rail's and the
        // playhead's grab zones touch at their edges; the browser stacks the markers above them)
        if (overTl && !down_.on && under < 0) {
            float hx = X(headX(p, S.opening));
            railHot = n && ((m.x >= hx - px(11) && m.x <= hx + px(11) && m.y <= Y(12)) ||
                            (m.x >= X(PAD - 6) && m.x <= X(PAD + np * MK + 2) && m.y >= Y(35) && m.y <= Y(46)));
            ImGui::SetMouseCursor(railHot ? ImGuiMouseCursor_ResizeEW : ImGuiMouseCursor_Arrow);
        }
        if (!down_.on && under >= 0) {                                  // hovering a marker is hovering that body
            std::string nm = markerName(p, under);
            if (!app.scene->hidden(p, nm)) hov_ = nm;
            markerCard(app, p, under, m);
        }

        // groups: pieces that share a step, one bracket round their markers
        for (auto& g : p.segs) {
            if (g.size() < 2) continue;
            float l = PAD + g[0] * MK - 4, w = g.size() * MK + 4;
            dl->AddRectFilled(ImVec2(X(l), Y(8)), ImVec2(X(l + w), Y(38)), rgba(22, 32, 46, .05f), px(9));
            dl->AddRect(ImVec2(X(l), Y(8)), ImVec2(X(l + w), Y(38)), rgba(22, 32, 46, .22f), px(9), 0, px(1.5f));
        }
        // the rail and the fill
        if (np) {
            dl->AddRectFilled(ImVec2(X(PAD - 2), Y(38)), ImVec2(X(PAD - 2 + np * MK), Y(41)), rgba(22, 32, 46, .12f), px(2));
            float hx = headX(p, S.opening);
            if (hx > PAD - 2) dl->AddRectFilled(ImVec2(X(PAD - 2), Y(38)), ImVec2(X(hx), Y(41)), ACCENT, px(2));
        }
        // the markers
        for (int i = 0; i < np; ++i) {
            Piece& q = p.pieces[i];
            double u = pieceU(p, i, S.opening);
            bool out = u >= 1 - 1e-9, live = u > 1e-9 && u < 1 - 1e-9, guess = q.by == "guess";
            bool sel = S.highlighted == q.name, off = app.scene->hidden(p, q.name), hot = under == i && !down_.on;
            ImU32 c = colourOf(q.colour);
            float lift = sel ? -2.f : hot ? -1.f : 0.f;
            ImVec2 a(X(PAD + i * MK), Y(12 + lift)), b(X(PAD + i * MK + MK - 4), Y(34 + lift));
            float k = off ? .35f : 1.f;
            if (live) { dl->AddRect(ImVec2(a.x - px(3.5f), a.y - px(3.5f)), ImVec2(b.x + px(3.5f), b.y + px(3.5f)), fade(ACCENT, k), px(9), 0, px(2)); }
            if (sel) dl->AddLine(ImVec2(a.x + px(2), b.y + px(2)), ImVec2(b.x - px(2), b.y + px(2)), fade(c, k), px(2));
            ImU32 bg = out ? (guess ? mix(c, WHITE, .7f) : c) : WHITE;
            dl->AddRectFilled(a, b, fade(bg, k), px(6));
            if (guess) {                                              // dashed border: a proposal
                ImVec2 pts[4] = {a, ImVec2(b.x, a.y), b, ImVec2(a.x, b.y)};
                for (int e = 0; e < 4; ++e) {
                    ImVec2 s0 = pts[e], s1 = pts[(e + 1) % 4];
                    float len = std::hypot(s1.x - s0.x, s1.y - s0.y), step = px(3.5f);
                    for (float d0 = px(2); d0 < len - px(2); d0 += step * 2) {
                        float d1 = std::min(len - px(2), d0 + step);
                        dl->AddLine(ImVec2(s0.x + (s1.x - s0.x) * d0 / len, s0.y + (s1.y - s0.y) * d0 / len),
                                    ImVec2(s0.x + (s1.x - s0.x) * d1 / len, s0.y + (s1.y - s0.y) * d1 / len), fade(c, k), px(1.5f));
                    }
                }
            } else dl->AddRect(a, b, fade(c, k), px(6), 0, px(1.5f));
            ImU32 ic = out && !guess ? WHITE : c;
            icon(dl, roleIcon(q), (a.x + b.x) / 2 - px(6.5f), (a.y + b.y) / 2 - px(6.5f), px(13), fade(ic, k));
        }
        // the step numbers on the brackets' corners
        for (auto& g : p.segs) {
            if (g.size() < 2) continue;
            float r = PAD + g[0] * MK - 4 + g.size() * MK + 4;
            std::string t = std::to_string(p.pieces[g[0]].step);
            float w = std::max(px(13), tsize(2, 9, t).x + px(6));
            ImVec2 a(X(r) + px(6) - w, Y(8 - 6));
            dl->AddRectFilled(a, ImVec2(a.x + w, a.y + px(13)), DIM, px(7));
            textMid(dl, 2, 9, a.x + (w - tsize(2, 9, t).x) / 2, a.y + px(6.5f), WHITE, t);
        }
        // caught lumps after the moving pieces and a short gap: red, they do not move
        float c0 = PAD + np * MK + (np ? GAP : 0);
        if (nc && np) dl->AddLine(ImVec2(X(c0 - GAP / 2 - 2 + 0.5f), Y(14)), ImVec2(X(c0 - GAP / 2 - 2 + 0.5f), Y(32)), LINE_STRONG, px(1));
        for (int k = 0; k < nc; ++k) {
            Lump& c = p.caught[k];
            bool none = c.noWay(), wee = tiny(p, c), sel = S.highlighted == c.name, off = app.scene->hidden(p, c.name);
            bool lit = S.panels.hover == c.name;
            ImU32 col = none ? NONE : RED;
            float al = off ? .35f : 1.f;
            ImVec2 ctr(X(c0 + k * MK + 10), Y(23));
            if (sel) {
                if (none) dl->AddRect(ImVec2(ctr.x - px(13.5f), ctr.y - px(14.5f)), ImVec2(ctr.x + px(13.5f), ctr.y + px(14.5f)), fade(RED, al), px(6), 0, px(1.5f));
                else dl->AddCircle(ctr, px(13.5f), fade(RED, al), 0, px(1.5f));
            } else if (lit) {
                if (none) dl->AddRect(ImVec2(ctr.x - px(13.5f), ctr.y - px(14.5f)), ImVec2(ctr.x + px(13.5f), ctr.y + px(14.5f)), rgba(229, 72, 63, .55f * al), px(6), 0, px(1.5f));
                else dl->AddCircle(ctr, px(13.5f), rgba(229, 72, 63, .55f * al), 0, px(1.5f));
            }
            ImU32 fill = wee ? WHITE : col;
            if (none) {
                dl->AddRectFilled(ImVec2(ctr.x - px(10), ctr.y - px(11)), ImVec2(ctr.x + px(10), ctr.y + px(11)), fade(fill, al), px(4));
                dl->AddRect(ImVec2(ctr.x - px(10), ctr.y - px(11)), ImVec2(ctr.x + px(10), ctr.y + px(11)), fade(col, al), px(4), 0, px(1.5f));
            } else {
                dl->AddEllipseFilled(ctr, ImVec2(px(10), px(11)), fade(fill, al));
                dl->AddEllipse(ctr, ImVec2(px(10), px(11)), fade(col, al), 0, 0, px(1.5f));
            }
            std::string t = std::to_string(issueNo(p, c));
            textMid(dl, 2, 11, ctr.x - tsize(2, 11, t).x / 2, ctr.y, fade(wee ? col : WHITE, al), t);
        }
        // the playhead
        if (n) {
            float hx = X(headX(p, S.opening));
            dl->AddRectFilled(ImVec2(hx - px(1), Y(9)), ImVec2(hx + px(1), Y(42)), ACCENT, px(1));
            float g = scrub_ ? 1.15f : 1.f;
            ImVec2 a(hx - px(6) * g, Y(1)), b(hx + px(6) * g, Y(1) + px(10) * g);
            dl->PushClipRectFullScreen();
            dl->AddRectFilled(ImVec2(a.x, a.y + px(1)), ImVec2(b.x, b.y + px(2)), rgba(47, 107, 255, .25f), px(5));
            dl->PopClipRect();
            dl->AddRectFilled(a, ImVec2(b.x, b.y - px(4)), ACCENT, px(3), ImDrawFlags_RoundCornersTop);
            dl->AddRectFilled(ImVec2(a.x, b.y - px(6)), b, ACCENT, px(5), ImDrawFlags_RoundCornersBottom);
            if (railHot && !scrub_) tip("Drag to open the mold. Alt+drag stops anywhere.");
        }
        dl->PopClipRect();
    }

    // the facts on a body, as the browser's card (app.js drawTag), for a timeline marker under the cursor
    std::vector<Line> cardLines_;
    ImVec2 cardAt_;
    void markerCard(App& app, Part& p, int mk, ImVec2 m) {
        State& S = app.state;
        std::vector<Line> L;
        if (mk >= 1000) {
            Lump& c = p.caught[mk - 1000];
            if (c.draft) L.push_back({{"Draft " + std::to_string(c.number), RED, 1}, {"  about " + mm3(c.mm3) + ", draft, not proved", DIM, 0}});
            else
            L.push_back({{"Issue " + std::to_string(issueNo(p, c)), RED, 1}, {"  caught steel, " + mm3(c.mm3), DIM, 0}});
            if (hasScore(p, c)) {
                if (pending(c)) L.push_back({{"demolding score: scoring\xE2\x80\xA6", DIM, 0}});
                else L.push_back({{"demolding score ", TEXT, 0}, {std::to_string(scoreValue(c)), TEXT, 1}, {"  " + std::string(band(scoreBand(c)).word), DIM, 0}});
            }
            if (S.ways && !c.draft) {
                if (c.ways.empty()) L.push_back({{"no way out", NONE, 1}});
                else {
                    std::string t;
                    for (auto& w : c.ways) t += (t.empty() ? "" : ", or ") + wayText(p, w) + (w.value("whole", true) ? "" : " (part of it)");
                    L.push_back({{"way out: " + t, hex(0x137a39), 0}});
                }
            }
            if (c.draft) {
                L.push_back({{caught::draftLabel(c, S.ways), DIM, 0}});
                if (!c.action.empty()) L.push_back({{"proposed " + c.action + (S.ways ? " " + dirText(c.actionDir) : std::string()), hex(0xb7791f), 0}});
            } else if (!c.note.empty() && (S.ways || !axisy(c.note))) L.push_back({{c.note, DIM, 0}});
        } else {
            Piece& q = p.pieces[mk];
            std::string kind = q.name.rfind("pin-", 0) == 0 ? "core pin" : (q.forms.is_array() && !q.forms.empty()) ? "chosen " + q.role : q.role;
            L.push_back({{q.name, hex(0x0f1720), 1}, {"  " + kind, DIM, 0}});
            std::string goes = "goes " + movesText(q) + ", " + fmt(q.total) + " mm";
            if (q.hasStep) {
                goes += ", step " + std::to_string(q.step);
                size_t g = p.segs[p.segOf[mk]].size();
                if (g > 1) goes += " (moves with " + std::to_string(g - 1) + " more)";
            }
            L.push_back({{goes, TEXT, 0}});
            if (q.by == "guess") L.push_back({{"proposed by the engine", hex(0xb7791f), 0}});
            else if (q.by == "pull") L.push_back({{"from the pull", DIM, 0}});
            else L.push_back({{"decision " + q.by, DIM, 0}});
        }
        cardLines_ = L;
        cardAt_ = ImVec2(m.x + px(14), m.y + px(14));
    }
    void drawCard() {
        if (cardLines_.empty()) return;
        ImDrawList* dl = ImGui::GetForegroundDrawList();
        float maxW = px(260), pad = px(10), lh = px(12 * 1.45f), w = 0;
        std::vector<std::vector<std::string>> wrapped;     // a long last line (the note) wraps
        for (auto& ln : cardLines_) {
            float lw = 0;
            for (auto& b : ln) lw += tsize(b.weight, 12, b.text).x;
            w = std::max(w, std::min(lw, maxW - 2 * pad));
        }
        float h = 0;
        std::vector<float> heights;
        for (auto& ln : cardLines_) {
            float lw = 0;
            for (auto& b : ln) lw += tsize(b.weight, 12, b.text).x;
            float hh = lw > maxW - 2 * pad && ln.size() == 1 ? tsize(ln[0].weight, 12, ln[0].text, maxW - 2 * pad).y * 1.12f : lh;
            heights.push_back(hh);
            h += hh;
        }
        float cw = w + 2 * pad, ch = h + px(7 + 8);
        float x = (float)clampd(cardAt_.x, px(4), W_ - cw - px(4)), y = (float)clampd(cardAt_.y, px(4), H_ - ch - px(60));
        card(dl, ImVec2(x, y), ImVec2(x + cw, y + ch), px(10), rgba(255, 255, 255, .97f));
        dl->AddRect(ImVec2(x, y), ImVec2(x + cw, y + ch), LINE_STRONG, px(10), 0, std::max(1.f, s_));
        float ty = y + px(7);
        for (size_t i = 0; i < cardLines_.size(); ++i) {
            float tx = x + pad;
            auto& ln = cardLines_[i];
            if (ln.size() == 1 && heights[i] > lh) textTop(dl, ln[0].weight, 12, tx, ty, ln[0].col, ln[0].text, maxW - 2 * pad);
            else for (auto& b : ln) { textTop(dl, b.weight, 12, tx, ty + px(1.5f), b.col, b.text); tx += tsize(b.weight, 12, b.text).x; }
            ty += heights[i];
        }
    }

    // ---------------------------------------------------------------- the parts bar (the components list)
    bool barOpen_ = true, barChoice_ = true;      // shown now; the engineer's choice (what is remembered)
    void toggleBar(App& app) { barOpen_ = barChoice_ = !barOpen_; saveIfChanged(app); again(app); }
    float partsRight_ = 0;
    void drawParts(App& app) {
        State& S = app.state;
        partsRight_ = 0;
        if (S.parts.empty()) return;
        float x0 = px(10), y0 = px(10);
        float maxH = H_ - px(46) - px(58) - y0 + px(10);
        if (!barOpen_) {
            float w = px(40);
            float h = std::min(maxH, px(36) + px(8) + S.parts.size() * px(18) + px(4));
            partsRight_ = x0 + w;
            if (!begin("##parts", x0, y0, w, h)) { ImGui::End(); return; }
            ImDrawList* dl = ImGui::GetWindowDrawList();
            card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(12));
            barToggle(app, dl, x0 + px(5), y0 + px(4));
            float y = y0 + px(36 + 8);
            for (size_t i = 0; i < S.parts.size() && y + px(12) <= y0 + h; ++i) {
                Part& p = S.parts[i];
                bool cur = (int)i == S.cur;
                ImVec2 c(x0 + w / 2, y + px(6));
                Hit r = hit("##dot", c.x - px(8), y - px(3), px(16), px(18), (int)i);
                if (cur) dl->AddCircleFilled(c, px(9), ACCENT_SOFT);
                dl->AddCircleFilled(c, px(6), cur ? ACCENT : (r.hovered ? hex(0xaab3bd) : hex(0xc9d0d7)));
                if (!p.caught.empty()) dl->AddCircleFilled(ImVec2(c.x + px(5.5f), c.y - px(5.5f)), px(3.5f), RED);
                if (r.hovered) tip(p.name);
                if (r.clicked && !cur) { app.setPart((int)i, true); again(app); }
                y += px(18);
            }
            ImGui::End();
            return;
        }
        float w = px(200);
        Part* cp = S.part();
        int kids = cp ? (int)(cp->pieces.size() + cp->caught.size()) : 0;
        float listH = px(4) + S.parts.size() * px(28) + (kids ? kids * px(24) + px(4) : 0) + px(4);
        float h = std::min(maxH, px(37) + listH);
        partsRight_ = x0 + w;
        if (!begin("##parts", x0, y0, w, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(12));
        barToggle(app, dl, x0 + px(4), y0 + px(4));
        textMid(dl, 1, 12, x0 + px(4 + 28 + 4), y0 + px(18), TEXT, "Parts");
        if (S.parts.size() > 1) {
            std::string n = std::to_string(S.parts.size());
            textMid(dl, 0, 12, x0 + w - px(8) - tsize(0, 12, n).x, y0 + px(18), FAINT, n);
        }
        dl->AddLine(ImVec2(x0, y0 + px(36) + 0.5f), ImVec2(x0 + w, y0 + px(36) + 0.5f), LINE, std::max(1.f, s_));
        // the list scrolls on its own
        ImGui::SetCursorScreenPos(ImVec2(x0, y0 + px(37)));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
        ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(0, 0));
        ImGui::BeginChild("##brlist", ImVec2(w, h - px(37)), 0, ImGuiWindowFlags_NoBackground);
        ImGui::PopStyleVar(2);
        dl = ImGui::GetWindowDrawList();
        float y = ImGui::GetCursorScreenPos().y + px(4), lx = x0 + px(4), lw = w - px(8);
        for (size_t i = 0; i < S.parts.size(); ++i) {
            Part& p = S.parts[i];
            bool cur = (int)i == S.cur;
            Hit r = hit("##prow", lx, y, lw, px(28), (int)i);
            if (cur) dl->AddRectFilled(ImVec2(lx, y), ImVec2(lx + lw, y + px(28)), ACCENT_SOFT, px(8));
            else if (r.hovered) dl->AddRectFilled(ImVec2(lx, y), ImVec2(lx + lw, y + px(28)), rgba(22, 32, 46, .05f), px(8));
            float mid = y + px(14);
            icon(dl, cur ? "i-down" : "i-chev-right", lx + px(2), mid - px(8), px(16), cur ? DIM : FAINT);
            float nx = lx + px(2 + 16 + 4), right = lx + lw - px(6);
            if (!p.caught.empty()) {
                bool none = false;
                for (auto& c : p.caught) none = none || c.noWay();
                std::string t = std::to_string(p.caught.size());
                float bw = std::max(px(16), tsize(2, 10, t).x + px(8));
                ImVec2 a(right - bw, mid - px(8));
                dl->AddRectFilled(a, ImVec2(right, mid + px(8)), none ? NONE : RED, none ? px(4) : px(8));
                textMid(dl, 2, 10, a.x + (bw - tsize(2, 10, t).x) / 2, mid, WHITE, t);
                if (r.hovered && ImGui::GetMousePos().x >= a.x) {
                    Lowest lo = lowest(p);
                    tip(lumps(p.caught.size()) + (p.draft ? " caught in the quick draft, not proved" : " caught") + (lo.ok ? ", lowest demolding score " + std::to_string(lo.value) + ", " + band(lo.band).word : ""));
                } else if (r.hovered) tip(p.name + (!p.checking.empty() ? " (" + checkingLine(p) + ")" : p.built ? "" : p.hasPull ? " (did not build)" : " (no pull yet)"));
                right = a.x - px(4);
            } else if (r.hovered) tip(p.name + (!p.checking.empty() ? " (" + checkingLine(p) + ")" : p.built ? "" : p.hasPull ? " (did not build)" : " (no pull yet)"));
            textMid(dl, cur ? 1 : 0, 12, nx, mid, p.built ? TEXT : DIM, fit(cur ? 1 : 0, 12, p.name, right - nx));
            if (r.clicked && !cur) { app.setPart((int)i, true); again(app); }
            y += px(28);
            if (cur && kids) {
                std::vector<std::pair<std::string, int>> bodies;           // name, piece index or 1000 + lump
                for (size_t k = 0; k < p.pieces.size(); ++k) bodies.push_back({p.pieces[k].name, (int)k});
                for (size_t k = 0; k < p.caught.size(); ++k) bodies.push_back({p.caught[k].name, 1000 + (int)k});
                float kx = lx + px(16), kw = lw - px(16);
                for (size_t k = 0; k < bodies.size(); ++k) {
                    const std::string& nm = bodies[k].first;
                    bool isLump = bodies[k].second >= 1000;
                    bool hid = app.scene->hidden(p, nm), sel = S.highlighted == nm, lit = S.panels.hover == nm && !S.panels.hoverFromPanel;
                    float kmid = y + px(12);
                    float ex = kx + kw - px(6) - px(22);
                    Hit kr = hit("##krow", kx, y, ex - kx, px(24), (int)(i * 4096 + k));
                    Hit er = hit("##keye", ex, kmid - px(11), px(22), px(22), (int)(i * 4096 + k));
                    if (sel || lit) dl->AddRectFilled(ImVec2(kx, y), ImVec2(kx + kw, y + px(24)), rgba(22, 32, 46, .07f), px(8));
                    else if (kr.hovered || er.hovered) dl->AddRectFilled(ImVec2(kx, y), ImVec2(kx + kw, y + px(24)), rgba(22, 32, 46, .05f), px(8));
                    float al = hid ? .4f : 1.f;
                    ImVec2 ca(kx + px(6), kmid - px(8));
                    std::string label;
                    if (isLump) {
                        Lump& c = p.caught[bodies[k].second - 1000];
                        bool none = c.noWay();
                        std::string t = std::to_string(issueNo(p, c));
                        if (none) dl->AddRectFilled(ca, ImVec2(ca.x + px(16), ca.y + px(16)), fade(NONE, al), px(4));
                        else dl->AddCircleFilled(ImVec2(ca.x + px(8), ca.y + px(8)), px(8), fade(RED, al));
                        textMid(dl, 2, 10, ca.x + px(8) - tsize(2, 10, t).x / 2, kmid, fade(WHITE, al), t);
                        label = (c.draft ? "Draft " : "Issue ") + t + " \xC2\xB7 " + mm3(c.mm3);
                        if (kr.hovered) tip(c.draft ? "Draft " + t + ": " + caught::draftLabel(c, S.ways) + ", about " + mm3(c.mm3) + "; draft, not proved"
                                                    : c.name + ", caught, " + mm3(c.mm3));
                    } else {
                        Piece& q = p.pieces[bodies[k].second];
                        dl->AddRectFilled(ca, ImVec2(ca.x + px(16), ca.y + px(16)), fade(colourOf(q.colour), al), px(5));
                        if (q.by == "guess") {                         // a proposal: light stripes
                            dl->PushClipRect(ca, ImVec2(ca.x + px(16), ca.y + px(16)), true);
                            for (float d = -px(16); d < px(16); d += px(4))
                                dl->AddLine(ImVec2(ca.x + d, ca.y + px(16)), ImVec2(ca.x + d + px(16), ca.y), rgba(255, 255, 255, .45f * al), px(2));
                            dl->PopClipRect();
                        }
                        icon(dl, roleIcon(q), ca.x + px(2.5f), ca.y + px(2.5f), px(11), fade(WHITE, al));
                        label = q.name;
                        if (kr.hovered) tip(q.name + ", " + q.role + ", goes " + movesText(q) + (q.by == "guess" ? " (proposed)" : ""));
                    }
                    float tx = ca.x + px(16 + 6);
                    textMid(dl, 0, 11.5f, tx, kmid, fade(TEXT, al), fit(0, 11.5f, label, ex - tx - px(4)));
                    if (er.hovered) dl->AddRectFilled(ImVec2(ex, kmid - px(11)), ImVec2(ex + px(22), kmid + px(11)), rgba(22, 32, 46, .08f), px(6));
                    icon(dl, hid ? "i-eye-off" : "i-eye", ex + px(3.5f), kmid - px(7.5f), px(15), er.hovered ? TEXT : DIM);
                    if (er.hovered) tip((hid ? "Show " : "Hide ") + nm);
                    if (kr.hovered || er.hovered) { if (!hid) hov_ = nm; }
                    if (er.clicked) {
                        std::string key = p.name + "/" + nm;
                        if (hid) S.hidden.erase(key);
                        else { S.hidden.insert(key); if (S.highlighted == nm) app.scene->highlight(""); }
                        app.scene->refresh();
                        again(app);
                    } else if (kr.clicked && !hid) pick(app, nm);
                    y += px(24);
                }
                y += px(4);
            }
        }
        ImGui::SetCursorScreenPos(ImVec2(x0, y));
        ImGui::Dummy(ImVec2(1, px(4)));
        ImGui::EndChild();
        ImGui::End();
    }
    void barToggle(App& app, ImDrawList* dl, float x, float y) {
        Hit r = hit("##br-toggle", x, y, px(28), px(28));
        if (r.hovered) { dl->AddRectFilled(ImVec2(x, y), ImVec2(x + px(28), y + px(28)), rgba(22, 32, 46, .06f), px(8)); tip("Show or hide the parts bar  ( B )"); }
        icon(dl, "i-panel", x + px(6), y + px(6), px(16), r.hovered ? TEXT : DIM);
        if (r.clicked) toggleBar(app);
    }

    // ---------------------------------------------------------------- the switches, as pills
    void drawPills(App& app) {
        State& S = app.state;
        struct P { const char* id; const char* ic; const char* word; bool* flag; const char* tipText; };
        P pills[] = {
            {"##pill-labels", "i-tag", "Labels", &S.labels, "Labels: name tags on the pieces  ( L )"},
            {"##pill-issues", "i-issue", "Issues", &S.issues, "Issues: caught steel on the model (pins, stripes, what holds it) and the issue list  ( I )"},
            {"##pill-ways", "i-way", "Ways", &S.ways, "Ways: the engine's proved ways out, as chips, arrows and the moving preview. Off: the way out is yours and the agent's to talk over  ( W )"},
            {"##pill-all", "i-all", "All parts", &S.allParts, "All parts: every part of the file together, where it sits, each with its tooling. The current part stays the one the tools and the timeline act on  ( A )"},
        };
        float x0 = (partsRight_ > 0 ? partsRight_ : 0) + px(8), y0 = px(10), h = px(28);
        // style.css @media (max-width: 640px): the pills show their icons only (padding 0 8px). The same when the
        // full row would reach the home button and the axes in the corner, so the two never meet.
        float widths[4], total = 0;
        auto measure = [&](bool icons) {
            total = 0;
            for (int i = 0; i < 4; ++i) {
                bool on = *pills[i].flag;
                widths[i] = icons ? px(8 + 14) + (on ? px(5 + 2 + 6) : 0) + px(8)
                                  : px(9 + 14 + 5) + tsize(0, 12, pills[i].word).x + (on ? px(5 + 2 + 6) : 0) + px(11);
                total += widths[i] + (i ? px(6) : 0);
            }
        };
        float cornerLeft = commentX_ - px(8);
        bool icons = narrow(640);
        measure(icons);
        if (!icons && x0 + total > cornerLeft) { icons = true; measure(true); }
        pillsRight_ = x0 + total;
        if (!begin("##pills", x0, y0, total, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        float x = x0;
        for (int i = 0; i < 4; ++i) {
            bool on = *pills[i].flag;
            float w = widths[i];
            Hit r = hit(pills[i].id, x, y0, w, h);
            card(dl, ImVec2(x, y0), ImVec2(x + w, y0 + h), h / 2, r.hovered ? rgba(255, 255, 255, .97f) : PANEL);
            ImU32 col = on ? ACCENT : (r.hovered ? TEXT : DIM);
            float ix = x + px(icons ? 8.f : 9.f);
            icon(dl, pills[i].ic, ix, y0 + h / 2 - px(7), px(14), col);
            float tx = ix + px(14);                                  // where the dot's gap starts
            if (!icons) { tx += px(5); textMid(dl, 0, 12, tx, y0 + h / 2, col, pills[i].word); tx += tsize(0, 12, pills[i].word).x; }
            if (on) dl->AddCircleFilled(ImVec2(tx + px(5 + 2 + 3), y0 + h / 2), px(3), ACCENT);
            if (r.hovered) tip(pills[i].tipText);
            if (r.clicked) setSwitch(app, *pills[i].flag, !on);
            x += w + px(6);
        }
        ImGui::End();
    }
    float pillsRight_ = 0;

    // ---------------------------------------------------------------- what is hidden or picked out: one chip
    void drawShown(App& app) {
        std::string t = shownWords(app);
        if (t.empty()) return;
        float x0 = (partsRight_ > 0 ? partsRight_ : 0) + px(8), y0 = px(narrow(640) ? 42.f : 44.f);
        // style.css: max-width 100vw - 340px, or 100vw - 64px under 640px; and never into the corner's axes
        float bw = tsize(1, 12, "Show all").x + px(18);
        float maxW = std::min(narrow(640) ? W_ - px(64) : W_ - px(340), W_ - px(8 + 84 + 8) - x0);
        maxW = std::max(px(120), maxW);
        float tw = std::min(tsize(0, 12, t).x, maxW - bw - px(11 + 8 + 4));
        float w = px(11) + tw + px(8) + bw + px(4), h = px(28);
        if (!begin("##shown", x0, y0, w, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(14));
        textMid(dl, 0, 12, x0 + px(11), y0 + h / 2, TEXT, fit(0, 12, t, tw + 1));
        float bx = x0 + w - px(4) - bw, by = y0 + px(3);
        Hit r = hit("##shown-all", bx, by, bw, px(22));
        dl->AddRectFilled(ImVec2(bx, by), ImVec2(bx + bw, by + px(22)), r.hovered ? ACCENT : ACCENT_SOFT, px(11));
        textMid(dl, 1, 12, bx + px(9), by + px(11), r.hovered ? WHITE : ACCENT, "Show all");
        if (r.hovered) tip("Show everything again  ( Esc )");
        if (r.clicked) showAll(app);
        ImGui::End();
    }

    // ---------------------------------------------------------------- the axes in the corner and the home button
    void drawCorner(App& app) {
        State& S = app.state;
        float n = px(84), cx0 = W_ - px(8) - n, cy0 = px(6);
        float hx = cx0 - px(26), hy = cy0 + px(4);
        if (!begin("##corner", hx, cy0, W_ - px(8) - hx, n)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        // home
        Hit hr = hit("##home", hx, hy, px(28), px(28));
        card(dl, ImVec2(hx, hy), ImVec2(hx + px(28), hy + px(28)), px(8), hr.hovered ? WHITE : PANEL);
        icon(dl, "i-home", hx + px(6), hy + px(6), px(16), hr.hovered ? TEXT : DIM);
        if (hr.hovered) tip("Home view  ( H )");
        if (hr.clicked) {
            Part* p = S.part();
            if (p) {
                V3 lo = p->envLo, hi = p->envHi;
                if (S.allParts) for (auto& q : S.parts) for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], q.envLo[k]); hi[k] = std::max(hi[k], q.envHi[k]); }
                app.viewer->home(lo, hi);
                again(app);
            }
        }
        // the axes, turning with the camera; a click on an axis end looks from there
        auto cam = app.viewer->view->Camera();
        gp_Dir d = cam->Direction(), u = cam->Up();
        gp_Vec right = gp_Vec(d).Crossed(gp_Vec(u));
        V3 R{right.X(), right.Y(), right.Z()}, U{u.X(), u.Y(), u.Z()}, E{-d.X(), -d.Y(), -d.Z()};
        float c = n / 2, L = px(26);
        struct End { int k, sg; float x, y; double z; V3 a; };
        std::vector<End> ends;
        for (int k = 0; k < 3; ++k)
            for (int sg = 1; sg >= -1; sg -= 2) {
                V3 a{0, 0, 0};
                a[k] = sg;
                ends.push_back({k, sg, cx0 + c + (float)dot3(a, R) * L, cy0 + c - (float)dot3(a, U) * L, dot3(a, E), a});
            }
        std::sort(ends.begin(), ends.end(), [](const End& a, const End& b) { return a.z < b.z; });
        Hit ar = hit("##axes", cx0, cy0, n, n);
        // a left drag that starts here turns the view, as Fusion's view cube does, with the window's one turn
        // (Viewer::dragTurn, as a drag on the model); a press and release that moved no further than the view's own
        // click threshold is still a click. The press is ImGui's, so nothing of the drag reaches the 3D view.
        ImGuiIO& io = ImGui::GetIO();
        if (ar.activated) {
            grab_ = Grab{};
            grab_.on = true;
            grab_.x = io.MouseClickedPos[0].x;
            grab_.y = io.MouseClickedPos[0].y;
            app.viewer->yawPitch(grab_.yaw, grab_.pitch);
        }
        if (grab_.on && (ar.active || ar.released) && ImGui::IsMousePosValid()) {
            float dx = io.MousePos.x - grab_.x, dy = io.MousePos.y - grab_.y;
            if (!grab_.moved && std::max(std::fabs(dx), std::fabs(dy)) > app.viewer->ctl.clickThreshold()) { grab_.moved = true; ++turns_; }
            if (grab_.moved) { grab_.dx = dx; grab_.dy = dy; grab_.pending = true; again(app); }    // turned in draw3d
        }
        bool turning = grab_.on && grab_.moved;
        if (!ar.active) grab_.on = false;
        ImVec2 m = ImGui::GetMousePos();
        int hot = -1;
        for (int i = (int)ends.size() - 1; i >= 0 && ar.hovered && !turning; --i)
            if (std::hypot(ends[i].x - m.x, ends[i].y - m.y) < px(9)) { hot = i; break; }
        if (ar.hovered && hot < 0) ImGui::SetMouseCursor(ImGuiMouseCursor_Arrow);
        if (ar.hovered) tip("Click an axis to look along it; drag to turn");
        const ImU32 cols[3] = {hex(0xe5534b), hex(0x3fa34d), hex(0x2f6bff)};
        for (int i = 0; i < (int)ends.size(); ++i) {
            auto& e = ends[i];
            float k = (float)smooth(-1, 0.4, e.z);
            if (e.sg > 0) {
                float al = 0.65f + 0.35f * k;
                dl->AddLine(ImVec2(cx0 + c, cy0 + c), ImVec2(e.x, e.y), fade(cols[e.k], al), px(2));
                dl->AddCircleFilled(ImVec2(e.x, e.y), px(i == hot ? 8.5f : 7.5f), fade(cols[e.k], al));
                std::string t(1, "XYZ"[e.k]);
                ImVec2 ts = tsize(2, 9.5f, t);
                textMid(dl, 2, 9.5f, e.x - ts.x / 2, e.y + px(0.5f), fade(WHITE, al), t);
            } else {
                float al = 0.55f + 0.25f * k;
                dl->AddCircleFilled(ImVec2(e.x, e.y), px(4.5f), fade(WHITE, al));
                dl->AddCircle(ImVec2(e.x, e.y), px(i == hot ? 5.5f : 4.5f), fade(cols[e.k], al), 0, px(1.4f));
            }
        }
        if (ar.clicked && hot >= 0 && !turning) { app.viewer->lookFrom(ends[hot].a); ++looks_; again(app); }
        // the report (globe_window.py): where the corner and each axis end are this frame, and what it did so far
        if (!app.spinning) {
            json at = json::object();
            for (auto& e : ends) at[std::string(e.sg > 0 ? "+" : "-") + "XYZ"[e.k]] = {e.x, e.y};
            app.report["panels"]["corner"] = json{{"middle", {cx0 + c, cy0 + c}}, {"rect", {cx0, cy0, cx0 + n, cy0 + n}}, {"ends", at},
                                                  {"looks", looks_}, {"turns", turns_}, {"scale", s_}, {"dpi_scale", app.viewer->dpiScale}};
        }
        ImGui::End();
    }
    int looks_ = 0, turns_ = 0;                              // clicks on an axis end that looked along it; drags that turned
    // a drag on the corner: where it was pressed, the yaw and pitch then, and the turn wanted for the next frame
    struct Grab { bool on = false, moved = false, pending = false; float x = 0, y = 0, dx = 0, dy = 0; double yaw = 0, pitch = 0; } grab_;

    // ---------------------------------------------------------------- the issue list with the demolding score
    bool issuesShut_ = false;
    std::set<std::string> open_;                             // "<part>/<lump>": opened rows, kept through a rebuild
    void drawIssues(App& app) {
        State& S = app.state;
        Part* pp = S.part();
        S.panels.listX0 = S.panels.listY0 = S.panels.listX1 = S.panels.listY1 = 0;
        if (!pp || pp->caught.empty() || !S.issues) { if (!app.spinning) app.report["panels"]["issues"] = nullptr; return; }
        Part& p = *pp;
        // style.css: 292 px wide at top 100; @media (max-width: 899px) 240 px at top 96; (max-width: 640px) 210 px.
        // Never over the parts bar: in a window narrower still, the list gives up width first.
        float w = px(narrow(640) ? 210.f : narrow(900) ? 240.f : 292.f), y0 = px(narrow(900) ? 96.f : 100.f);
        if (partsRight_ > 0) w = std::min(w, std::max(px(160), W_ - px(10) - partsRight_ - px(8)));
        float x0 = W_ - px(10) - w;
        float maxH = H_ - px(46) - px(170);
        if (maxH < px(80)) maxH = px(80);
        size_t n = p.caught.size();
        double vol = 0;
        int stuck = 0;
        std::set<std::string> reasons;
        for (auto& c : p.caught) { vol += c.mm3; if (c.noWay()) ++stuck; reasons.insert(shortReason(c, S.ways)); }
        bool scored = scoredPart(p);
        std::string same = reasons.size() == 1 && n > 1 && !p.draft ? *reasons.begin() : std::string();
        // rows first, to know the height
        float inner = w - px(8);
        std::vector<float> rowH;
        float listH = px(2);
        for (auto& c : p.caught) { float h = rowHeight(app, p, c, inner, !same.empty() && !scored); rowH.push_back(h); listH += h; }
        listH += px(5);
        float headH = px(32), sameH = (!same.empty() && !scored) ? px(18) : 0;
        float h = headH + (issuesShut_ ? 0 : sameH + listH + px(1));
        h = std::min(h, maxH);
        S.panels.listX0 = x0; S.panels.listY0 = y0; S.panels.listX1 = x0 + w; S.panels.listY1 = y0 + h;
        if (!begin("##issues", x0, y0, w, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(12));
        float mid = y0 + headH / 2;
        std::string title = n == 1 ? "1 caught" : std::to_string(n) + " caught";
        textMid(dl, 1, 12, x0 + px(10), mid, TEXT, title);
        float tx = x0 + px(10) + tsize(1, 12, title).x;
        std::string vs = p.draft ? std::string() : " \xC2\xB7 " + mm3(vol);       // a draft's total is only a rough one
        textMid(dl, 0, 12, tx, mid, DIM, vs);
        tx += tsize(0, 12, vs).x + px(8);
        float bx = x0 + w - px(4) - px(22);
        // the number first: the lowest demolding score on this part
        Line ik;
        if (p.draft) ik.push_back({"draft, not proved", TEXT, 1});          // said once, for every row below
        else if (scored) {
            Lowest lo = lowest(p);
            if (lo.ok) {
                ik.push_back({n == 1 ? "score " : "lowest ", DIM, 0});
                ik.push_back({std::to_string(lo.value), TEXT, 2});
                if (lo.pending) {
                    int k = 0;
                    for (auto& c : p.caught) if (hasScore(p, c) && pending(c)) ++k;
                    ik.push_back({" \xC2\xB7 " + std::to_string(k) + " scoring", FAINT, 0});
                }
            } else ik.push_back({"scoring\xE2\x80\xA6", FAINT, 0});
        } else if (S.ways && !p.draft) {            // a draft's lumps have no proved ways to count
            std::string t = stuck == 0 ? (n == 1 ? "a way out to decide" : "each has a way out") : stuck == (int)n ? "no way out"
                            : std::to_string(n - stuck) + " with a way out, " + std::to_string(stuck) + " without";
            ik.push_back({t, stuck ? NONE : DIM, stuck ? 1 : 0});
        }
        if (!app.spinning) {                                 // what the list says, for checks (--report)
            std::string says;
            for (auto& b : ik) says += b.text;
            json rows = json::array();
            for (auto& c : p.caught)
                rows.push_back({{"n", issueNo(p, c)}, {"words", shortReason(c, S.ways)}, {"draft", c.draft},
                                {"move", c.draft && !c.action.empty() ? json("proposed " + c.action) : json()}});
            app.report["panels"]["issues"] = {{"part", p.name}, {"title", title + vs}, {"says", says}, {"folded", issuesShut_}, {"rows", rows}};
        }
        float ikW = 0;
        for (auto& b : ik) ikW += tsize(b.weight, b.weight ? 12.f : 11.f, b.text).x;
        float ix = std::max(tx, bx - px(8) - ikW), ikEnd = bx - px(8);
        // style.css .ik: one line, cut with an ellipsis when the list is narrow
        for (auto& b : ik) {
            float sz = b.weight ? 12.f : 11.f;
            if (ix >= ikEnd - px(4)) break;
            std::string t = fit(b.weight, sz, b.text, ikEnd - ix + 0.5f);      // + half a pixel: rounding when it fits exactly
            textMid(dl, b.weight, sz, ix, mid, b.col, t);
            ix += tsize(b.weight, sz, t).x;
            if (t != b.text) break;
        }
        Hit fr = hit("##fold", bx, mid - px(11), px(22), px(22));
        if (fr.hovered) { dl->AddRectFilled(ImVec2(bx, mid - px(11)), ImVec2(bx + px(22), mid + px(11)), rgba(22, 32, 46, .06f), px(8)); tip(issuesShut_ ? "Show the list" : "Fold the list"); }
        icon(dl, issuesShut_ ? "i-chev-right" : "i-down", bx + px(4), mid - px(7), px(14), fr.hovered ? TEXT : DIM);
        if (fr.clicked) { issuesShut_ = !issuesShut_; again(app); }
        if (!issuesShut_) {
            float y = y0 + headH;
            if (sameH > 0) { textMid(dl, 0, 11, x0 + px(10), y + px(7), DIM, fit(0, 11, "All " + same + ".", w - px(20))); y += sameH; }
            dl->AddLine(ImVec2(x0, y + 0.5f), ImVec2(x0 + w, y + 0.5f), LINE, std::max(1.f, s_));
            ImGui::SetCursorScreenPos(ImVec2(x0, y + px(1)));
            ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
            ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(0, 0));
            ImGui::BeginChild("##il", ImVec2(w, std::max(px(10), y0 + h - y - px(1))), 0, ImGuiWindowFlags_NoBackground);
            ImGui::PopStyleVar(2);
            ImDrawList* cl = ImGui::GetWindowDrawList();
            float ry = ImGui::GetCursorScreenPos().y + px(2);
            for (size_t k = 0; k < n; ++k) {
                drawRow(app, cl, p, p.caught[k], (int)k, x0 + px(4), ry, inner, rowH[k], !same.empty() && !scored);
                ry += rowH[k];
            }
            ImGui::SetCursorScreenPos(ImVec2(x0, ry));
            ImGui::Dummy(ImVec2(1, px(5)));
            ImGui::EndChild();
        }
        ImGui::End();
    }

    // the opened part of a scored row: lines of words, wrapped
    struct Det { std::string text; ImU32 col; int weight; float size; float indent; bool bullet; float gapAbove; };
    std::vector<Det> details(App& app, const Part& p, const Lump& c) const {
        const State& S = app.state;
        std::vector<Det> d;
        bool pend = pending(c);
        if (!pend) {
            Band b = band(scoreBand(c));
            d.push_back({std::string(b.word) + ": " + b.means, DIM, 3, 11, 0, false, 2});      // weight 3: the band line
        }
        int facts = 0;
        if (c.score.is_object() && c.score.contains("because") && c.score["because"].is_array())
            for (auto& f : c.score["because"]) { std::string t = factText(f, S.ways); if (!t.empty()) { d.push_back({t, TEXT, 0, 11, 12, true, facts ? 1.f : 2.f}); ++facts; } }
        if (!facts && pend) d.push_back({"Being scored with the ways out.", DIM, 0, 11, 0, false, 2});
        d.push_back({cap1(shortReason(c, S.ways)) + ".", DIM, 0, 11, 0, false, 3});
        if (S.ways) {
            if (c.ways.empty()) d.push_back({"No proved way out.", NONE, 1, 11, 0, false, 3});
            else d.push_back({c.ways.size() == 1 ? "PROVED WAY OUT" : "PROVED WAYS OUT", FAINT, 0, 10.5f, 0, false, 5});
        }
        return d;
    }
    // chips laid out in rows: returns the height they take
    float chipsLayout(const Part& p, const Lump& c, float w, std::vector<ImVec4>* rects) const {
        float x = 0, y = 0, rowH = px(20), gap = px(4);
        for (auto& wj : c.ways) {
            float cw = tsize(0, 11, wayChip(p, c, wj)).x + px(16);
            if (x > 0 && x + cw > w) { x = 0; y += rowH + gap; }
            if (rects) rects->push_back(ImVec4(x, y, cw, rowH));
            x += cw + gap;
        }
        return c.ways.empty() ? 0 : y + rowH;
    }
    float rowHeight(App& app, const Part& p, const Lump& c, float w, bool sameReason) const {
        const State& S = app.state;
        if (hasScore(p, c)) {
            float h = px(27);
            if (open_.count(p.name + "/" + c.name)) {
                float tw = w - px(32 + 8);
                for (auto& d : details(app, p, c)) h += px(d.gapAbove) + tsize(d.weight, d.size, d.text, tw - px(d.indent)).y;
                if (S.ways && !c.ways.empty()) h += px(3) + chipsLayout(p, c, tw, nullptr);
                h += px(7);
            }
            return h;
        }
        float h = px(27);
        if (S.ways && !c.ways.empty()) {
            float cx = px(6 + 19 + 7) + tsize(1, 12, mm3(c.mm3)).x + px(7);
            float ch = chipsLayout(p, c, w - cx - px(6), nullptr);
            h = std::max(h, ch + px(8));
        }
        if (!sameReason) h += px(15);
        return h;
    }
    void drawRow(App& app, ImDrawList* dl, Part& p, Lump& c, int k, float x, float y, float w, float h, bool sameReason) {
        State& S = app.state;
        bool scoredRow = hasScore(p, c), isOpen = open_.count(p.name + "/" + c.name) > 0;
        bool none = c.noWay(), wee = tiny(p, c);
        bool lit = S.panels.hover == c.name || S.highlighted == c.name;
        Hit r = hit("##irow", x, y, w, scoredRow ? px(27) : h, k);
        if (r.hovered && !app.scene->hidden(p, c.name)) hov_ = c.name;
        // background
        if (scoredRow) {
            if (isOpen) dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h), rgba(22, 32, 46, .035f), px(8));
            if (r.hovered || lit) dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + (isOpen ? h : px(27))), rgba(22, 32, 46, .05f), px(8));
        } else if (r.hovered || lit) dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h), none ? rgba(124, 29, 24, .09f) : rgba(229, 72, 63, .08f), px(8));
        float mid = y + px(13.5f);
        // the number
        float pnR = wee ? px(8) : px(9.5f);
        ImVec2 pc(x + px(6) + px(9.5f), mid);
        ImU32 col = none ? NONE : RED;
        if (none) {
            ImVec2 a(pc.x - pnR, pc.y - pnR), b(pc.x + pnR, pc.y + pnR);
            dl->AddRectFilled(a, b, wee ? WHITE : col, px(5));
            if (wee) dl->AddRect(a, b, col, px(5), 0, px(1.5f));
        } else {
            dl->AddCircleFilled(pc, pnR, wee ? WHITE : col);
            if (wee) dl->AddCircle(pc, pnR - px(0.75f), col, 0, px(1.5f));
        }
        std::string num = std::to_string(issueNo(p, c));
        float ns = wee ? 9.5f : 11;
        textMid(dl, 2, ns, pc.x - tsize(2, ns, num).x / 2, mid, wee ? col : WHITE, num);
        float sx = x + px(6 + 19 + 7);
        std::string sz = mm3(c.mm3);
        textMid(dl, 1, 12, sx, mid, TEXT, sz);
        float after = sx + std::max(px(62), tsize(1, 12, sz).x) + px(7);
        if (scoredRow) {
            // the score at the right: a four-step meter in ink, the number, the band's word; then the chevron
            float right = x + w - px(6) - px(14);
            icon(dl, isOpen ? "i-down" : "i-chev-right", right, mid - px(7), px(14), isOpen ? DIM : FAINT);
            right -= px(7);
            if (pending(c)) {
                float bw = std::max(px(38), tsize(0, 11, "scoring").x);
                textMid(dl, 0, 11, right - bw, mid, FAINT, "scoring");
                float dx = right - bw - px(5) - px(18);
                for (int i = 0; i < 3; ++i) dl->AddCircleFilled(ImVec2(dx + px(3.f + 6 * i), mid), px(1.4f), FAINT);
                if (r.hovered && io().MousePos.x > dx) tip("The score comes with the ways out; it is still being worked out.");
            } else {
                Band b = band(scoreBand(c));
                float bw = std::max(px(38), tsize(0, 11, b.word).x);
                textMid(dl, 0, 11, right - bw, mid, DIM, b.word);
                std::string v = std::to_string(scoreValue(c));
                float vw = std::max(px(20), tsize(2, 13, v).x);
                float vx = right - bw - px(5) - vw;
                textMid(dl, 2, 13, vx + vw - tsize(2, 13, v).x, mid, TEXT, v);
                float mx = vx - px(5) - px(4 * 3.5f + 3 * 1.5f);
                for (int i = 0; i < 4; ++i) {
                    float hh = px(5.f + 2 * i);
                    ImVec2 a(mx + i * px(5), mid + px(5.5f) - hh);
                    dl->AddRectFilled(a, ImVec2(a.x + px(3.5f), mid + px(5.5f)), i < b.steps ? INK : rgba(22, 32, 46, .14f), px(1));
                }
                if (r.hovered && io().MousePos.x > mx)
                    tip("Demolding score " + v + " of 100. " + b.word + ": " + b.means);
            }
            if (r.clicked) {                                       // one click down: the facts; picks the lump out
                std::string key = p.name + "/" + c.name;
                if (isOpen) open_.erase(key); else open_.insert(key);
                if (!app.scene->hidden(p, c.name)) { app.scene->highlight(c.name); }
                again(app);
            }
            if (isOpen) {
                float tx = x + px(32), tw = w - px(32 + 8), ty = y + px(27);
                for (auto& d : details(app, p, c)) {
                    ty += px(d.gapAbove);
                    if (d.bullet) dl->AddCircleFilled(ImVec2(tx + px(4), ty + px(d.size * 0.62f)), px(1.6f), d.col);
                    if (d.text.rfind("PROVED", 0) == 0) textTop(dl, 0, d.size, tx, ty, d.col, d.text);
                    else if (d.weight == 3) {
                        // the band's word in ink, its meaning dim
                        size_t k2 = d.text.find(": ") + 2;
                        std::string head = d.text.substr(0, k2);
                        float hw = tsize(1, 11, head).x;
                        textTop(dl, 1, 11, tx, ty, TEXT, head);
                        std::string rest = d.text.substr(k2);
                        // wrap the meaning on its own, the first line after the word
                        float firstW = tw - hw;
                        ImFont* f = font(0);
                        const char* s0 = rest.c_str();
                        const char* e = s0 + rest.size();
                        const char* cut = f->CalcWordWrapPosition(11 * s_, s0, e, firstW);
                        std::string l1(s0, cut);
                        textTop(dl, 0, 11, tx + hw, ty, DIM, l1);
                        while (cut < e && *cut == ' ') ++cut;
                        if (cut < e) textTop(dl, 0, 11, tx, ty + tsize(0, 11, "A").y, DIM, std::string(cut), tw);
                    } else textTop(dl, d.weight, d.size, tx + px(d.indent), ty, d.col, d.text, tw - px(d.indent));
                    ty += tsize(d.weight, d.size, d.text, tw - px(d.indent)).y;
                }
                if (S.ways && !c.ways.empty()) {
                    ty += px(3);
                    std::vector<ImVec4> rects;
                    chipsLayout(p, c, tw, &rects);
                    drawChips(app, dl, p, c, tx, ty, rects, k);
                }
            }
        } else {
            float rx = after;
            if (none && S.ways) { textMid(dl, 1, 12, rx, mid, NONE, "no way out"); rx += tsize(1, 12, "no way out").x + px(7); }
            if (S.ways && !c.ways.empty()) {
                std::vector<ImVec4> rects;
                float cw = x + w - px(6) - rx;
                chipsLayout(p, c, cw, &rects);
                float rowW = 0;
                for (auto& rc : rects) if (rc.y == 0) rowW = std::max(rowW, rc.x + rc.z);
                drawChips(app, dl, p, c, x + w - px(6) - rowW, y + px(4), rects, k);
            }
            if (c.draft) {                                         // the proposed move, in the colour of a proposal
                std::string mv = c.action.empty() ? std::string("no move proposed") : "proposed " + c.action + (S.ways ? " " + dirText(c.actionDir) : std::string());
                mv = fit(0, 11, mv, x + w - px(6) - rx);
                textMid(dl, 0, 11, x + w - px(6) - tsize(0, 11, mv).x, mid, c.action.empty() ? DIM : hex(0xb7791f), mv);
            }
            if (!sameReason) textMid(dl, 0, 11, x + px(6 + 26), y + h - px(9), DIM, fit(0, 11, shortReason(c, S.ways), w - px(40)));
            if (r.clicked && !app.scene->hidden(p, c.name)) pick(app, c.name);
        }
    }
    void drawChips(App& app, ImDrawList* dl, const Part& p, const Lump& c, float x, float y, const std::vector<ImVec4>& rects, int k) {
        for (size_t i = 0; i < rects.size() && i < c.ways.size(); ++i) {
            ImVec2 a(x + rects[i].x, y + rects[i].y), b(a.x + rects[i].z, a.y + rects[i].w);
            Hit r = hit("##way", a.x, a.y, rects[i].z, rects[i].w, k * 64 + (int)i);
            dl->AddRectFilled(a, b, r.hovered ? WAY : rgba(26, 158, 75, .08f), px(10));
            dl->AddRect(a, b, WAY, px(10), 0, std::max(1.f, s_));
            textMid(dl, 0, 11, a.x + px(8), (a.y + b.y) / 2, r.hovered ? WHITE : WAY_TEXT, wayChip(p, c, c.ways[i]));
            if (r.hovered) {
                wayLump_ = c.name;
                wayIdx_ = (int)i;
                tip("Rest here to see issue " + std::to_string(issueNo(p, c)) + " go out this way. Nothing is decided.");
            }
        }
        (void)app;
    }
    std::string wayLump_;
    int wayIdx_ = -1;

    // ---------------------------------------------------------------- navigation, bottom centre above the timeline
    bool zoomDrag_ = false;
    float navTop_ = 0;
    void drawNav(App& app) {
        State& S = app.state;
        float bw = px(30), bh = px(28), w = px(3) + bw + px(2) + bw + px(2 + 7 + 2) + bw + px(3), h = px(34);
        float x0 = std::round((W_ - w) / 2), y0 = H_ - px(46) - px(10) - h;
        navTop_ = y0;
        S.panels.navX0 = x0; S.panels.navY0 = y0; S.panels.navX1 = x0 + w; S.panels.navY1 = y0 + h;
        if (!begin("##nav", x0, y0, w, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(12));
        float x = x0 + px(3), y = y0 + px(3);
        auto button = [&](const char* id, const char* ic, bool on, bool green, const std::string& words) {
            Hit r = hit(id, x, y, bw, bh);
            ImU32 bg = 0, col = DIM;
            if (on) { bg = green ? rgba(26, 158, 75, .12f) : ACCENT_SOFT; col = green ? WAY : ACCENT; }
            else if (r.hovered) { bg = rgba(22, 32, 46, .06f); col = TEXT; }
            if (bg) dl->AddRectFilled(ImVec2(x, y), ImVec2(x + bw, y + bh), bg, px(9));
            icon(dl, ic, x + (bw - px(16)) / 2, y + (bh - px(16)) / 2, px(16), col);
            if (r.hovered) tip(words);
            x += bw + px(2);
            return r.clicked;
        };
        if (button("##nav-zoom", "n-zoom", zoomDrag_, false, "Zoom: lit, a drag up and down zooms  ( wheel )")) {
            zoomDrag_ = !zoomDrag_;
            auto& g = app.viewer->ctl.ChangeMouseGestureMap();
            g.Bind(Aspect_VKeyMouse_LeftButton, zoomDrag_ ? AIS_MouseGesture_Zoom : AIS_MouseGesture_RotateOrbit);
            again(app);
        }
        if (button("##nav-fit", "n-fit", false, false, "Fit the mold in view  ( F )")) {
            Part* p = S.part();
            if (p) { app.viewer->fit(p->envLo, p->envHi); again(app); }
        }
        dl->AddLine(ImVec2(x + px(3), y + px(5)), ImVec2(x + px(3), y + px(23)), LINE_STRONG, std::max(1.f, s_));
        x += px(7);
        bool seen = app.viewer->spaceEvents > 0;
        button("##nav-3d", "n-3d", seen, true, seen ? "3D mouse: in use" : "3D mouse: none seen yet. One works as soon as it moves.");
        ImGui::End();
    }

    // ---------------------------------------------------------------- before a result, or when the tool server is away
    // While a part's exact build is still going on (or ended without a proved result) the tool server says so in
    // mold.json; the line says it in place of the caption, and nothing of that build is drawn as caught.
    static std::string checkingLine(const Part& p) {
        return (p.checkingStage == "stopped" ? "No proved build: " : "Checking: ") + p.checking;
    }
    bool words_ = false;                                     // the words line (off: the owner had the caption removed)
    void drawStatus(App& app) {
        State& S = app.state;
        std::string t;
        ImU32 col = DIM;
        bool checking = false;
        if (!S.shown || !S.connected) t = S.status;
        else if (S.part() && !S.part()->checking.empty()) { t = checkingLine(*S.part()); col = TEXT; checking = true; }   // the exact build is still going on
        else if (words_ && !S.text.empty()) { t = S.text; col = TEXT; }
        if (!app.spinning) app.report["panels"]["status_line"] = t;
        if (t.empty()) return;
        float x0 = (partsRight_ > 0 ? partsRight_ : 0) + px(10), h = px(26);
        float maxW = std::max(px(120), (W_ - px(240)) / 2 - x0);
        float w = std::min(tsize(0, 12, t).x, maxW) + px(22);
        float y0 = H_ - px(46) - px(10) - h;
        if (checking) {      // the exact build is still going on: a line of its own, centred just above the navigation,
                             // so it is never squeezed beside the parts list or hidden under the navigation buttons
            maxW = std::max(px(120), W_ - px(48) - px(22));
            w = std::min(tsize(0, 12, t).x, maxW) + px(22);
            x0 = std::round((W_ - w) / 2);
            y0 = (navTop_ > 0 ? navTop_ : H_ - px(46) - px(10) - px(34)) - px(8) - h;
        }
        if (!begin("##status", x0, y0, w, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(13));
        textMid(dl, 0, 12, x0 + px(11), y0 + h / 2, col, fit(0, 12, t, w - px(22)));
        if (hit("##statust", x0, y0, w, h).hovered && tsize(0, 12, t).x > maxW) tip(t);
        ImGui::End();
    }

    // ---------------------------------------------------------------- a tooltip after the cursor rests
    std::string tipWanted_, tipText_;
    double tipSince_ = 0;
    void drawTip(App& app) {
        if (tipWanted_ != tipText_) { tipText_ = tipWanted_; tipSince_ = now_; }
        if (tipText_.empty() || ImGui::IsMouseDown(0) || !app.pictureJobs.empty()) return;
        if (now_ - tipSince_ < 0.5) { again(app); return; }
        ImDrawList* dl = ImGui::GetForegroundDrawList();
        float maxW = px(320);
        ImVec2 ts = tsize(0, 11.5f, tipText_, maxW);
        float w = ts.x + px(18), h = ts.y + px(10);
        ImVec2 m = ImGui::GetMousePos();
        float x = (float)clampd(m.x + px(12), px(4), W_ - w - px(4)), y = m.y + px(20);
        if (y + h > H_ - px(4)) y = m.y - h - px(10);
        shadow(dl, ImVec2(x, y), ImVec2(x + w, y + h), px(8));
        dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h), TIP, px(8));
        textTop(dl, 0, 11.5f, x + px(9), y + px(5), TIP_TEXT, tipText_, maxW);
    }

    // ---------------------------------------------------------------- the Comment button and its card (new here)
    // A pill beside the home button (C) opens a card: a box for the comment, a name line (remembered), Save and
    // Cancel. Save sends the words to the tool server's `comment` tool, which asks this window for its state and a
    // picture (the card is left out of that frame) and saves both in the feedback folder. While the card is open the
    // keyboard is the card's: no key reaches the app's own (S, L, I, W, A, B, H, F, Space, arrows...).
    bool commentOpen_ = false, commentFocus_ = false, commentDropChars_ = false;
    float commentX_ = 0, commentW_ = 0;
    bool commentIcons_ = false;
    static const int MOST_CHARS = 4000;        // the tool's limit, in characters of any script
    char textBuf_[MOST_CHARS * 4 + 1] = {0};   // room for 4,000 characters even at four bytes each (UTF-8)
    bool atMost_ = false;                      // the box is full: the card says so
    // keeps the box to 4,000 characters (not bytes): anything typed or pasted past that is taken off, and said
    static int limitChars(ImGuiInputTextCallbackData* d) {
        auto* self = (Panels*)d->UserData;
        int chars = 0, cut = -1;
        for (int i = 0; i < d->BufTextLen; ++i)
            if (((unsigned char)d->Buf[i] & 0xC0) != 0x80 && ++chars > MOST_CHARS) { cut = i; break; }
        if (cut >= 0) { d->DeleteChars(cut, d->BufTextLen - cut); self->atMost_ = true; }
        else self->atMost_ = chars >= MOST_CHARS;
        return 0;
    }
    char nameBuf_[81] = {0};
    std::string commentName_;                  // the name line as last saved (remembered in prometheus-panels.json)
    std::shared_ptr<CommentReply> pending_;
    std::string commentNote_;                  // the card's line under the box: saved, refused, or the server away
    bool commentOk_ = false, testing_ = false, cardShownEvent_ = false;
    int lastSaved_ = 0;
    std::string feedbackFolder_;

    void placeCommentPill() {
        float hx = W_ - px(8 + 84 + 26);                     // the home button's left (drawCorner)
        commentIcons_ = narrow(640);
        commentW_ = commentIcons_ ? px(8 + 14 + 8) : px(9 + 14 + 5) + tsize(0, 12, "Comment").x + px(11);
        commentX_ = hx - px(6) - commentW_;
    }
    json commentLook(App& app) {                             // what the card must never change: for the checks
        State& S = app.state;
        return json{{"switches", {{"labels", S.labels}, {"issues", S.issues}, {"ways", S.ways}, {"all_parts", S.allParts}}},
                    {"cut", S.section.on}, {"opening", S.opening}, {"view", app.viewer->viewJson()}, {"highlighted", S.highlighted},
                    {"hidden", (int)S.hidden.size()}, {"title", windowTitle(app)}, {"bar", barOpen_}, {"playing", S.panels.playing}, {"part", S.part() ? S.part()->name : ""}};
    }
    static std::string windowTitle(App& app) {
        wchar_t t[256] = {0};
        GetWindowTextW(app.hwnd, t, 256);
        return utf8(t);
    }
    void commentEvent(App& app, const std::string& what, json more = json::object()) {
        more["what"] = what;
        more["look"] = commentLook(app);
        more["text"] = std::string(textBuf_);
        more["rects"] = app.report["comment"]["rects"];
        more["window"] = {W_, H_, partsRight_};
        more["note"] = commentNote_;
        more["at_most"] = atMost_;
        app.report["comment"]["events"].push_back(more);
        // --test panels.comment_out=FILE: the card's events as they happen (the section test's own record has no
        // switches, and --report is written before a scripted test ends)
        auto t = app.opt.test.find("panels.comment_out");
        if (t != app.opt.test.end()) { std::ofstream f(wide(t->second), std::ios::binary); f << app.report["comment"].dump(1); }
    }
    void openComment(App& app, bool byKey) {
        if (commentOpen_) return;
        commentOpen_ = commentFocus_ = true;
        commentDropChars_ = byKey;                            // the C that opened it must not land in the box
        cardShownEvent_ = testing_;
        // --test panels.comment_prefill=FILE: the box starts with that UTF-8 text (to try the 4,000 character limit in
        // scripts other than Latin, which the scripted typing cannot send)
        if (auto t = app.opt.test.find("panels.comment_prefill"); t != app.opt.test.end() && !textBuf_[0]) {
            std::ifstream f(wide(t->second), std::ios::binary);
            std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
            snprintf(textBuf_, sizeof textBuf_, "%s", text.c_str());
        }
        if (commentOk_) { commentNote_.clear(); commentOk_ = false; }    // after a save: a fresh card, Save and Cancel
        commentEvent(app, "open");
        again(app);
    }
    void closeComment(App& app) {
        commentOpen_ = false;
        commentEvent(app, "closed");
        again(app);
    }
    std::string feedbackFolder(App& app) {
        if (feedbackFolder_.empty()) {
            std::string root = app.helper ? app.helper->root() : std::string();
            if (root.empty()) root = findRoot(exeFolder());
            feedbackFolder_ = root.empty() ? std::string() : root + "\\feedback";
        }
        return feedbackFolder_;
    }
    void saveComment(App& app) {
        if (pending_) return;
        std::string t = textBuf_;
        size_t a = t.find_first_not_of(" \t\r\n"), b = t.find_last_not_of(" \t\r\n");
        if (a == std::string::npos) { commentNote_ = "Write something first: what you did and what you saw."; commentOk_ = false; return; }
        t = t.substr(a, b - a + 1);
        std::string who = nameBuf_;
        while (!who.empty() && std::isspace((unsigned char)who.back())) who.pop_back();
        while (!who.empty() && std::isspace((unsigned char)who.front())) who.erase(0, 1);
        if (who != commentName_) { commentName_ = who; saveIfChanged(app); }
        commentNote_ = "Saving\xE2\x80\xA6";
        commentOk_ = false;
        commentEvent(app, "save");
        pending_ = sendComment(app.opt.port, t, who, app.hwnd);
        again(app);
    }
    void commentReplied(App& app) {
        bool reached;
        json answer;
        {
            std::lock_guard<std::mutex> l(pending_->m);
            if (!pending_->done) { return; }
            reached = pending_->reached;
            answer = pending_->answer;
        }
        pending_.reset();
        if (!reached) {
            commentOk_ = false;
            commentNote_ = "The tool server is not answering, so this was not saved. Your words are still here: try Save again once the app is back.";
            commentEvent(app, "unreached");
        } else if (answer.contains("error")) {
            commentOk_ = false;
            commentNote_ = answer.value("say", std::string("The comment was not saved."));
            commentEvent(app, "refused", json{{"say", commentNote_}});
        } else {
            commentOk_ = true;
            lastSaved_ = answer.value("number", 0);
            commentNote_ = "Saved as comment " + std::to_string(lastSaved_) + " in the feedback folder" +
                           (answer.contains("picture") && answer["picture"].is_string() ? ", with a picture." : ", without a picture.");
            textBuf_[0] = 0;
            atMost_ = false;
            commentFocus_ = true;
            commentEvent(app, "saved", json{{"say", answer.value("say", std::string())}, {"file", answer.value("file", std::string())},
                                            {"picture", answer.contains("picture") ? answer["picture"] : json()}});
        }
        again(app);
    }

    void drawCommentPill(App& app) {
        testing_ = app.opt.test.count("panels.comment_out") > 0;     // the card's places, for scripted tests only
        float x0 = commentX_, y0 = px(10), h = px(28), w = commentW_;
        if (!begin("##comment-pill", x0, y0, w, h)) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        Hit r = hit("##comment", x0, y0, w, h);
        card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), h / 2, r.hovered ? rgba(255, 255, 255, .97f) : PANEL);
        ImU32 col = commentOpen_ ? ACCENT : (r.hovered ? TEXT : DIM);
        float ix = x0 + px(commentIcons_ ? 8.f : 9.f);
        icon(dl, "i-comment", ix, y0 + h / 2 - px(7), px(14), col);
        if (!commentIcons_) textMid(dl, 0, 12, ix + px(14 + 5), y0 + h / 2, col, "Comment");
        if (r.hovered) tip("Comment: write what you found. It is saved in the feedback folder with a picture of the window; nothing is sent  ( C )");
        if (r.clicked) { if (commentOpen_) closeComment(app); else openComment(app, false); }
        if (testing_) app.report["comment"]["rects"]["pill"] = {x0 + w / 2, y0 + h / 2};
        ImGui::End();
    }

    void drawComment(App& app) {
        if (pending_) commentReplied(app);
        if (!commentOpen_) return;
        ImGuiIO& io = ImGui::GetIO();
        io.WantCaptureKeyboard = true;                        // the keys are the card's while it is open (main.cpp asks this)
        // the picture the comment tool asks for is taken from this frame: the card is drawn see-through, still there for
        // ImGui (so the box keeps the keyboard) but not in the pixels
        float ca = app.pictureJobs.empty() ? 1.f : 0.f;
        // where it goes: under the Comment pill, right-aligned with it, clear of the parts bar when there is room; in
        // a small window the box shrinks, then the line under the title goes, then the card moves up, so Save and
        // Cancel always stay on screen (down to 640 x 400)
        float x1 = std::min(commentX_ + commentW_, W_ - px(8)), pad = px(14);
        float w = std::min(px(340), x1 - px(8));
        if (partsRight_ > 0 && x1 - w < partsRight_ + px(8) && x1 - (partsRight_ + px(8)) >= px(260)) w = x1 - (partsRight_ + px(8));
        float x0 = x1 - w, tw = w - 2 * pad;
        std::string note = commentNote_;
        if (atMost_ && !commentOk_ && note.rfind("Saving", 0) != 0)
            note = "That is the most one comment holds: 4,000 characters. Save this one, then write the rest in a new comment.";
        std::string sub = "What did you do, and what did you see? It is saved on this computer, with a picture of the window. Nothing is sent.";
        float subH = tsize(0, 11.5f, sub, tw).y, nameH = px(30);
        float noteH = note.empty() ? 0 : tsize(0, 11.5f, note, tw).y + px(commentOk_ ? 22.f : 6.f);
        float top = px(10 + 28 + 6), bottom = H_ - px(6);
        auto heightWith = [&](float box, bool withSub) {
            return pad + px(18) + px(4) + (withSub ? subH + px(10) : 0.f) + box + px(10) + px(16) + nameH + px(10) + noteH + px(30) + pad;
        };
        bool withSub = true;
        float boxH = px(100);
        if (heightWith(boxH, true) > bottom - top) boxH = std::max(px(44), px(100) - (heightWith(px(100), true) - (bottom - top)));
        if (heightWith(boxH, true) > bottom - top) withSub = false;
        if (!withSub) boxH = std::clamp(px(100) - (heightWith(px(100), false) - (bottom - top)), px(36), px(100));
        float h = heightWith(boxH, withSub);
        float y0 = std::max(px(4), std::min(top, bottom - h));
        ImGui::SetNextWindowPos(ImVec2(x0, y0));
        ImGui::SetNextWindowSize(ImVec2(w, h));
        if (commentFocus_) ImGui::SetNextWindowFocus();
        ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
        ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0);
        ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(0, 0));
        bool shown = ImGui::Begin("##comment-card", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoSavedSettings |
                                                                  ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoScrollWithMouse);
        ImGui::PopStyleVar(3);
        if (!shown) { ImGui::End(); return; }
        ImDrawList* dl = ImGui::GetWindowDrawList();
        if (ca > 0) card(dl, ImVec2(x0, y0), ImVec2(x0 + w, y0 + h), px(12), PANEL_SOLID);
        float x = x0 + pad, y = y0 + pad;
        textTop(dl, 1, 13, x, y, fade(TEXT, ca), "Comment");
        y += px(18 + 4);
        if (withSub) {
            textTop(dl, 0, 11.5f, x, y, fade(DIM, ca), sub, tw);
            y += subH + px(10);
        }

        // the two boxes, in the browser's input look: white, a thin line, round corners
        ImGui::PushStyleVar(ImGuiStyleVar_Alpha, ca);
        ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, px(8));
        ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, std::max(1.f, s_));
        ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, ImVec2(px(8), px(6)));
        ImGui::PushStyleColor(ImGuiCol_FrameBg, WHITE);
        ImGui::PushStyleColor(ImGuiCol_FrameBgHovered, WHITE);
        ImGui::PushStyleColor(ImGuiCol_FrameBgActive, WHITE);
        ImGui::PushStyleColor(ImGuiCol_Border, LINE_STRONG);
        ImGui::PushStyleColor(ImGuiCol_Text, TEXT);
        ImGui::PushStyleColor(ImGuiCol_TextSelectedBg, ACCENT_SOFT);
        ImGui::PushFont(reg_, 13.0f);
        if (commentDropChars_) { io.InputQueueCharacters.resize(0); commentDropChars_ = false; }
        std::string before = textBuf_;                        // Esc in a box may put the words back as they were: keep them
        ImGui::SetCursorScreenPos(ImVec2(x, y));
        if (commentFocus_) { ImGui::SetKeyboardFocusHere(); commentFocus_ = false; }
        bool sending = pending_ != nullptr;
        ImGui::InputTextMultiline("##comment-text", textBuf_, sizeof textBuf_, ImVec2(tw, boxH),
                                  (sending ? ImGuiInputTextFlags_ReadOnly : 0) | ImGuiInputTextFlags_CallbackEdit, &Panels::limitChars, this);
        bool ctrlEnter = ImGui::IsItemDeactivated() && io.KeyCtrl && ImGui::IsKeyPressed(ImGuiKey_Enter, false);
        if (textBuf_[0] && commentOk_ && std::string(textBuf_) != before) { commentNote_.clear(); commentOk_ = false; }
        if (testing_) app.report["comment"]["rects"]["box"] = {x + tw / 2, y + boxH / 2};
        if (!textBuf_[0]) {                                   // a faint hint in the empty box
            ImGui::GetWindowDrawList()->AddText(font(0), 13 * s_, ImVec2(x + px(9), y + px(6)), fade(FAINT, ca),
                                                "For example: the cut jumped when I dragged its arrow.");
        }
        y += boxH + px(10);
        ImGui::PopFont();
        textTop(dl, 0, 11.5f, x, y, fade(DIM, ca), "Your name (optional, remembered)");
        y += px(16);
        ImGui::PushFont(reg_, 13.0f);
        ImGui::SetCursorScreenPos(ImVec2(x, y));
        ImGui::SetNextItemWidth(tw);
        ImGui::InputText("##comment-name", nameBuf_, sizeof nameBuf_, sending ? ImGuiInputTextFlags_ReadOnly : 0);
        ctrlEnter = ctrlEnter || (ImGui::IsItemDeactivated() && io.KeyCtrl && ImGui::IsKeyPressed(ImGuiKey_Enter, false));
        if (testing_) app.report["comment"]["rects"]["name"] = {x + tw / 2, y + nameH / 2};
        ImGui::PopFont();
        ImGui::PopStyleColor(6);
        ImGui::PopStyleVar(4);
        y += nameH + px(10);

        if (!note.empty()) {
            ImU32 col = commentOk_ ? WAY_TEXT : (note.rfind("Saving", 0) == 0 ? DIM : NONE);
            textTop(dl, commentOk_ ? 1 : 0, 11.5f, x, y, fade(col, ca), note, tw);
            y += tsize(0, 11.5f, note, tw).y + px(4);
            if (commentOk_) {                                 // a link that opens the folder in Explorer
                std::string link = "Open the feedback folder";
                ImVec2 ls = tsize(0, 11.5f, link);
                Hit r = hit("##comment-folder", x, y, ls.x, ls.y + px(2));
                ImU32 lc = fade(r.hovered ? TEXT : ACCENT, ca);
                textTop(dl, 0, 11.5f, x, y, lc, link);
                dl->AddLine(ImVec2(x, y + ls.y), ImVec2(x + ls.x, y + ls.y), lc, std::max(1.f, s_));
                if (testing_) app.report["comment"]["rects"]["link"] = {x + ls.x / 2, y + ls.y / 2};
                if (r.hovered) tip(feedbackFolder(app).empty() ? "The feedback folder, beside the prometheus folder" : "Opens the feedback folder beside the prometheus folder");
                if (r.clicked) {
                    std::string f = feedbackFolder(app);
                    auto t = app.opt.test.find("panels.no_explorer");
                    bool open = !(t != app.opt.test.end() && t->second != "0");
                    if (open && !f.empty()) ShellExecuteW(nullptr, L"open", wide(f).c_str(), nullptr, nullptr, SW_SHOWNORMAL);
                    commentEvent(app, open ? "folder opened" : "folder link clicked (not opened: test)");
                }
                y += px(18);
            }
            y += px(2);
        }

        // Cancel and Save, right-aligned
        float bh = px(28), sw = tsize(1, 12, "Save").x + px(28), cw = tsize(1, 12, commentOk_ ? "Close" : "Cancel").x + px(24);
        float by = y0 + h - pad - bh, sx = x0 + w - pad - sw, cx = sx - px(8) - cw;
        if (x + tsize(0, 11.f, "Ctrl+Enter saves, Esc closes").x < cx - px(8))
            textMid(dl, 0, 11.f, x, by + bh / 2, fade(FAINT, ca), "Ctrl+Enter saves, Esc closes");
        Hit cr = hit("##comment-cancel", cx, by, cw, bh);
        dl->AddRectFilled(ImVec2(cx, by), ImVec2(cx + cw, by + bh), fade(cr.hovered ? rgba(22, 32, 46, .08f) : rgba(22, 32, 46, .04f), ca), px(9));
        textMid(dl, 1, 12, cx + px(12), by + bh / 2, fade(cr.hovered ? TEXT : DIM, ca), commentOk_ ? "Close" : "Cancel");
        Hit sr = hit("##comment-save", sx, by, sw, bh);
        bool can = !sending;
        dl->AddRectFilled(ImVec2(sx, by), ImVec2(sx + sw, by + bh), fade(can ? (sr.hovered ? hex(0x1f57e6) : ACCENT) : rgba(47, 107, 255, .45f), ca), px(9));
        textMid(dl, 1, 12, sx + px(14), by + bh / 2, fade(WHITE, ca), "Save");
        if (testing_) app.report["comment"]["rects"]["save"] = {sx + sw / 2, by + bh / 2};
        if (testing_) app.report["comment"]["rects"]["card"] = {x0, y0, x0 + w, y0 + h};
        if (testing_) app.report["comment"]["rects"]["cancel"] = {cx + cw / 2, by + bh / 2};
        ImGui::End();
        if (cardShownEvent_) { cardShownEvent_ = false; commentEvent(app, "card shown"); }

        if ((sr.clicked || ctrlEnter) && can) saveComment(app);
        else if (cr.clicked || ImGui::IsKeyPressed(ImGuiKey_Escape, false)) {
            if (ImGui::IsKeyPressed(ImGuiKey_Escape, false)) snprintf(textBuf_, sizeof textBuf_, "%s", before.c_str());
            closeComment(app);
        }
    }

    // ---------------------------------------------------------------- the rest of the module's own state
    std::string hov_, lastHighlighted_, litName_, titleFile_, settingsFile_, version_;
    std::string askedSession_, servedSession_, servedName_;
    std::shared_ptr<FileNameReply> nameAsked_;
    void updateTitle(App& app) {
        State& S = app.state;
        if (nameAsked_) {
            std::lock_guard<std::mutex> l(nameAsked_->m);
            if (nameAsked_->done) { servedSession_ = nameAsked_->session; servedName_ = nameAsked_->name; }
        }
        if (nameAsked_ && servedSession_ == nameAsked_->session) nameAsked_.reset();
        std::string f = S.stepFile;
        size_t k = f.find_last_of("\\/");
        if (k != std::string::npos) f = f.substr(k + 1);
        if (f.empty() && servedSession_ == S.session) f = servedName_;
        std::string name = version_.empty() ? std::string("Prometheus") : version_;
        std::string title = f.empty() ? name : f + " \xC2\xB7 " + name;
        if (title == titleFile_) return;
        titleFile_ = title;
        SetWindowTextW(app.hwnd, wide(title).c_str());
        app.report["title"] = title;
    }
    occ::handle<AIS_InteractiveObject> lit_;
    json saved_;
    bool allPartsFlag_ = false;
};

}  // namespace

std::unique_ptr<Module> makePanelsModule() { return std::make_unique<Panels>(); }
