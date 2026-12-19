// Ported from prometheus/window/app.js (touching, assignColors, heldBy, holds, previewOffset, the words). See
// caught_geom.h. The numbers (tolerances, grid sizes, lattice) are the browser's own, so both windows agree.
#include "common.h"
#include "caught_geom.h"
#include "mesh_prs.h"
#include "timeline.h"

#include <unordered_map>

namespace caught {

static double clampi(double x, double a, double b) { return x < a ? a : x > b ? b : x; }
static double smooth(double a, double b, double x) { x = clampi((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }

uint64_t meshKey(const MeshData& m) {
    uint64_t h = 1469598103934665603ull;
    const unsigned char* p = (const unsigned char*)m.tri.data();
    size_t n = m.tri.size() * sizeof(float);
    for (size_t i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ull; }
    return h ^ (uint64_t)m.nT;
}

namespace {
// what the browser keeps on a mesh: each triangle's own plane and its area, and the size
struct MeshInfo {
    const MeshData* m = nullptr;
    std::vector<float> n, area;
    double diag = 1;
};
MeshInfo info(const MeshData& m) {
    MeshInfo r;
    r.m = &m;
    r.n.resize(m.nT * 3);
    r.area.resize(m.nT);
    const float* T = m.tri.data();
    for (size_t t = 0; t < m.nT; ++t) {
        const float* o = T + t * 9;
        double ux = o[3] - o[0], uy = o[4] - o[1], uz = o[5] - o[2], vx = o[6] - o[0], vy = o[7] - o[1], vz = o[8] - o[2];
        double x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx, l = std::sqrt(x * x + y * y + z * z);
        if (l > 1e-12) { r.n[t * 3] = (float)(x / l); r.n[t * 3 + 1] = (float)(y / l); r.n[t * 3 + 2] = (float)(z / l); }
        else { r.n[t * 3] = 0; r.n[t * 3 + 1] = 0; r.n[t * 3 + 2] = 1; }
        r.area[t] = (float)(l * 0.5);
    }
    r.diag = std::sqrt(dot3(sub3(m.hi, m.lo), sub3(m.hi, m.lo)));
    if (r.diag <= 0) r.diag = 1;
    return r;
}
// a point lies in a triangle's plane (within tol) and inside its edges (within tol), seen along the triangle's normal
bool onTriangle(const float* B, const float* nb, double px, double py, double pz, double tol) {
    if (std::fabs((px - B[0]) * nb[0] + (py - B[1]) * nb[1] + (pz - B[2]) * nb[2]) > tol) return false;
    for (int s = 0; s < 3; ++s) {
        const float* a0 = B + s * 3;
        const float* a1 = B + ((s + 1) % 3) * 3;
        double ex = a1[0] - a0[0], ey = a1[1] - a0[1], ez = a1[2] - a0[2];
        double wx = px - a0[0], wy = py - a0[1], wz = pz - a0[2], el = std::sqrt(ex * ex + ey * ey + ez * ez);
        if (el <= 0) el = 1;
        if (((ey * wz - ez * wy) * nb[0] + (ez * wx - ex * wz) * nb[1] + (ex * wy - ey * wx) * nb[2]) / el < -tol) return false;
    }
    return true;
}
// triangles of several meshes put in a grid once (the browser's two-pass counting sort)
struct Grid {
    int N = 4;
    double o[3]{}, cs[3]{1, 1, 1};
    std::vector<int> count, eb, et;
    int cellOf(double v, int k) const {
        double f = std::floor((v - o[k]) / cs[k]);
        if (std::isnan(f)) return 0;               // a NaN in a mesh: a cell inside the grid, never an index far outside it
        return (int)clampi(f, 0, N - 1);
    }
    int cell(double x, double y, double z) const { return (cellOf(x, 0) * N + cellOf(y, 1)) * N + cellOf(z, 2); }
};
}  // namespace

// ------------------------------------------------------------------------------------------------- touching
static std::map<std::string, std::vector<Touch>> g_touchCache;      // by the meshes' content, in order

std::vector<Touch> touching(const Part& p, const std::vector<int>& which, double* ms) {
    double t0 = nowSeconds();
    std::vector<int> idx;
    std::vector<const MeshData*> side;
    for (int i : which) if (i >= 0 && i < (int)p.pieces.size() && p.pieces[i].mesh && p.pieces[i].mesh->nT) { idx.push_back(i); side.push_back(p.pieces[i].mesh.get()); }
    std::string key;
    for (auto* m : side) key += std::to_string(meshKey(*m)) + ",";
    auto mapBack = [&](const std::vector<Touch>& v) {
        std::vector<Touch> out;
        for (auto e : v) { e.a = idx[e.a]; e.b = idx[e.b]; out.push_back(e); }
        return out;
    };
    auto known = g_touchCache.find(key);
    if (known != g_touchCache.end()) { if (ms) *ms = 0; return mapBack(known->second); }
    std::vector<Touch> pairs;
    int S = (int)side.size();
    if (S > 1) {
        std::vector<MeshInfo> I;
        for (auto* m : side) I.push_back(info(*m));
        V3 lo{1e300, 1e300, 1e300}, hi{-1e300, -1e300, -1e300};
        double total = 0, diag = 0;
        for (int a = 0; a < S; ++a) {
            total += (double)side[a]->nT;
            diag = std::max(diag, I[a].diag);
            for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], side[a]->lo[k]); hi[k] = std::max(hi[k], side[a]->hi[k]); }
        }
        double tol = 0.02 + diag * 2e-5, pad = tol * 4;
        Grid g;
        g.N = (int)clampi(std::round(std::cbrt(total) * 1.2), 4, 40);
        for (int k = 0; k < 3; ++k) { g.o[k] = lo[k] - pad; g.cs[k] = (hi[k] - lo[k] + 2 * pad) / g.N; if (!(g.cs[k] > 0)) g.cs[k] = 1; }
        int N = g.N, NN = N * N * N;
        std::vector<std::vector<int>> nearOf(S);
        for (int a = 0; a < S; ++a)
            for (int b = a + 1; b < S; ++b) {
                bool ok = true;
                for (int k = 0; k < 3; ++k) if (side[a]->lo[k] > side[b]->hi[k] + tol || side[b]->lo[k] > side[a]->hi[k] + tol) ok = false;
                if (ok) { nearOf[a].push_back(b); nearOf[b].push_back(a); }
            }
        g.count.assign(NN + 1, 0);
        std::vector<int> fill;
        for (int pass = 0; pass < 2; ++pass) {
            if (pass) {
                for (int c = 0; c < NN; ++c) g.count[c + 1] += g.count[c];
                fill.assign(g.count.begin(), g.count.begin() + NN);
                g.eb.resize(g.count[NN]);
                g.et.resize(g.count[NN]);
            }
            for (int b = 0; b < S; ++b) {
                if (nearOf[b].empty()) continue;
                const float* T = side[b]->tri.data();
                for (size_t t = 0; t < side[b]->nT; ++t) {
                    const float* q = T + t * 9;
                    int r[6];
                    for (int k = 0; k < 3; ++k) {
                        double mn = std::min({q[k], q[3 + k], q[6 + k]}) - pad, mx = std::max({q[k], q[3 + k], q[6 + k]}) + pad;
                        r[k * 2] = g.cellOf(mn, k);
                        r[k * 2 + 1] = g.cellOf(mx, k);
                    }
                    for (int x = r[0]; x <= r[1]; ++x)
                        for (int y = r[2]; y <= r[3]; ++y)
                            for (int z = r[4]; z <= r[5]; ++z) {
                                int cell = (x * N + y) * N + z;
                                if (!pass) g.count[cell + 1]++;
                                else { int f = fill[cell]++; g.eb[f] = b; g.et[f] = (int)t; }
                            }
                }
            }
        }
        // points on a triangle: the middles of a k-by-k split, k from the triangle's size
        double h = std::max(diag / 160, 0.2);
        std::vector<std::vector<std::array<double, 2>>> lattice(9);
        for (int kk = 1; kk <= 8; ++kk)
            for (int ii = 0; ii < kk; ++ii)
                for (int jj = 0; jj < kk - ii; ++jj) {
                    lattice[kk].push_back({(ii + 1 / 3.0) / kk, (jj + 1 / 3.0) / kk});
                    if (ii + jj < kk - 1) lattice[kk].push_back({(ii + 2 / 3.0) / kk, (jj + 2 / 3.0) / kk});
                }
        std::map<std::pair<int, int>, double> area;
        struct Line { V3 p; double d = 0; };
        std::map<std::pair<int, int>, Line> line;
        for (int a = 0; a < S; ++a) {
            if (nearOf[a].empty()) continue;
            std::vector<char> nearSet(S, 0);
            for (int j : nearOf[a]) nearSet[j] = 1;
            const float* TA = side[a]->tri.data();
            const MeshInfo& A = I[a];
            for (size_t t = 0; t < side[a]->nT; ++t) {
                const float* o9 = TA + t * 9;
                double nx = A.n[t * 3], ny = A.n[t * 3 + 1], nz = A.n[t * 3 + 2];
                const auto& W = lattice[(int)clampi(std::ceil(std::sqrt(A.area[t]) / h), 1, 8)];
                double share = A.area[t] / W.size();
                for (auto& w : W) {
                    double w1 = w[0], w2 = w[1], w0 = 1 - w1 - w2;
                    double px = o9[0] * w0 + o9[3] * w1 + o9[6] * w2, py = o9[1] * w0 + o9[4] * w1 + o9[7] * w2, pz = o9[2] * w0 + o9[5] * w1 + o9[8] * w2;
                    int cl = g.cell(px, py, pz), hit = -1;
                    for (int e = g.count[cl]; e < g.count[cl + 1] && hit < 0; ++e) {
                        int bb = g.eb[e];
                        if (bb == a || !nearSet[bb]) continue;
                        int kt = g.et[e];
                        const float* nb = &I[bb].n[kt * 3];
                        if (nb[0] * nx + nb[1] * ny + nb[2] * nz > -0.95) continue;          // facing each other
                        if (onTriangle(side[bb]->tri.data() + kt * 9, nb, px, py, pz, tol)) hit = bb;
                    }
                    if (hit >= 0) area[{std::min(a, hit), std::max(a, hit)}] += share;
                }
                // steel that meets along an edge only: corners lying on another piece's surface, spread along more than a speck
                for (int vc = 0; vc < 3; ++vc) {
                    double vx = o9[vc * 3], vy = o9[vc * 3 + 1], vz = o9[vc * 3 + 2];
                    int cv = g.cell(vx, vy, vz);
                    for (int e = g.count[cv]; e < g.count[cv + 1]; ++e) {
                        int b2 = g.eb[e];
                        if (b2 == a || !nearSet[b2]) continue;
                        auto pk = std::make_pair(std::min(a, b2), std::max(a, b2));
                        auto ln = line.find(pk);
                        if (ln != line.end() && ln->second.d > h) continue;
                        int k2 = g.et[e];
                        if (!onTriangle(side[b2]->tri.data() + k2 * 9, &I[b2].n[k2 * 3], vx, vy, vz, tol)) continue;
                        if (ln == line.end()) line[pk] = Line{{vx, vy, vz}, 0};
                        else ln->second.d = std::max(ln->second.d, std::sqrt(dot3(sub3({vx, vy, vz}, ln->second.p), sub3({vx, vy, vz}, ln->second.p))));
                    }
                }
            }
        }
        for (auto& [pk, ar] : area) {
            double mm2 = ar / 2;                       // both sides counted it
            if (mm2 > 0.05) pairs.push_back(Touch{pk.first, pk.second, std::round(mm2 * 10) / 10, 0});
        }
        for (auto& [pk, ln] : line) {
            auto ar = area.find(pk);
            if ((ar != area.end() && ar->second / 2 > 0.05) || ln.d <= h) continue;
            pairs.push_back(Touch{pk.first, pk.second, 0, std::round(ln.d * 10) / 10});
        }
    }
    if (g_touchCache.size() > 40) g_touchCache.clear();
    g_touchCache[key] = pairs;
    if (ms) *ms = std::round((nowSeconds() - t0) * 10000) / 10;
    return mapBack(pairs);
}

// ------------------------------------------------------------------------------------------------- colours
bool half(const Piece& q) { return q.role == "cavity" || q.role == "core"; }

const char* sideHex(const std::string& role, int slot) {
    // the owner's sets (app.js PALETTES[1], 17 Dec): sliders purple to pink (stopping well short of red), lifters on
    // the indigo side, ejectors slate; any other kind takes the slider set as the browser does
    static const char* slider[] = {"#8b46e6", "#e07ad6", "#5b2fb8", "#efb0ea", "#b45ae0"};
    static const char* lifter[] = {"#4f5bd5", "#aab4f5", "#2f3a9e", "#6c7cf0", "#7f86c9"};
    static const char* ejector[] = {"#5f7489", "#a9b8c8", "#33404f", "#8496ad", "#6d6a8f"};
    int s = ((slot % 5) + 5) % 5;
    if (role == "lifter") return lifter[s];
    if (role == "ejector") return ejector[s];
    return slider[s];
}
int setSize(const std::string&) { return 5; }

std::string forbidden(const Quantity_Color& c) {
    NCollection_Vec3<float> v = c.Rgb();                 // linear; the rule is on the colour as written (sRGB)
    double r, g, b;
    {
        Quantity_Color s = c;
        double rr, gg, bb;
        s.Values(rr, gg, bb, Quantity_TOC_sRGB);
        r = rr; g = gg; b = bb;
        (void)v;
    }
    double mx = std::max({r, g, b}), mn = std::min({r, g, b}), l = (mx + mn) / 2, d = mx - mn, hdeg = 0, sat = 0;
    if (d > 1e-6) {
        sat = d / (1 - std::fabs(2 * l - 1));
        double hh = mx == r ? std::fmod((g - b) / d + 6, 6) : mx == g ? (b - r) / d + 2 : (r - g) / d + 4;
        hdeg = hh * 60;
    }
    if (sat < 0.18) return "";
    if (hdeg >= 318 || hdeg <= 24) return "red or pink";
    if (hdeg >= 90 && hdeg <= 165) return "green, the way-out colour";
    return "";
}

std::string pieceKey(const Piece& q) {
    return !q.by.empty() && q.by != "pull" && q.by != "guess" ? "by:" + q.by : q.by + ":" + q.name;
}

Colouring assignColours(const Part& p, const std::vector<Touch>& touch, std::map<std::string, int>& mem) {
    Colouring out;
    size_t n = p.pieces.size();
    out.slot.assign(n, -1);
    std::vector<std::vector<int>> adj(n);
    for (auto& e : touch) { adj[e.a].push_back(e.b); adj[e.b].push_back(e.a); }
    std::vector<int> order;
    for (size_t i = 0; i < n; ++i) if (!half(p.pieces[i])) order.push_back((int)i);
    std::stable_sort(order.begin(), order.end(), [&](int i, int j) {
        bool ni = !mem.count(pieceKey(p.pieces[i])), nj = !mem.count(pieceKey(p.pieces[j]));
        return ni != nj ? !ni : i < j;
    });
    std::map<std::string, int> uses;
    std::vector<int> slot(n, -1);
    for (int i : order) {
        const Piece& q = p.pieces[i];
        const std::string& fam = q.role;
        int sz = setSize(q.role);
        std::set<int> taken;
        for (int j : adj[i]) if (slot[j] >= 0 && p.pieces[j].role == fam) taken.insert(slot[j]);
        auto prev = mem.find(pieceKey(q));
        int s = -1;
        if (prev != mem.end() && prev->second < sz && !taken.count(prev->second)) { s = prev->second; out.kept++; }
        else {
            int best = INT_MAX;
            for (int k = 0; k < sz; ++k) {
                if (taken.count(k)) continue;
                int u = uses[fam + std::to_string(k)];
                if (u < best) { best = u; s = k; }
            }
            if (s < 0) { s = 0; out.clash.push_back(q.name); }
            if (prev != mem.end()) out.moved.push_back(q.name);
        }
        slot[i] = s;
        uses[fam + std::to_string(s)]++;
        mem[pieceKey(q)] = s;
    }
    out.slot = slot;
    return out;
}

// ------------------------------------------------------------------------------------------------- held faces
static std::map<std::string, Held> g_heldCache;

Held heldBy(const Part& p) {
    Held r;
    if (!p.body || !p.body->nT) return r;
    double t0 = nowSeconds();
    const MeshData& pm = *p.body;
    std::string key = std::to_string(meshKey(pm)) + "|";
    for (auto& c : p.caught) key += (c.mesh ? std::to_string(meshKey(*c.mesh)) : std::string("-")) + ",";
    auto hit = g_heldCache.find(key);
    if (hit != g_heldCache.end()) { r = hit->second; r.ms = 0; return r; }
    size_t nT = pm.nT;
    int nB = (int)p.caught.size();
    r.own.assign(nT, -1);
    r.area.assign(nB, 0.0);
    if (nB) {
        MeshInfo P = info(pm);
        std::vector<MeshInfo> B;
        std::vector<double> surfA;
        for (auto& c : p.caught) {
            if (c.mesh) B.push_back(info(*c.mesh)); else B.push_back(MeshInfo{});
            double a = 0;
            for (float x : B.back().area) a += x;
            surfA.push_back(a);
        }
        double tol = 0.02 + P.diag * 2e-5, pad = tol * 12;
        Grid g;
        g.N = (int)clampi(std::round(std::cbrt((double)nT) * 1.3), 4, 48);
        for (int k = 0; k < 3; ++k) { g.o[k] = pm.lo[k] - pad; g.cs[k] = (pm.hi[k] - pm.lo[k] + 2 * pad) / g.N; if (!(g.cs[k] > 0)) g.cs[k] = 1; }
        int N = g.N, NN = N * N * N;
        auto rng = [&](int b, size_t t, int k, int& a0, int& a1) {
            const float* q = p.caught[b].mesh->tri.data() + t * 9 + k;
            double mn = std::min({q[0], q[3], q[6]}) - pad, mx = std::max({q[0], q[3], q[6]}) + pad;
            if (mx < g.o[k] || mn > g.o[k] + g.cs[k] * N) return false;
            a0 = g.cellOf(mn, k);
            a1 = g.cellOf(mx, k);
            return true;
        };
        g.count.assign(NN + 1, 0);
        std::vector<int> fill;
        for (int pass = 0; pass < 2; ++pass) {
            if (pass) {
                for (int c = 0; c < NN; ++c) g.count[c + 1] += g.count[c];
                fill.assign(g.count.begin(), g.count.begin() + NN);
                g.eb.resize(g.count[NN]);
                g.et.resize(g.count[NN]);
            }
            for (int b = 0; b < nB; ++b) {
                if (!p.caught[b].mesh) continue;
                for (size_t t = 0; t < p.caught[b].mesh->nT; ++t) {
                    int x0, x1, y0, y1, z0, z1;
                    if (!rng(b, t, 0, x0, x1) || !rng(b, t, 1, y0, y1) || !rng(b, t, 2, z0, z1)) continue;
                    for (int x = x0; x <= x1; ++x)
                        for (int y = y0; y <= y1; ++y)
                            for (int z = z0; z <= z1; ++z) {
                                int cell = (x * N + y) * N + z;
                                if (!pass) g.count[cell + 1]++;
                                else { int f = fill[cell]++; g.eb[f] = b; g.et[f] = (int)t; }
                            }
                }
            }
        }
        const float* tri = pm.tri.data();
        for (size_t t = 0; t < nT; ++t) {
            const float* q = tri + t * 9;
            double cx = (q[0] + q[3] + q[6]) / 3, cy = (q[1] + q[4] + q[7]) / 3, cz = (q[2] + q[5] + q[8]) / 3;
            double nx = P.n[t * 3], ny = P.n[t * 3 + 1], nz = P.n[t * 3 + 2];
            int cell = g.cell(cx, cy, cz), best = -1;
            double bd = 1e300;
            for (int e = g.count[cell]; e < g.count[cell + 1]; ++e) {
                int bb = g.eb[e], k = g.et[e];
                const float* bn = &B[bb].n[k * 3];
                if (bn[0] * nx + bn[1] * ny + bn[2] * nz > -0.5) continue;
                const float* T = p.caught[bb].mesh->tri.data() + k * 9;
                double d = std::fabs((cx - T[0]) * bn[0] + (cy - T[1]) * bn[1] + (cz - T[2]) * bn[2]);
                if (d > tol || d >= bd) continue;
                if (P.area[t] > surfA[bb] * 1.2 + 1e-6) continue;      // a speck cannot hold a whole big face
                if (onTriangle(T, bn, cx, cy, cz, tol)) { bd = d; best = bb; }
            }
            r.own[t] = best;
            if (best >= 0) r.area[best] += P.area[t];
        }
    }
    r.ms = std::round((nowSeconds() - t0) * 10000) / 10;
    if (g_heldCache.size() > 24) g_heldCache.clear();
    g_heldCache[key] = r;
    return r;
}

// ------------------------------------------------------------------------------------------------- hold lines
V3 meshCentre(const MeshData& m) { return {(m.lo[0] + m.hi[0]) / 2, (m.lo[1] + m.hi[1]) / 2, (m.lo[2] + m.hi[2]) / 2}; }

V3 lumpAt(const Lump& c) {
    if (c.at.is_array() && c.at.size() == 3 && c.at[0].is_number()) return {c.at[0].get<double>(), c.at[1].get<double>(), c.at[2].get<double>()};
    return c.mesh ? meshCentre(*c.mesh) : V3{0, 0, 0};
}

double envR(const Part& p) {
    V3 d = sub3(p.envHi, p.envLo);
    return std::max(1e-3, std::sqrt(dot3(d, d)) / 2);
}

// the part's triangles along one direction, in a 2D grid across it: every ray along that direction asks one cell
namespace {
struct Column {
    V3 d{}, u{}, v{};
    double u0 = 0, v0 = 0, cu = 1, cv = 1;
    int N = 1;
    std::vector<std::vector<int>> cells;
};
}
static Column column(const MeshData& m, const V3& d) {
    Column c;
    c.d = unit3(d);
    c.u = unit3(cross3(c.d, std::fabs(c.d[2]) < 0.9 ? V3{0, 0, 1} : V3{1, 0, 0}));
    c.v = cross3(c.d, c.u);
    double ulo = 1e300, uhi = -1e300, vlo = 1e300, vhi = -1e300;
    const float* T = m.tri.data();
    for (size_t i = 0; i < m.nT * 3; ++i) {
        V3 q{T[i * 3], T[i * 3 + 1], T[i * 3 + 2]};
        double a = dot3(q, c.u), b = dot3(q, c.v);
        ulo = std::min(ulo, a); uhi = std::max(uhi, a); vlo = std::min(vlo, b); vhi = std::max(vhi, b);
    }
    c.N = (int)clampi(std::round(std::sqrt((double)m.nT) * 0.8), 4, 160);
    c.u0 = ulo; c.v0 = vlo;
    c.cu = std::max(1e-9, (uhi - ulo) / c.N);
    c.cv = std::max(1e-9, (vhi - vlo) / c.N);
    c.cells.assign((size_t)c.N * c.N, {});
    for (size_t t = 0; t < m.nT; ++t) {
        double a0 = 1e300, a1 = -1e300, b0 = 1e300, b1 = -1e300;
        for (int k = 0; k < 3; ++k) {
            V3 q{T[t * 9 + k * 3], T[t * 9 + k * 3 + 1], T[t * 9 + k * 3 + 2]};
            double a = dot3(q, c.u), b = dot3(q, c.v);
            a0 = std::min(a0, a); a1 = std::max(a1, a); b0 = std::min(b0, b); b1 = std::max(b1, b);
        }
        int i0 = (int)clampi(std::floor((a0 - c.u0) / c.cu), 0, c.N - 1), i1 = (int)clampi(std::floor((a1 - c.u0) / c.cu), 0, c.N - 1);
        int j0 = (int)clampi(std::floor((b0 - c.v0) / c.cv), 0, c.N - 1), j1 = (int)clampi(std::floor((b1 - c.v0) / c.cv), 0, c.N - 1);
        for (int i = i0; i <= i1; ++i)
            for (int j = j0; j <= j1; ++j) c.cells[(size_t)i * c.N + j].push_back((int)t);
    }
    return c;
}
// the nearest hit beyond t > 1e-6 along the column's direction (sg +1) or against it (sg -1), or < 0
static double firstHit(const MeshData& m, const Column& c, const V3& o, int sg) {
    double a = dot3(o, c.u), b = dot3(o, c.v);
    int i = (int)std::floor((a - c.u0) / c.cu), j = (int)std::floor((b - c.v0) / c.cv);
    if (i < 0 || j < 0 || i >= c.N || j >= c.N) return -1;
    V3 d{c.d[0] * sg, c.d[1] * sg, c.d[2] * sg};
    double best = 1e300;
    const float* T = m.tri.data();
    for (int t : c.cells[(size_t)i * c.N + j]) {
        const float* q = T + (size_t)t * 9;
        V3 p0{q[0], q[1], q[2]}, e1{q[3] - q[0], q[4] - q[1], q[5] - q[2]}, e2{q[6] - q[0], q[7] - q[1], q[8] - q[2]};
        V3 pv = cross3(d, e2);
        double det = dot3(e1, pv);
        if (std::fabs(det) < 1e-14) continue;
        double inv = 1 / det;
        V3 tv = sub3(o, p0);
        double u = dot3(tv, pv) * inv;
        if (u < 0 || u > 1) continue;
        V3 qv = cross3(tv, e1);
        double v = dot3(d, qv) * inv;
        if (v < 0 || u + v > 1) continue;
        double tt = dot3(e2, qv) * inv;
        if (tt > 1e-6 && tt < best) best = tt;
    }
    return best < 1e300 ? best : -1;
}

static std::map<std::string, Column> g_columns;

Hold holds(const Part& p, const Lump& c) {
    Hold h;
    if (!c.mesh || !c.mesh->nT || !p.body || !p.body->nT || !p.hasPull) return h;
    const MeshData& m = *c.mesh;
    MeshInfo I = info(m);
    size_t nT = m.nT, N = std::min<size_t>(nT, 30);
    double e = std::max(I.diag * 0.004, 0.01);
    std::vector<V3> pts;
    for (size_t k = 0; k < N; ++k) {
        size_t t = k * nT / N;
        const float* o = m.tri.data() + t * 9;
        pts.push_back({(o[0] + o[3] + o[6]) / 3 - I.n[t * 3] * e, (o[1] + o[4] + o[7]) / 3 - I.n[t * 3 + 1] * e, (o[2] + o[5] + o[8]) / 3 - I.n[t * 3 + 2] * e});
    }
    // the closed mold's box: the part, its pieces where they sit, its lumps
    V3 lo = p.body->lo, hi = p.body->hi;
    auto grow = [&](const std::shared_ptr<MeshData>& q) { if (q) for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], q->lo[k]); hi[k] = std::max(hi[k], q->hi[k]); } };
    for (auto& q : p.pieces) grow(q.mesh);
    for (auto& q : p.caught) grow(q.mesh);
    std::string key = std::to_string(meshKey(*p.body)) + "|" + std::to_string(p.pull[0]) + "," + std::to_string(p.pull[1]) + "," + std::to_string(p.pull[2]);
    auto it = g_columns.find(key);
    if (it == g_columns.end()) {
        if (g_columns.size() > 16) g_columns.clear();
        it = g_columns.emplace(key, column(*p.body, p.pull)).first;
    }
    const Column& col = it->second;
    V3 at = lumpAt(c);
    for (int sg : {1, -1}) {
        HoldDir x;
        x.sg = sg;
        x.d = {p.pull[0] * sg, p.pull[1] * sg, p.pull[2] * sg};
        std::vector<V3> all{at};
        all.insert(all.end(), pts.begin(), pts.end());
        for (size_t j = 0; j < all.size(); ++j) {
            const V3& q = all[j];
            double t = firstHit(*p.body, col, q, sg);
            double tb = 1e300;
            for (int a = 0; a < 3; ++a) if (std::fabs(x.d[a]) > 1e-9) tb = std::min(tb, ((x.d[a] > 0 ? hi[a] : lo[a]) - q[a]) / x.d[a]);
            Ray r = t >= 0 ? Ray{q, t, true} : Ray{q, std::max(0.0, tb), false};
            if (!j) { x.rest = r; continue; }
            x.rays.push_back(r);
            if (r.hit) { x.min = std::min(x.min, r.t); x.max = std::max(x.max, r.t); }
        }
        h.dirs.push_back(x);
    }
    return h;
}

// ------------------------------------------------------------------------------------------------- the preview
static V3 wayDir(const json& w) {
    if (w.contains("dir") && w["dir"].is_array() && w["dir"].size() == 3) return unit3({w["dir"][0].get<double>(), w["dir"][1].get<double>(), w["dir"][2].get<double>()});
    return {0, 0, 1};
}
static double extentAlong(const MeshData& m, const V3& d) {
    double lo = 1e300, hi = -1e300;
    for (int i = 0; i < 8; ++i) {
        V3 c{i & 1 ? m.hi[0] : m.lo[0], i & 2 ? m.hi[1] : m.lo[1], i & 4 ? m.hi[2] : m.lo[2]};
        double v = dot3(c, d);
        lo = std::min(lo, v); hi = std::max(hi, v);
    }
    return hi - lo;
}
V3 outDir(const Part& p, const json& w) {
    return w.value("leaves_with", std::string()) == "core" ? V3{-p.pull[0], -p.pull[1], -p.pull[2]} : p.pull;
}
V3 previewOffset(const Part& p, const Lump& c, const json& w, double k) {
    if (!c.mesh) return {0, 0, 0};
    V3 d = wayDir(w);
    double R = envR(p), ext = extentAlong(*c.mesh, d), run = std::max(ext * 1.25, R * 0.22);
    if (w.value("kind", std::string()) != "lifter") return {d[0] * run * k, d[1] * run * k, d[2] * run * k};
    V3 o = outDir(p, w);
    double run2 = std::max(extentAlong(*c.mesh, o) * 1.25, R * 0.3), lean = std::min(run * 0.6, R * 0.12);
    double a = smooth(0, 0.4, k), b = smooth(0.35, 1, k);
    return add3(add3({0, 0, 0}, d, lean * a), o, run2 * b);
}

// ------------------------------------------------------------------------------------------------- words
std::string fmt(double x) {
    char b[32];
    snprintf(b, sizeof b, "%.1f", std::fabs(x) < 0.005 ? 0.0 : x);
    std::string s = b;
    if (s.size() > 2 && s.substr(s.size() - 2) == ".0") s.resize(s.size() - 2);
    return s == "-0" ? "0" : s;
}
static std::string thousands(long long v) {
    std::string s = std::to_string(std::llabs(v)), out;
    for (size_t i = 0; i < s.size(); ++i) { if (i && (s.size() - i) % 3 == 0) out += ','; out += s[i]; }
    return (v < 0 ? "-" : "") + out;
}
std::string mm3Text(double v) {
    char b[48];
    if (v < 1) snprintf(b, sizeof b, v >= 0.1 ? "%.2f" : "%.2g", v);
    else if (v >= 100) return thousands(std::llround(v)) + " mm\xC2\xB3";
    else snprintf(b, sizeof b, "%.1f", v);
    return std::string(b) + " mm\xC2\xB3";
}
std::string dirWords(const V3& d0, const V3& pull, bool hasPull) {
    V3 d = unit3(d0);
    if (!hasPull) {                                    // no pull yet: up, down or level
        double a = std::acos(clampi(d[2], -1, 1)) * 180 / 3.14159265358979;
        if (a < 1) return "straight up";
        if (a > 179) return "straight down";
        if (std::fabs(a - 90) < 1) return "level";
        return a < 90 ? "up, " + std::to_string((int)std::lround(a)) + "\xC2\xB0 off straight up" : "down, " + std::to_string((int)std::lround(180 - a)) + "\xC2\xB0 off straight down";
    }
    double a = std::acos(clampi(dot3(d, unit3(pull)), -1, 1)) * 180 / 3.14159265358979;
    auto deg = [](double x) { return std::to_string((int)std::lround(x)) + "\xC2\xB0"; };
    if (a < 1) return "along the pull";
    if (a > 179) return "against the pull";
    if (a < 45) return "along the pull, " + deg(a) + " off it";
    if (a > 135) return "against the pull, " + deg(180 - a) + " off it";
    if (std::fabs(a - 90) < 1) return "sideways";
    return a < 90 ? "sideways, tilted " + deg(90 - a) + " toward the pull" : "sideways, tilted " + deg(a - 90) + " against the pull";
}
std::string movesWords(const Piece& q, const V3& pull, bool hasPull, const char* sep) {
    std::string out;
    for (size_t i = 0; i < q.moves.size(); ++i) out += (i ? sep : "") + dirWords(q.moves[i].dir, pull, hasPull);
    return out;
}
std::string movesAxis(const Piece& q, const char* sep) {
    std::string out;
    for (size_t i = 0; i < q.moves.size(); ++i) out += (i ? sep : "") + dirText(q.moves[i].dir);
    return out;
}
std::string pullWords(const V3& pull) {
    double a = std::acos(clampi(unit3(pull)[2], -1, 1)) * 180 / 3.14159265358979;
    if (a < 1) return "pull straight up";
    if (a > 179) return "pull straight down";
    if (std::fabs(a - 90) < 1) return "pull level, to the side";
    return "pull tilted " + std::to_string((int)std::lround(a)) + "\xC2\xB0 from straight up";
}
std::string wayText(const Part& p, const json& w) {
    std::string t = w.value("kind", std::string("way")) + " " + (w.contains("goes") && w["goes"].is_string() ? w["goes"].get<std::string>() : dirText(wayDir(w)));
    if (w.value("kind", std::string()) == "lifter") t += ", then " + dirText(outDir(p, w));
    return t;
}
bool axisy(const std::string& t) {
    // (^|[^\w])[+-−]\s?[XYZ](\b|\s|$)
    for (size_t i = 0; i < t.size(); ++i) {
        size_t j = i, len = 0;
        if (t[i] == '+' || t[i] == '-') len = 1;
        else if (t.compare(i, 3, "\xE2\x88\x92") == 0) len = 3;
        if (!len) continue;
        if (i > 0 && (isalnum((unsigned char)t[i - 1]) || t[i - 1] == '_')) continue;
        j = i + len;
        if (j < t.size() && t[j] == ' ') ++j;
        if (j < t.size() && (t[j] == 'X' || t[j] == 'Y' || t[j] == 'Z')) {
            size_t k = j + 1;
            if (k >= t.size() || !(isalnum((unsigned char)t[k]) || t[k] == '_')) return true;
        }
    }
    return false;
}
int issueNo(const Part& p, const Lump& c) {
    size_t k = c.name.size();
    while (k > 0 && isdigit((unsigned char)c.name[k - 1])) --k;
    if (k < c.name.size()) return atoi(c.name.c_str() + k);
    for (size_t i = 0; i < p.caught.size(); ++i) if (&p.caught[i] == &c) return (int)i + 1;
    return 0;
}
std::string draftLabel(const Lump& c, bool ways) {
    auto low = [](std::string s) { for (auto& ch : s) ch = (char)tolower((unsigned char)ch); return s; };
    const std::string& n = c.label;
    bool generic = n.empty() || n.rfind("lump", 0) == 0 || n.rfind("draft", 0) == 0 || n.rfind("caught", 0) == 0;
    std::string t = c.feature.empty() ? (generic ? std::string() : n)
                    : (generic || low(c.feature).find(low(n)) != std::string::npos) ? c.feature : n + ": " + c.feature;
    if (!ways && axisy(t)) {
        std::vector<std::pair<std::string, std::string>> bits;      // (what came before it, the piece)
        std::string cur, before;
        for (size_t i = 0; i < t.size(); ++i) {
            if (t[i] == ',' || t[i] == ';') {
                bits.push_back({before, cur});
                before = std::string(1, t[i]) + " ";
                cur.clear();
                while (i + 1 < t.size() && t[i + 1] == ' ') ++i;
            } else cur += t[i];
        }
        bits.push_back({before, cur});
        std::string out;
        for (auto& [sep, piece] : bits) if (!piece.empty() && !axisy(piece)) out += (out.empty() ? std::string() : sep) + piece;
        t = out;
    }
    return t.empty() ? std::string("a lump the quick draft found") : t;
}
bool tiny(const Part& p, const Lump& c) {
    double tot = 0;
    for (auto& x : p.caught) tot += x.mm3;
    return c.mm3 < 1 || c.mm3 < tot * 0.0005;
}
std::string bandKey(const std::string& b) { return b == "clever" ? "moderate" : b == "break" ? "revise" : b; }
std::string bandWord(const std::string& b0) {
    std::string b = bandKey(b0);
    if (b == "plain") return "Plain";
    if (b == "moderate") return "Moderate";
    if (b == "hard") return "Hard";
    if (b == "revise") return "Revise";
    return b0;
}
std::string bandOfValue(double v) { return v >= 80 ? "plain" : v >= 50 ? "moderate" : v >= 20 ? "hard" : "revise"; }

}  // namespace caught
