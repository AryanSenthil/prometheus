// The bridge calls the tool server makes, answered as the browser window answers them (prometheus/window/app.js,
// CALLS and viewCall). A call nobody here has built yet is refused in plain words, so a tool never hangs.
#include "common.h"
#include "app.h"
#include "bridge.h"
#include "scene.h"
#include "timeline.h"
#include "viewer.h"

static std::string cap1(std::string s) { if (!s.empty()) s[0] = (char)toupper((unsigned char)s[0]); return s; }

json App::stateJson() {
    State& S = state;
    json parts = json::array();
    for (size_t pi = 0; pi < S.parts.size(); ++pi) {
        Part& q = S.parts[pi];
        bool cur = (int)pi == S.cur;
        json pieces = json::array();
        for (size_t i = 0; i < q.pieces.size(); ++i) {
            Piece& x = q.pieces[i];
            json o{{"name", x.name}, {"role", x.role}, {"by", x.by}, {"goes", movesText(x)}};
            if (cur) {
                double u = pieceU(q, (int)i, S.opening);
                o["out"] = std::round(u * 1000) / 1000;
                o["offset"] = round3(offsetAt(x, u), 2);
                o["shown"] = !scene->hidden(q, x.name);
            }
            pieces.push_back(o);
        }
        json caught = json::array(), draft = json::array();
        for (auto& c : q.caught) {
            if (c.draft) {                         // the quick draft's lumps: not caught steel the engine proved
                draft.push_back(json{{"n", c.number}, {"name", c.label}, {"mm3", std::round(c.mm3 * 10) / 10},
                                     {"proposed", c.action.empty() ? json() : json(c.action)}});
                continue;
            }
            json o{{"name", c.name}, {"mm3", std::round(c.mm3 * 10) / 10}, {"ways", c.ways.size()}};
            if (!c.score.is_null()) o["score"] = c.score.is_object() ? c.score.value("value", json()) : json();
            caught.push_back(o);
        }
        parts.push_back(json{{"name", q.name}, {"built", q.built}, {"pull", q.hasPull ? round3(q.pull, 6) : json()},
                             {"shown", true}, {"pieces", pieces}, {"caught", caught}});
        if (!q.draftStatus.empty())
            parts.back()["draft"] = {{"status", q.draftStatus}, {"shown", q.draft}, {"approximate", true}, {"proved", false}, {"lumps", draft}};
        if (!q.checking.empty()) parts.back()["checking"] = q.checking;
    }
    json hidden = json::array();
    for (auto& h : S.hidden) hidden.push_back(h);
    Part* p = S.part();
    json st{{"window", "native"}, {"result", "/result/"}, {"version", S.version.empty() ? json() : json(S.version)},
            {"part", p ? json(p->name) : json()}, {"opening", S.opening}, {"playing", false}, {"parts", parts},
            {"steps", p ? stepsJson(*p) : json::array()},
            {"switches", {{"labels", S.labels}, {"issues", S.issues}, {"ways", S.ways}, {"all_parts", S.allParts}}},
            {"highlighted", S.highlighted.empty() ? json() : json(S.highlighted)},
            {"hidden", hidden}, {"labels", S.labels}, {"view", viewer->viewJson()}, {"lastClick", S.lastClick},
            {"text", S.text}};
    for (auto& m : modules) m->addState(*this, st);
    return st;
}

// what the view tool asks for; only what is named changes
static json viewCall(App& app, const json& a) {
    State& S = app.state;
    Part* p = S.part();
    auto refuse = [](const std::string& error, const std::string& todo) { return json{{"error", error}, {"do", todo}}; };
    auto pieceList = [&]() {
        std::string s;
        if (p) for (auto& q : p->pieces) s += (s.empty() ? "" : ", ") + q.name;
        return s.empty() ? std::string("none") : s;
    };
    // keys the modules own (section, show_way, ...): a module takes them, or they are refused plainly
    static const std::set<std::string> core{"opening", "look_from", "labels", "issues", "ways", "all_parts", "show", "hide", "highlight"};
    for (auto& [key, value] : a.items()) {
        if (core.count(key)) continue;
        std::string error;
        bool taken = false;
        for (auto& m : app.modules) if (m->viewKey(app, key, value, error)) { taken = true; break; }
        // a module's refusal: "what is wrong" and, after a line break, what to do instead; with no line break the
        // tool server adds the tool's own hint (its arguments), as it does for the browser window
        if (!error.empty()) {
            size_t nl = error.find('\n');
            return refuse(error.substr(0, nl), nl == std::string::npos ? std::string() : error.substr(nl + 1));
        }
        if (!taken) return refuse("not in the app window yet: view " + key, "Ask without " + key + " for now.");
    }
    if (a.contains("opening") && !a["opening"].is_null()) {
        const json& o = a["opening"];
        if (o.is_string()) {
            int i = -1;
            if (p) for (size_t k = 0; k < p->pieces.size(); ++k) if (p->pieces[k].name == o.get<std::string>()) i = (int)k;
            if (i < 0) return refuse("There is no piece called \"" + o.get<std::string>() + "\" on the timeline.", "Pieces: " + pieceList() + ".");
            S.glide.on = false;
            app.setOpening((p->segOf[i] + 1.0) / nSeg(*p));
        } else if (o.is_number()) {
            S.glide.on = false;
            app.setOpening(o.get<double>());
        }
    }
    if (a.contains("look_from") && !a["look_from"].is_null()) {
        const json& lf = a["look_from"];
        if (p && lf == "home") app.viewer->home(p->envLo, p->envHi);
        else if (p && lf == "fit") app.viewer->fit(p->envLo, p->envHi);
        else if (lf.is_array() && lf.size() == 3) app.viewer->lookFrom({lf[0].get<double>(), lf[1].get<double>(), lf[2].get<double>()});
    }
    bool refresh = false;
    for (auto [key, flag] : {std::pair<const char*, bool*>{"labels", &S.labels}, {"issues", &S.issues}, {"ways", &S.ways}, {"all_parts", &S.allParts}})
        if (a.contains(key) && a[key].is_boolean()) { *flag = a[key].get<bool>(); refresh = true; }
    std::vector<std::string> bad;
    for (const char* key : {"show", "hide"}) {
        if (!a.contains(key) || !a[key].is_array()) continue;
        bool hide = std::string(key) == "hide";
        for (auto& n : a[key]) {
            if (!n.is_string() || !p) continue;
            std::string name = n.get<std::string>();
            if (name == "all") {
                if (hide) { for (auto& q : p->pieces) S.hidden.insert(p->name + "/" + q.name); for (auto& c : p->caught) S.hidden.insert(p->name + "/" + c.name); }
                else S.hidden.clear();
                continue;
            }
            if (!app.scene->byName(name).ok()) { bad.push_back(name); continue; }
            if (hide) S.hidden.insert(p->name + "/" + name); else S.hidden.erase(p->name + "/" + name);
        }
        refresh = true;
    }
    if (refresh) app.scene->refresh();
    if (!bad.empty()) {
        std::string names;
        for (auto& n : bad) names += (names.empty() ? "\"" : ", \"") + n + "\"";
        std::string all;
        if (p) { for (auto& q : p->pieces) all += (all.empty() ? "" : ", ") + q.name; for (auto& c : p->caught) all += (all.empty() ? "" : ", ") + c.name; }
        return refuse("There is nothing called " + names + " to show or hide on " + (p ? p->name : std::string("screen")) + ".",
                      "Only the current part is shown; use switch_part for another. On " + (p ? p->name : std::string("screen")) + ": " +
                          (all.empty() ? std::string("nothing") : all) + ".");
    }
    if (a.contains("highlight")) {
        if (a["highlight"].is_null()) app.scene->highlight("");
        else if (a["highlight"].is_string()) {
            std::string n = a["highlight"].get<std::string>();
            if (!app.scene->byName(n).ok()) return refuse("There is nothing called \"" + n + "\" on " + (p ? p->name : std::string("screen")) + ".", "Pieces: " + pieceList() + ".");
            app.scene->highlight(n);
        }
    }
    std::string words;                     // the modules apply what they kept (the section after the timeline moved)
    for (auto& m : app.modules) {
        json refusal;
        m->viewDone(app, words, refusal);
        if (refusal.is_object() && refusal.contains("error")) return refusal;
    }
    p = S.part();
    app.dirty = true;
    json st = app.stateJson();
    std::string text = (p ? describeOpening(*p, S.opening) : std::string()) + words;
    if (!S.highlighted.empty()) text += " " + cap1(S.highlighted) + " picked out.";
    if (!S.hidden.empty()) {
        std::string h;
        for (auto& x : S.hidden) h += (h.empty() ? "" : ", ") + x.substr(x.find('/') + 1);
        text += " Hidden: " + h + ".";
    }
    // words a module adds to this answer (addState: st["view_words"], for example "Showing issue 2 going out ...")
    if (st.contains("view_words")) {
        if (st["view_words"].is_string() && !st["view_words"].get<std::string>().empty()) text += " " + st["view_words"].get<std::string>();
        st.erase("view_words");
    }
    st["text"] = text;
    app.say(text);
    return st;
}

void App::runJob(const Job& job) {
    try {
        for (auto& m : modules) {
            json result;
            std::string error;
            if (m->bridgeCall(*this, job.call, job.args, result, error)) {
                if (!error.empty()) bridge->refuse(job.n, error); else bridge->answer(job.n, result);
                return;
            }
        }
        if (job.call == "state") { bridge->answer(job.n, stateJson()); return; }
        if (job.call == "view") { bridge->answer(job.n, viewCall(*this, job.args)); return; }
        if (job.call == "clicked") {
            if (state.lastClick.is_null()) { bridge->answer(job.n, nullptr); return; }
            json out = state.lastClick;
            json marks = json::array();
            Part* p = state.part();
            for (auto& m : state.marks)
                if (p && m.part == p->name)
                    marks.push_back(json{{"part", m.part}, {"face", m.face}, {"tri", m.tri}, {"point", round3(m.point, 4)}, {"normal", round3(m.normal, 5)}});
            out["marks"] = marks;
            bridge->answer(job.n, out);
            return;
        }
        if (job.call == "picture") { pictureJobs.push_back(job.n); dirty = true; return; }      // answered after the next frame
        if (job.call == "say") { say(job.args.value("text", std::string())); bridge->answer(job.n, true); return; }
        bridge->refuse(job.n, "not in the app window yet: " + job.call);
    } catch (const std::exception& e) {
        bridge->refuse(job.n, std::string("the app window failed on ") + job.call + ": " + e.what());
    }
}
