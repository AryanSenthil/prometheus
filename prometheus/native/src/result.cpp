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
        const json& pj = mp ? (*mp)["pull"] : (fp && fp->contains("pull") ? (*fp)["pull"] : json());
        p.hasPull = pj.is_array();
        p.pull = unit3(vec(pj, {0, 0, 1}));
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
            for (auto& run : (*fp)["faces"]) if (run.is_array() && run.size() >= 2) p.faceRuns.push_back({run[0].get<int>(), run[1].get<int>()});
        p.body = getMesh(c, p.bodyUrl, res->problems);
        if (step && p.solid >= 0 && p.solid < (int)step->solids.size()) {
            p.shape = step->solids[p.solid];
            p.faces = step->faces[p.solid];
        }
        if (mp) {
            p.score = mp->contains("score") ? (*mp)["score"] : json();
            std::map<std::string, int> seen;
            if (mp->contains("pieces")) for (auto& q : (*mp)["pieces"]) {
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
                piece.mesh = getMesh(c, piece.meshUrl, res->problems);
                p.pieces.push_back(std::move(piece));
            }
            int i = 0;
            // red means caught: steel of a build still being checked is never drawn as caught
            if (p.checking.empty() && mp->contains("caught")) for (auto& q : (*mp)["caught"]) {
                Lump l;
                l.name = q.value("name", "caught-" + std::to_string(++i));
                l.note = q.value("note", std::string());
                l.at = q.contains("at") ? q["at"] : json();
                l.ways = q.contains("ways") && q["ways"].is_array() ? q["ways"] : json::array();
                l.score = q.contains("score") ? q["score"] : json();
                l.mm3 = q.value("mm3", 0.0);
                l.meshUrl = q.value("mesh", std::string());
                l.mesh = getMesh(c, l.meshUrl, res->problems);
                p.caught.push_back(std::move(l));
            }
        }
        // what fit frames: the closed mold, and the two halves at full travel (side pieces may leave the frame)
        V3 lo{1e300, 1e300, 1e300}, hi{-1e300, -1e300, -1e300}, zero{0, 0, 0};
        if (p.body) grow(lo, hi, p.body->lo, p.body->hi, zero);
        for (auto& l : p.caught) if (l.mesh) grow(lo, hi, l.mesh->lo, l.mesh->hi, zero);
        for (auto& q : p.pieces) {
            if (!q.mesh) continue;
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
