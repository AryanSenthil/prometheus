#include <httplib.h>
#include "common.h"
#include "result.h"
#include "timeline.h"

#include <BRepMesh_IncrementalMesh.hxx>
#include <STEPControl_Reader.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>

#include <cstring>
#include <filesystem>
#include <mutex>
#include <set>

namespace fs = std::filesystem;

std::shared_ptr<MeshData> parseStl(const std::string& b) {
    if (b.size() < 84) return nullptr;
    uint32_t n = 0;
    memcpy(&n, b.data() + 80, 4);
    if (b.size() < 84 + (size_t)n * 50) return nullptr;
    auto m = std::make_shared<MeshData>();
    m->nT = n;
    m->tri.resize((size_t)n * 9);
    m->lo = {1e300, 1e300, 1e300};
    m->hi = {-1e300, -1e300, -1e300};
    for (uint32_t t = 0; t < n; ++t) {
        const char* rec = b.data() + 84 + (size_t)t * 50 + 12;
        memcpy(&m->tri[(size_t)t * 9], rec, 36);
        for (int k = 0; k < 9; ++k) {
            double v = m->tri[(size_t)t * 9 + k];
            m->lo[k % 3] = std::min(m->lo[k % 3], v);
            m->hi[k % 3] = std::max(m->hi[k % 3], v);
        }
    }
    if (!n) m->lo = m->hi = {0, 0, 0};
    return m;
}

static std::string encodePath(const std::string& p) {
    static const char* hexd = "0123456789ABCDEF";
    std::string out;
    for (unsigned char ch : p) {
        if (isalnum(ch) || ch == '-' || ch == '_' || ch == '.' || ch == '~' || ch == '/') out.push_back((char)ch);
        else { out.push_back('%'); out.push_back(hexd[ch >> 4]); out.push_back(hexd[ch & 15]); }
    }
    return out;
}

// result files never change once written: an address seen before needs no second fetch
static std::mutex cacheLock;
static std::map<std::string, std::shared_ptr<MeshData>> meshCache;

struct StepFile {
    std::wstring path;
    uintmax_t size = 0;
    fs::file_time_type time;
    std::vector<TopoDS_Shape> solids;
    std::vector<std::vector<TopoDS_Face>> faces;
};
static std::unique_ptr<StepFile> stepCache;
static std::mutex stepLock;                                   // guards stepCache and sessionFiles
static std::map<std::string, json> sessionFiles;              // session folder name -> {file, parts}

static std::shared_ptr<MeshData> getMesh(httplib::Client& c, const std::string& rel, std::vector<std::string>& problems) {
    if (rel.empty()) return nullptr;
    {
        std::lock_guard<std::mutex> l(cacheLock);
        auto it = meshCache.find(rel);
        if (it != meshCache.end()) return it->second;
    }
    auto r = c.Get("/result/" + encodePath(rel));
    if (!r || r->status != 200) { problems.push_back("could not fetch " + rel); return nullptr; }
    auto m = parseStl(r->body);
    if (!m) { problems.push_back(rel + " is not a binary STL"); return nullptr; }
    std::lock_guard<std::mutex> l(cacheLock);
    if (meshCache.size() > 400) meshCache.clear();
    meshCache[rel] = m;
    return m;
}

static const StepFile* readStep(const std::string& file, std::vector<std::string>& problems, double& seconds) {
    std::error_code ec;
    fs::path p = fs::path(wide(file));
    if (file.empty()) { problems.push_back("the session names no STEP file; the parts are drawn from their triangles"); return nullptr; }
    if (!fs::is_regular_file(p, ec)) { problems.push_back("the STEP file is not on this computer: " + file); return nullptr; }
    uintmax_t size = fs::file_size(p, ec);
    auto time = fs::last_write_time(p, ec);
    if (stepCache && stepCache->path == p.wstring() && stepCache->size == size && stepCache->time == time) return stepCache.get();
    double t0 = nowSeconds();
    STEPControl_Reader reader;
    if (reader.ReadFile(file.c_str()) != IFSelect_RetDone) { problems.push_back("OpenCASCADE could not read " + utf8(p.filename().wstring())); return nullptr; }
    reader.TransferRoots();
    auto s = std::make_unique<StepFile>();
    s->path = p.wstring();
    s->size = size;
    s->time = time;
    for (TopExp_Explorer ex(reader.OneShape(), TopAbs_SOLID); ex.More(); ex.Next()) s->solids.push_back(ex.Current());
    for (auto& solid : s->solids) {
        BRepMesh_IncrementalMesh mesher(solid, 0.02, false, 0.25, true);
        std::vector<TopoDS_Face> faces;
        for (TopExp_Explorer ex(solid, TopAbs_FACE); ex.More(); ex.Next()) faces.push_back(TopoDS::Face(ex.Current()));
        s->faces.push_back(std::move(faces));
    }
    seconds = nowSeconds() - t0;
    stepCache = std::move(s);
    return stepCache.get();
}

static V3 vec(const json& j, V3 fallback) {
    if (!j.is_array() || j.size() < 3) return fallback;
    return {j[0].get<double>(), j[1].get<double>(), j[2].get<double>()};
}

// vec for the draft's numbers: anything that is not three numbers gives the fallback
static V3 vecSafe(const json& j, V3 fallback) {
    if (!j.is_array() || j.size() < 3 || !j[0].is_number() || !j[1].is_number() || !j[2].is_number()) return fallback;
    return vec(j, fallback);
}

// What the drawing reads of a lump's json each frame, outside any try, checked here once: anything of the wrong kind is
// left out with a problem line, so a damaged or foreign mold.json never ends the window (round 5).
static bool finite3(const json& j) {
    if (!j.is_array() || j.size() != 3) return false;
    for (auto& x : j) if (!x.is_number() || !std::isfinite(x.get<double>())) return false;
    return true;
}
// a way as the engine writes it (worker.py find_ways): an object; kind, leaves_with words; dir three numbers;
// frees_mm3 a number; whole true or false
static bool readableWay(const json& w) {
    if (!w.is_object()) return false;
    if (w.contains("kind") && !w["kind"].is_string()) return false;
    if (w.contains("leaves_with") && !w["leaves_with"].is_string()) return false;
    if (w.contains("dir") && !finite3(w["dir"])) return false;
    if (w.contains("frees_mm3") && !w["frees_mm3"].is_number()) return false;
    if (w.contains("whole") && !w["whole"].is_boolean()) return false;
    return true;
}
// a score: a number, or an object whose value is a number, band words, because a list of facts (objects, fact words)
static json readableScore(const json& s, std::string& bad) {
    if (s.is_null() || s.is_number()) return s;
    if (!s.is_object()) { bad = "its score is not a number or an object"; return json(); }
    json out = s;
    if (out.contains("value") && !out["value"].is_number()) { out.erase("value"); bad = "its score's value is not a number"; }
    if (out.contains("band") && !out["band"].is_string()) { out.erase("band"); bad = "its score's band is not words"; }
    if (out.contains("because")) {
        json keep = json::array();
        if (out["because"].is_array())
            for (auto& f : out["because"])
                if (f.is_object() && (!f.contains("fact") || f["fact"].is_string()) && (!f.contains("text") || f["text"].is_string())) keep.push_back(f);
        if (!out["because"].is_array() || keep.size() != out["because"].size()) bad = "a fact of its score cannot be read";
        out["because"] = keep;
    }
    return out;
}

// a draft lump that came without a mesh (or whose mesh could not be fetched): a cube of its volume at its point
static std::shared_ptr<MeshData> cubeAt(const V3& c, double mm3) {
    double h = std::max(1.0, std::cbrt(std::max(mm3, 0.0))) / 2;
    auto m = std::make_shared<MeshData>();
    static const int quads[6][4] = {{0, 2, 3, 1}, {4, 5, 7, 6}, {0, 1, 5, 4}, {2, 6, 7, 3}, {0, 4, 6, 2}, {1, 3, 7, 5}};
    auto corner = [&](int i) { return V3{c[0] + ((i & 1) ? h : -h), c[1] + ((i & 2) ? h : -h), c[2] + ((i & 4) ? h : -h)}; };
    for (auto& q : quads)                                   // each face's corners go round it outward
        for (int t = 0; t < 2; ++t) {
            int v[3] = {q[0], q[1 + t], q[2 + t]};
            for (int k : v) { V3 p = corner(k); for (int a = 0; a < 3; ++a) m->tri.push_back((float)p[a]); }
        }
    m->nT = m->tri.size() / 9;
    m->lo = {c[0] - h, c[1] - h, c[2] - h};
    m->hi = {c[0] + h, c[1] + h, c[2] + h};
    return m;
}

// the part's quick draft (contract section 2): its "draft" block on the file_parts entry, else on its parts entry.
// Drawn only while its status is "draft" and no exact caught steel is drawn for the part: a part with no exact build,
// or one whose exact build is still being checked. "checked" and "stale" drafts are read for the report only.
static void readDraft(httplib::Client& c, Part& p, const json* fp, const json* mp, std::vector<std::string>& problems) {
    const json* d = nullptr;
    if (fp && fp->contains("draft") && (*fp)["draft"].is_object()) d = &(*fp)["draft"];
    else if (mp && mp->contains("draft") && (*mp)["draft"].is_object()) d = &(*mp)["draft"];
    if (!d) return;
    p.draftStatus = (*d).contains("status") && (*d)["status"].is_string() ? (*d)["status"].get<std::string>() : std::string("draft");
    if (p.draftStatus != "draft" || (mp && p.checking.empty())) return;
    p.draft = true;
    V3 pl = vecSafe(d->contains("pull") ? (*d)["pull"] : json(), {0, 0, 0});
    p.hasDraftPull = dot3(pl, pl) > 1e-12;
    p.draftPull = p.hasDraftPull ? unit3(pl) : V3{0, 0, 1};
    p.draftGrid = d->contains("grid_mm") && (*d)["grid_mm"].is_number() ? (*d)["grid_mm"].get<double>() : 0.0;
    if (!d->contains("lumps") || !(*d)["lumps"].is_array()) return;
    std::set<int> used;
    int i = 0;
    for (auto& q : (*d)["lumps"]) {
        if (!q.is_object()) continue;
        ++i;
        Lump l;
        l.draft = true;
        l.number = q.contains("n") && q["n"].is_number_integer() ? q["n"].get<int>() : i;
        while (l.number < 1 || used.count(l.number)) ++l.number;      // the balloon number must say one lump
        used.insert(l.number);
        l.name = "draft " + std::to_string(l.number);                  // one name per lump (the draft's may repeat)
        l.label = q.contains("name") && q["name"].is_string() ? q["name"].get<std::string>() : std::string();
        l.feature = q.contains("feature") && q["feature"].is_string() ? q["feature"].get<std::string>() : std::string();
        l.note = l.feature;
        V3 at = vecSafe(q.contains("at") ? q["at"] : json(), {1e300, 0, 0});
        if (at[0] < 1e299) l.at = json::array({at[0], at[1], at[2]});
        l.mm3 = q.contains("mm3") && q["mm3"].is_number() ? std::max(0.0, q["mm3"].get<double>()) : 0.0;
        if (q.contains("action") && q["action"].is_object()) {
            const json& a = q["action"];
            std::string kind = a.contains("kind") && a["kind"].is_string() ? a["kind"].get<std::string>() : std::string();
            V3 dir = vecSafe(a.contains("dir") ? a["dir"] : json(), {0, 0, 0});
            if (!kind.empty() && kind != "none" && dot3(dir, dir) > 1e-12) { l.action = kind; l.actionDir = unit3(dir); }
            if (a.contains("frees") && a["frees"].is_number()) l.frees = std::clamp(a["frees"].get<double>(), 0.0, 1.0);
            else if (a.contains("frees") && a["frees"].is_boolean()) l.frees = a["frees"].get<bool>() ? 1.0 : 0.0;
        }
        l.meshUrl = q.contains("mesh") && q["mesh"].is_string() ? q["mesh"].get<std::string>() : std::string();
        l.mesh = getMesh(c, l.meshUrl, problems);
        if (!l.mesh && at[0] < 1e299) { l.mesh = cubeAt(at, l.mm3); l.boxed = true; }
        if (!l.mesh) { problems.push_back("draft lump " + std::to_string(l.number) + " of " + p.name + " has no point and no mesh"); continue; }
        p.caught.push_back(std::move(l));
    }
}

static void grow(V3& lo, V3& hi, const V3& a, const V3& b, const V3& off) {
    for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], a[k] + off[k]); hi[k] = std::max(hi[k], b[k] + off[k]); }
}

// session.json is read from disk, never through the tool server: the server would hold the file open while it
// sends it, and Windows then refuses the server's own rewrite of it (a tool call failed that way in testing).
// Opened with every sharing flag, so the server can replace it while this window reads.
static json readSessionFile(const std::vector<std::string>& homes, const std::string& session) {
    if (session.empty() || session.find_first_of("\\/:") != std::string::npos || session == "." || session == "..") return json();
    for (auto& h : homes) {
        if (h.empty()) continue;
        fs::path p = fs::path(wide(h)) / wide(session) / "session.json";
        HANDLE f = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, 0, nullptr);
        if (f == INVALID_HANDLE_VALUE) continue;
        std::string bytes;
        char buf[65536];
        DWORD n = 0;
        while (ReadFile(f, buf, sizeof buf, &n, nullptr) && n) bytes.append(buf, n);
        CloseHandle(f);
        try { return json::parse(bytes); } catch (...) {}
    }
    return json();
}

std::unique_ptr<Result> fetchResult(httplib::Client& c, const std::string& version, std::string& problem,
                                    const std::vector<std::string>& homes) {
    double t0 = nowSeconds();
    auto r = c.Get("/result/mold.json");
    if (!r) { problem = "The tool server did not answer."; return nullptr; }
    if (r->status == 404) { problem = "No file is open yet."; return nullptr; }
    if (r->status != 200) { problem = "mold.json came back with " + std::to_string(r->status) + "."; return nullptr; }
    json mold, session;
    try { mold = json::parse(r->body); } catch (...) { problem = "mold.json is not JSON."; return nullptr; }
    (void)homes;
    {
        std::lock_guard<std::mutex> l(stepLock);
        auto it = sessionFiles.find(mold.value("session", std::string()));
        if (it != sessionFiles.end()) session = it->second;
    }

    auto res = std::make_unique<Result>();
    res->version = version;
    res->session = mold.value("session", std::string());
    res->said = mold.value("said", std::string());
    res->current = mold.value("current", std::string());
    if (!session.is_object()) session = json();
    res->stepFile = session.is_object() ? session.value("file", std::string()) : std::string();
    res->needsSessionFile = session.is_null();
    std::map<std::string, int> solidOf;
    if (session.is_object() && session.contains("parts") && session["parts"].is_array())
        for (auto& p : session["parts"]) solidOf[p.value("name", std::string())] = p.value("solid", -1);

    std::map<std::string, const json*> built;
    if (mold.contains("parts")) for (auto& mp : mold["parts"]) built[mp.value("name", std::string())] = &mp;

    // every part in the file, in file order; older folders list only the built ones
    std::vector<std::pair<const json*, const json*>> list;      // (file part, built part)
    if (mold.contains("file_parts")) {
        for (auto& fp : mold["file_parts"]) {
            auto it = built.find(fp.value("name", std::string()));
            list.emplace_back(&fp, it == built.end() ? nullptr : it->second);
        }
    } else if (mold.contains("parts")) {
        for (auto& mp : mold["parts"]) list.emplace_back(nullptr, &mp);
    }

    std::lock_guard<std::mutex> stepHeld(stepLock);
    const StepFile* step = res->needsSessionFile ? nullptr : readStep(res->stepFile, res->problems, res->stepSeconds);
    for (auto& [fp, mp] : list) {
        Part p;
        p.name = (fp ? fp : mp)->value("name", std::string("part"));
        p.built = mp != nullptr;
        // a const json's [] of a key it lacks is undefined: look first. A pull that is not three numbers is no pull.
        const json* src = mp && mp->contains("pull") ? mp : !mp && fp && fp->contains("pull") ? fp : nullptr;
        const json& pj = src ? (*src)["pull"] : json();
        p.hasPull = finite3(pj);
        if (!pj.is_null() && !p.hasPull) res->problems.push_back(p.name + ": its pull is not three numbers; read as no pull");
        p.pull = unit3(p.hasPull ? vec(pj, {0, 0, 1}) : V3{0, 0, 1});
        auto so = solidOf.find(p.name);
        p.solid = so == solidOf.end() ? -1 : so->second;
        p.bodyUrl = fp ? fp->value("mesh", std::string()) : mp->value("part", std::string());
        if (p.solid < 0 && fp) {                  // "bodies/<file>-<solid>.stl" names the solid as well
            size_t dash = p.bodyUrl.find_last_of('-'), dot = p.bodyUrl.rfind(".stl");
            if (dash != std::string::npos && dot != std::string::npos && dot > dash + 1) {
                std::string num = p.bodyUrl.substr(dash + 1, dot - dash - 1);
                if (!num.empty() && num.find_first_not_of("0123456789") == std::string::npos) p.solid = std::stoi(num);
            }
        }
        if (fp && fp->contains("checking") && (*fp)["checking"].is_object()) {
            p.checking = (*fp)["checking"].value("words", std::string("the exact build is still going on"));
            p.checkingStage = (*fp)["checking"].value("stage", std::string());
        }
        if (fp && fp->contains("faces"))
            for (auto& run : (*fp)["faces"])
                if (run.is_array() && run.size() >= 2 && run[0].is_number_integer() && run[1].is_number_integer())
                    p.faceRuns.push_back({run[0].get<int>(), run[1].get<int>()});
        p.body = getMesh(c, p.bodyUrl, res->problems);
        if (step && p.solid >= 0 && p.solid < (int)step->solids.size()) {
            p.shape = step->solids[p.solid];
            p.faces = step->faces[p.solid];
        }
        // a part still checking (or stopped at the ceiling) has no built entry; the pieces of its last proved
        // checkpoint come in its checking block, without any caught steel: they are drawn as pieces, nothing as caught
        const json* proved = nullptr;
        if (!mp && fp && !p.checking.empty()) {
            const json& ck = (*fp)["checking"];
            if (ck.contains("proved") && ck["proved"].is_object() && ck["proved"].contains("pieces") && ck["proved"]["pieces"].is_array())
                proved = &ck["proved"]["pieces"];
        }
        if (mp || proved) {
            if (mp) p.score = mp->contains("score") ? (*mp)["score"] : json();
            std::map<std::string, int> seen;
            const json& pieceList = mp ? (mp->contains("pieces") ? (*mp)["pieces"] : json::array()) : *proved;
            int pi = 0;
            for (auto& q : pieceList) try {
                ++pi;
                if (!q.is_object()) throw std::runtime_error("it is not an object");
                Piece piece;
                std::string role = q.value("role", std::string("slider"));
                if (role != "cavity" && role != "core" && role != "slider" && role != "lifter" && role != "ejector") role = "slider";
                int j = ++seen[role];
                piece.role = role;
                piece.name = q.value("name", role + "-" + std::to_string(j));
                piece.by = q.value("by", std::string("pull"));
                piece.slot = j - 1;
                if (q.contains("step") && q["step"].is_number()) { piece.hasStep = true; piece.step = q["step"].get<int>(); }
                if (q.contains("forms")) piece.forms = q["forms"];
                if (q.contains("as_decision")) piece.asDecision = q["as_decision"];
                if (q.contains("moves")) for (auto& m : q["moves"]) {
                    Move mv{unit3(vec(m.value("dir", json()), {0, 0, 1})), std::max(0.0, m.value("mm", 0.0))};
                    piece.moves.push_back(mv);
                    piece.total += mv.mm;
                }
                piece.meshUrl = q.value("mesh", std::string());
                if (!std::isfinite(piece.total)) throw std::runtime_error("its moves are not numbers");
                piece.mesh = getMesh(c, piece.meshUrl, res->problems);
                p.pieces.push_back(std::move(piece));
            } catch (const std::exception& e) {
                res->problems.push_back(p.name + ": piece " + std::to_string(pi) + " cannot be read, left out (" + e.what() + ")");
            }
            int i = 0;
            // red means caught: steel of a build still being checked is never drawn as caught. A lump that cannot be
            // read (not an object; name, note, mesh not words; mm3 not a number) is left out, never drawn as caught;
            // of one that can, a point, a way or a score that cannot be read is left out, each with a problem line.
            if (mp && p.checking.empty() && mp->contains("caught")) for (auto& q : (*mp)["caught"]) try {
                Lump l;
                ++i;
                l.name = q.value("name", "caught-" + std::to_string(i));
                l.note = q.value("note", std::string());
                l.mm3 = q.value("mm3", 0.0);
                if (!std::isfinite(l.mm3)) throw std::runtime_error("its mm3 is not a number");
                l.meshUrl = q.value("mesh", std::string());
                std::string who = p.name + ": " + l.name;
                if (q.contains("at") && !q["at"].is_null()) {
                    if (finite3(q["at"])) l.at = q["at"];
                    else res->problems.push_back(who + "'s point is not three numbers; left out");
                }
                l.ways = json::array();
                if (q.contains("ways") && !q["ways"].is_array()) res->problems.push_back(who + "'s ways are not a list; left out");
                else if (q.contains("ways")) {
                    int wi = 0;
                    for (auto& w : q["ways"]) {
                        ++wi;
                        if (readableWay(w)) l.ways.push_back(w);
                        else res->problems.push_back(who + "'s way " + std::to_string(wi) + " cannot be read; left out");
                    }
                }
                std::string bad;
                l.score = readableScore(q.contains("score") ? q["score"] : json(), bad);
                if (!bad.empty()) res->problems.push_back(who + ": " + bad + "; left out");
                l.mesh = getMesh(c, l.meshUrl, res->problems);
                p.caught.push_back(std::move(l));
            } catch (const std::exception& e) {
                res->problems.push_back(p.name + ": caught lump " + std::to_string(i) + " cannot be read, left out (" + e.what() + ")");
            }
        }
        readDraft(c, p, fp, mp, res->problems);
        // what fit frames: the closed mold, and the two halves at full travel (side pieces may leave the frame)
        V3 lo{1e300, 1e300, 1e300}, hi{-1e300, -1e300, -1e300}, zero{0, 0, 0};
        // a mesh with no triangles has no box (parseStl gives it the origin): it frames nothing (round 5)
        if (p.body && p.body->nT) grow(lo, hi, p.body->lo, p.body->hi, zero);
        for (auto& l : p.caught) if (l.mesh && l.mesh->nT) grow(lo, hi, l.mesh->lo, l.mesh->hi, zero);
        for (auto& q : p.pieces) {
            if (!q.mesh || !q.mesh->nT) continue;
            grow(lo, hi, q.mesh->lo, q.mesh->hi, zero);
            if (q.role == "cavity" || q.role == "core") grow(lo, hi, q.mesh->lo, q.mesh->hi, offsetAt(q, 1.0));
        }
        if (lo[0] > hi[0]) { lo = {-50, -50, -50}; hi = {50, 50, 50}; }
        p.envLo = lo;
        p.envHi = hi;
        segment(p);
        res->parts.push_back(std::move(p));
    }
    res->fetchSeconds = nowSeconds() - t0;
    return res;
}

bool learnSessionFile(const std::vector<std::string>& homes, const std::string& session) {
    {
        std::lock_guard<std::mutex> l(stepLock);
        if (sessionFiles.count(session)) return true;
    }
    json j = readSessionFile(homes, session);
    if (!j.is_object() || !j.contains("file")) return false;
    json keep{{"file", j["file"]}, {"parts", j.value("parts", json::array())}};
    std::lock_guard<std::mutex> l(stepLock);
    sessionFiles[session] = keep;
    return true;
}
