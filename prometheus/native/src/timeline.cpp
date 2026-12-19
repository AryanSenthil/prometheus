#include "common.h"
#include "timeline.h"

static double smoothstep(double a, double b, double x) { x = clampd((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }
static std::string cap1(std::string s) { if (!s.empty()) s[0] = (char)toupper((unsigned char)s[0]); return s; }

void segment(Part& p) {
    p.segs.clear();
    p.segOf.assign(p.pieces.size(), 0);
    for (size_t i = 0; i < p.pieces.size(); ++i) {
        const Piece& q = p.pieces[i];
        if (!p.segs.empty()) {
            const Piece& first = p.pieces[p.segs.back()[0]];
            if (q.hasStep && first.hasStep && first.step == q.step) { p.segs.back().push_back((int)i); p.segOf[i] = (int)p.segs.size() - 1; continue; }
        }
        p.segs.push_back({(int)i});
        p.segOf[i] = (int)p.segs.size() - 1;
    }
}

int nSeg(const Part& p) { return (int)p.segs.size(); }

double pieceU(const Part& p, int i, double t) {
    if (p.segs.empty() || i < 0 || i >= (int)p.segOf.size()) return 0;
    return clampd(t * p.segs.size() - p.segOf[i], 0, 1);
}

V3 offsetAt(const Piece& q, double u) {
    double walked = u * q.total;
    V3 off{0, 0, 0};
    for (size_t i = 0; i < q.moves.size() && walked > 0; ++i) {
        double s = std::min(walked, q.moves[i].mm);
        off = add3(off, q.moves[i].dir, s);
        walked -= s;
    }
    return off;
}

double solidness(const Piece& q, double u, bool sectionOn) {
    double s = sectionOn ? 1 : smoothstep(0.10, 0.45, u);
    return q.by == "guess" ? std::min(s, 0.45) : s;        // proposals stay see-through
}

std::string dirText(const V3& d) {
    int k = 0;
    for (int i = 1; i < 3; ++i) if (std::fabs(d[i]) > std::fabs(d[k])) k = i;
    std::string name = std::string(d[k] > 0 ? "+" : "\xE2\x88\x92") + "XYZ"[k];
    double off = std::acos(std::min(1.0, std::fabs(d[k]))) * 180 / 3.14159265358979;
    if (off < 0.5) return name;
    return name + " " + std::to_string((int)std::lround(off)) + "\xC2\xB0";
}

std::string movesText(const Piece& q) {
    std::string out;
    for (size_t i = 0; i < q.moves.size(); ++i) out += (i ? " then " : "") + dirText(q.moves[i].dir);
    return out;
}

static std::string verb(const std::string& role, int which) {
    // which: 0 = what it does (opens/out), 1 = moving, 2 = done
    bool half = role == "cavity" || role == "core";
    if (which == 1) return half ? "opening" : "moving out";
    if (which == 2) return half ? "open" : "out";
    return half ? "opens" : "out";
}

static std::string segName(const Part& p, int k) {
    const auto& g = p.segs[k];
    if (g.size() > 1) return "Step " + std::to_string(p.pieces[g[0]].step) + " (" + std::to_string(g.size()) + " pieces)";
    return cap1(p.pieces[g[0]].name);
}

static std::string segVerb(const Part& p, int k, int which) {
    const auto& g = p.segs[k];
    if (g.size() > 1) return which == 2 ? "out" : "moving out";
    return verb(p.pieces[g[0]].role, which);
}

std::string describeOpening(const Part& p, double t) {
    int n = nSeg(p);
    if (!n) {
        if (p.built) return "No moving pieces.";
        if (!p.checking.empty())        // its exact build is still going on, or ended unproved: not "did not build"
            return cap1(p.name) + ", pull " + dirText(p.pull) + (p.checkingStage == "stopped" ? ". No proved build: " + p.checking + "."
                                                                                              : ". Its mold is not shown until the exact build is done.");
        return cap1(p.name) + (p.hasPull ? ", pull " + dirText(p.pull) + ". It did not build." : ". No pull set yet, so nothing is built.");
    }
    if (t <= 1e-6) return "Mold closed.";
    if (t >= 1 - 1e-6) {
        size_t c = p.caught.size();
        return "Mold open." + (c ? " " + std::to_string(c) + (c == 1 ? " lump stays caught." : " lumps stay caught.") : std::string());
    }
    double x = t * n;
    int i = std::min(n - 1, (int)std::floor(x + 1e-6));
    double u = x - i;
    if (u < 1e-4 && i > 0) return segName(p, i - 1) + " " + segVerb(p, i - 1, 2) + ".";
    return segName(p, i) + " " + segVerb(p, i, 1) + ".";
}

json stepsJson(const Part& p) {
    json out = json::array();
    int n = nSeg(p);
    for (int k = 0; k < n; ++k) {
        const auto& g = p.segs[k];
        const Piece& q = p.pieces[g[0]];
        json o{{"at", std::round((k + 1.0) / n * 1000) / 1000}, {"name", q.name},
               {"label", g.size() > 1 ? "step " + std::to_string(q.step) + " out" : q.name + " " + verb(q.role, 0)}};
        if (g.size() > 1) {
            json names = json::array();
            for (int i : g) names.push_back(p.pieces[i].name);
            o["pieces"] = names;
        }
        out.push_back(o);
    }
    return out;
}
