#include "common.h"
#include "section_geo.h"
#include "state.h"

#include <BRepAdaptor_Surface.hxx>
#include <BRep_Tool.hxx>
#include <GeomAPI_ProjectPointOnSurf.hxx>
#include <Geom_Surface.hxx>
#include <Poly_Triangulation.hxx>
#include <TopLoc_Location.hxx>

#include <unordered_map>

namespace {
const double COS_CREASE = std::cos(25.0 * 3.14159265358979 / 180);   // pm-mesh.js CREASE_DEG
const double COS_FLAT = std::cos(1.0 * 3.14159265358979 / 180);

V3 triRaw(const std::vector<float>& T, int t) {
    const float* o = &T[(size_t)t * 9];
    V3 a{o[0], o[1], o[2]}, b{o[3], o[4], o[5]}, c{o[6], o[7], o[8]};
    return cross3(sub3(b, a), sub3(c, a));
}

void bounds(SectionGeo& g) {
    g.lo = {1e300, 1e300, 1e300};
    g.hi = {-1e300, -1e300, -1e300};
    for (size_t i = 0; i < g.nT * 3; ++i)
        for (int k = 0; k < 3; ++k) { g.lo[k] = std::min(g.lo[k], (double)g.tri[i * 3 + k]); g.hi[k] = std::max(g.hi[k], (double)g.tri[i * 3 + k]); }
    if (!g.nT) { g.lo = {0, 0, 0}; g.hi = {0, 0, 0}; }
    V3 d = sub3(g.hi, g.lo);
    g.diag = std::sqrt(dot3(d, d));
    if (g.diag <= 0) g.diag = 1;
}

void normals(SectionGeo& g) {
    g.tn.assign(g.nT * 3, 0);
    g.ta.assign(g.nT, 0);
    for (size_t t = 0; t < g.nT; ++t) {
        V3 r = triRaw(g.tri, (int)t);
        double l = std::sqrt(dot3(r, r));
        g.ta[t] = (float)(l * 0.5);
        if (l > 0) for (int k = 0; k < 3; ++k) g.tn[t * 3 + k] = (float)(r[k] / l);
    }
}

struct QKey {
    long long x, y, z;
    bool operator==(const QKey& o) const { return x == o.x && y == o.y && z == o.z; }
};
struct QHash {
    size_t operator()(const QKey& k) const { return (size_t)(k.x * 73856093LL) ^ (size_t)(k.y * 19349663LL) ^ (size_t)(k.z * 83492791LL); }
};
}

// The browser's buildMesh, as far as faces go: corners joined, needle triangles given a neighbour's plane, flat patches
// (neighbours within 1 degree), which of them are real flat faces (at least three times the largest smooth patch
// beside them), then the rest joined into curved faces across edges sharper than nothing but softer than 25 degrees.
std::shared_ptr<SectionGeo> geoFromMesh(const MeshData& m, const std::vector<std::array<int, 2>>* faceRuns) {
    double t0 = nowSeconds();
    auto gp = std::make_shared<SectionGeo>();
    SectionGeo& g = *gp;
    g.nT = m.nT;
    g.tri = m.tri;
    bounds(g);
    normals(g);
    const size_t nT = g.nT, nC = nT * 3;
    // ---- join corners that sit at the same point
    double q = 1 / std::max(g.diag * 2e-6, 1e-6);
    std::unordered_map<QKey, int, QHash> ids;
    ids.reserve(nC);
    g.cv.assign(nC, 0);
    std::vector<int> vFirst;
    for (size_t i = 0; i < nC; ++i) {
        QKey k{std::llround((g.tri[i * 3] - g.lo[0]) * q), std::llround((g.tri[i * 3 + 1] - g.lo[1]) * q), std::llround((g.tri[i * 3 + 2] - g.lo[2]) * q)};
        auto it = ids.emplace(k, (int)ids.size());
        if (it.second) vFirst.push_back((int)i);
        g.cv[i] = it.first->second;
    }
    const int nV = (int)ids.size();
    // ---- which triangles touch each corner point
    g.vStart.assign(nV + 1, 0);
    for (size_t i = 0; i < nC; ++i) g.vStart[g.cv[i] + 1]++;
    for (int i = 0; i < nV; ++i) g.vStart[i + 1] += g.vStart[i];
    g.vTri.assign(nC, 0);
    {
        std::vector<int> fill(g.vStart.begin(), g.vStart.end() - 1);
        for (size_t i = 0; i < nC; ++i) g.vTri[fill[g.cv[i]]++] = (int)(i / 3);
    }
    // ---- needles: long thin triangles whose own normal is noise take the plane of a well-shaped neighbour
    {
        double tol = g.diag * 1e-4 + 1e-3;
        std::vector<char> known(nT, 0);
        std::vector<int> needles;
        for (size_t t = 0; t < nT; ++t) {
            double L2 = 0;
            for (int k = 0; k < 3; ++k) {
                const float* a = &g.tri[t * 9 + k * 3];
                const float* b = &g.tri[t * 9 + ((k + 1) % 3) * 3];
                L2 = std::max(L2, (double)(a[0] - b[0]) * (a[0] - b[0]) + (double)(a[1] - b[1]) * (a[1] - b[1]) + (double)(a[2] - b[2]) * (a[2] - b[2]));
            }
            if (g.ta[t] > g.diag * g.diag * 1e-12 && g.ta[t] >= 0.02 * L2) known[t] = 1; else needles.push_back((int)t);
        }
        auto offPlane = [&](int t, int s) {
            double nx = g.tn[s * 3], ny = g.tn[s * 3 + 1], nz = g.tn[s * 3 + 2], worst = 0;
            const float* p = &g.tri[(size_t)s * 9];
            for (int c = 0; c < 3; ++c) {
                const float* qq = &g.tri[(size_t)t * 9 + c * 3];
                worst = std::max(worst, std::fabs((qq[0] - p[0]) * nx + (qq[1] - p[1]) * ny + (qq[2] - p[2]) * nz));
            }
            return worst;
        };
        for (int pass = 0; pass < 12 && !needles.empty(); ++pass) {
            std::vector<int> left;
            for (int t : needles) {
                int best = -1;
                double bestD = tol;
                for (int k = 0; k < 3; ++k) {
                    int v = g.cv[(size_t)t * 3 + k];
                    for (int j = g.vStart[v]; j < g.vStart[v + 1]; ++j) {
                        int s = g.vTri[j];
                        if (s == t || !known[s]) continue;
                        double d = offPlane(t, s);
                        if (d <= bestD) { bestD = d; best = s; }
                    }
                }
                if (best >= 0) { for (int k = 0; k < 3; ++k) g.tn[(size_t)t * 3 + k] = g.tn[(size_t)best * 3 + k]; known[t] = 2; }
                else left.push_back(t);
            }
            if (left.size() == needles.size()) break;
            needles = left;
        }
        for (int t : needles) {                           // in a curved wall: the average of the neighbours around it
            double ax = 0, ay = 0, az = 0;
            for (int k = 0; k < 3; ++k) {
                int v = g.cv[(size_t)t * 3 + k];
                for (int j = g.vStart[v]; j < g.vStart[v + 1]; ++j) {
                    int s = g.vTri[j];
                    if (known[s]) { ax += g.tn[s * 3] * g.ta[s]; ay += g.tn[s * 3 + 1] * g.ta[s]; az += g.tn[s * 3 + 2] * g.ta[s]; }
                }
            }
            double al = std::sqrt(ax * ax + ay * ay + az * az);
            if (al > 0 && ax * g.tn[t * 3] + ay * g.tn[t * 3 + 1] + az * g.tn[t * 3 + 2] > -0.5 * al) {
                g.tn[t * 3] = (float)(ax / al); g.tn[t * 3 + 1] = (float)(ay / al); g.tn[t * 3 + 2] = (float)(az / al);
            }
        }
    }
    if (faceRuns && !faceRuns->empty()) {
        // the part drawn from its triangles: the engine's own faces
        g.faceOf.assign(nT, -1);
        for (size_t f = 0; f < faceRuns->size(); ++f)
            for (int k = (*faceRuns)[f][0]; k < (*faceRuns)[f][0] + (*faceRuns)[f][1] && k < (int)nT; ++k) g.faceOf[k] = (int)f;
        int extra = (int)faceRuns->size();
        for (auto& f : g.faceOf) if (f < 0) f = extra;
        g.flatOf.assign(nT, 0);
    } else {
        // ---- edges: which two triangles meet at each one
        struct E { int t0, t1, n; };
        std::unordered_map<unsigned long long, int> emap;
        emap.reserve(nC);
        std::vector<E> edges;
        for (size_t t = 0; t < nT; ++t)
            for (int k = 0; k < 3; ++k) {
                int a = g.cv[t * 3 + k], b = g.cv[t * 3 + (k + 1) % 3];
                if (a == b) continue;
                unsigned long long key = a < b ? ((unsigned long long)a << 32) | (unsigned)b : ((unsigned long long)b << 32) | (unsigned)a;
                auto it = emap.find(key);
                if (it == emap.end()) { emap.emplace(key, (int)edges.size()); edges.push_back(E{(int)t, -1, 1}); }
                else { E& e = edges[it->second]; if (e.n == 1) e.t1 = (int)t; e.n++; }
            }
        auto ndot = [&](int a, int b) { return g.tn[a * 3] * g.tn[b * 3] + g.tn[a * 3 + 1] * g.tn[b * 3 + 1] + g.tn[a * 3 + 2] * g.tn[b * 3 + 2]; };
        std::vector<int> par(nT);
        for (size_t t = 0; t < nT; ++t) par[t] = (int)t;
        std::function<int(int)> find = [&](int x) { while (par[x] != x) { par[x] = par[par[x]]; x = par[x]; } return x; };
        auto join = [&](int x, int y) { x = find(x); y = find(y); if (x != y) par[y] = x; };
        for (auto& e : edges) if (e.n == 2 && ndot(e.t0, e.t1) > COS_FLAT) join(e.t0, e.t1);
        std::vector<double> gArea(nT, 0), gBig(nT, 0);
        for (size_t t = 0; t < nT; ++t) gArea[find((int)t)] += g.ta[t];
        auto sharp = [&](const E& e) { double d = ndot(e.t0, e.t1); return d < COS_CREASE && d > -0.995; };
        for (auto& e : edges) {
            if (e.n != 2 || sharp(e) || ndot(e.t0, e.t1) > COS_FLAT) continue;
            int g0 = find(e.t0), g1 = find(e.t1);
            if (g0 == g1) continue;
            gBig[g0] = std::max(gBig[g0], gArea[g1]);
            gBig[g1] = std::max(gBig[g1], gArea[g0]);
        }
        std::vector<char> flatRoot(nT, 0);
        for (size_t t = 0; t < nT; ++t) if (par[t] == (int)t) flatRoot[t] = gArea[t] >= 3 * gBig[t] ? 1 : 0;
        g.flatOf.assign(nT, 0);
        for (size_t t = 0; t < nT; ++t) g.flatOf[t] = flatRoot[find((int)t)];
        for (auto& e : edges) {
            if (e.n != 2 || sharp(e)) continue;
            if (!g.flatOf[e.t0] && !g.flatOf[e.t1]) join(e.t0, e.t1);
        }
        g.faceOf.assign(nT, 0);
        std::unordered_map<int, int> fid;
        for (size_t t = 0; t < nT; ++t) {
            int r = find((int)t);
            auto it = fid.emplace(r, (int)fid.size());
            g.faceOf[t] = it.first->second;
        }
    }
    int nF = 0;
    for (int f : g.faceOf) nF = std::max(nF, f + 1);
    g.faces.assign(nF, {});
    for (size_t t = 0; t < nT; ++t) g.faces[g.faceOf[t]].push_back((int)t);
    g.buildMs = (nowSeconds() - t0) * 1000;
    return gp;
}

std::shared_ptr<SectionGeo> geoFromFaces(const std::vector<TopoDS_Face>& faces) {
    double t0 = nowSeconds();
    auto gp = std::make_shared<SectionGeo>();
    SectionGeo& g = *gp;
    g.exact = true;
    g.exactFaces = faces;
    g.faces.assign(faces.size(), {});
    for (size_t f = 0; f < faces.size(); ++f) {
        TopLoc_Location loc;
        occ::handle<Poly_Triangulation> tr = BRep_Tool::Triangulation(faces[f], loc);
        if (tr.IsNull()) continue;
        gp_Trsf T = loc.Transformation();
        bool rev = faces[f].Orientation() == TopAbs_REVERSED;
        for (int i = 1; i <= tr->NbTriangles(); ++i) {
            int a, b, c;
            tr->Triangle(i).Get(a, b, c);
            if (rev) std::swap(b, c);
            for (int k : {a, b, c}) {
                gp_Pnt p = tr->Node(k).Transformed(T);
                g.tri.push_back((float)p.X()); g.tri.push_back((float)p.Y()); g.tri.push_back((float)p.Z());
            }
            g.faces[f].push_back((int)g.faceOf.size());
            g.faceOf.push_back((int)f);
        }
    }
    g.nT = g.faceOf.size();
    bounds(g);
    normals(g);
    g.buildMs = (nowSeconds() - t0) * 1000;
    return gp;
}

namespace {
// the outward normal of a real face at a point on it (scene.cpp's rule)
bool exactNormal(const TopoDS_Face& f, const V3& at, V3& n) {
    occ::handle<Geom_Surface> s = BRep_Tool::Surface(f);
    if (s.IsNull()) return false;
    GeomAPI_ProjectPointOnSurf proj(gp_Pnt(at[0], at[1], at[2]), s);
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

V3 triN(const SectionGeo& g, int t) { return {g.tn[(size_t)t * 3], g.tn[(size_t)t * 3 + 1], g.tn[(size_t)t * 3 + 2]}; }

// the shaded normal at a point of a triangle: its corner normals (smooth inside a face) mixed by where the point lies
V3 smoothNormalAt(const SectionGeo& g, int t, const V3& q) {
    const float* T = &g.tri[(size_t)t * 9];
    V3 A{T[0], T[1], T[2]}, e1{T[3] - T[0], T[4] - T[1], T[5] - T[2]}, e2{T[6] - T[0], T[7] - T[1], T[8] - T[2]};
    V3 w = sub3(q, A);
    double d11 = dot3(e1, e1), d12 = dot3(e1, e2), d22 = dot3(e2, e2), dw1 = dot3(w, e1), dw2 = dot3(w, e2), den = d11 * d22 - d12 * d12;
    V3 own = triN(g, t);
    if (std::fabs(den) < 1e-20 || g.cv.empty()) return own;
    double b = clampd((d22 * dw1 - d12 * dw2) / den, 0, 1), c = clampd((d11 * dw2 - d12 * dw1) / den, 0, 1), a = std::max(0.0, 1 - b - c);
    double wts[3] = {a, b, c};
    V3 n{0, 0, 0};
    for (int k = 0; k < 3; ++k) {
        V3 cn{0, 0, 0};
        if (g.flatOf[t]) cn = own;
        else {
            int v = g.cv[(size_t)t * 3 + k];
            for (int j = g.vStart[v]; j < g.vStart[v + 1]; ++j) {
                int s = g.vTri[j];
                if (g.faceOf[s] != g.faceOf[t]) continue;
                V3 ns = triN(g, s);
                if (dot3(ns, own) < COS_CREASE) continue;
                cn = add3(cn, ns, g.ta[s] + 1e-9);
            }
            if (dot3(cn, cn) < 1e-24) cn = own;
        }
        n = add3(n, unit3(cn), wts[k]);
    }
    n = unit3(n);
    return dot3(n, own) > 0.2 ? n : own;
}

V3 closestOnTri(const V3& p, const V3& a, const V3& b, const V3& c) {      // the usual region test
    V3 ab = sub3(b, a), ac = sub3(c, a), ap = sub3(p, a);
    double d1 = dot3(ab, ap), d2 = dot3(ac, ap);
    if (d1 <= 0 && d2 <= 0) return a;
    V3 bp = sub3(p, b);
    double d3 = dot3(ab, bp), d4 = dot3(ac, bp);
    if (d3 >= 0 && d4 <= d3) return b;
    double vc = d1 * d4 - d3 * d2;
    if (vc <= 0 && d1 >= 0 && d3 <= 0) return add3(a, ab, d1 / (d1 - d3));
    V3 cp = sub3(p, c);
    double d5 = dot3(ab, cp), d6 = dot3(ac, cp);
    if (d6 >= 0 && d5 <= d6) return c;
    double vb = d5 * d2 - d1 * d6;
    if (vb <= 0 && d2 >= 0 && d6 <= 0) return add3(a, ac, d2 / (d2 - d6));
    double va = d3 * d6 - d5 * d4;
    if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) return add3(b, sub3(c, b), (d4 - d3) / ((d4 - d3) + (d5 - d6)));
    double den = 1 / (va + vb + vc);
    return add3(add3(a, ab, vb * den), ac, vc * den);
}
}

// The browser's rule (app.js faceAt). A mesh face is a smooth patch, and one patch can hold a flat face plus slightly
// slanted faces running on from it. Flat means: the triangles lying in the clicked triangle's own plane (every corner
// within 5 microns, more on a big body) make up at least a third of the patch's area; then the face is those
// triangles and the cut lies in that plane. Otherwise it is curved: the whole patch, and the plane touching it at the
// point, square to the smooth normal there. The part's real faces: flat when the surface is a plane.
FaceFound faceAt(const SectionGeo& g, int tri, int face, const V3& local) {
    FaceFound out;
    if (g.exact) {
        if (face < 0 && tri >= 0 && tri < (int)g.nT) face = g.faceOf[tri];
        if (face < 0 || face >= (int)g.exactFaces.size()) return out;
        out.tris = g.faces[face];
        BRepAdaptor_Surface s(g.exactFaces[face], false);
        out.flat = s.GetType() == GeomAbs_Plane;
        V3 n;
        if (exactNormal(g.exactFaces[face], local, n)) out.n = n;
        else if (!out.tris.empty()) out.n = triN(g, out.tris[0]);
        return out;
    }
    if (tri < 0 || tri >= (int)g.nT) return out;
    const std::vector<int>& all = g.faces[g.faceOf[tri]];
    V3 r0 = triRaw(g.tri, tri);
    V3 own = std::sqrt(dot3(r0, r0)) > 1e-12 ? unit3(r0) : triN(g, tri);
    double tol = std::max(0.005, g.diag * 2e-5);
    const float* T0 = &g.tri[(size_t)tri * 9];
    double d0 = own[0] * T0[0] + own[1] * T0[1] + own[2] * T0[2];
    std::vector<int> inPlane;
    double aIn = 0, aAll = 0;
    V3 sum{0, 0, 0};
    for (int t : all) {
        V3 r = triRaw(g.tri, t);
        double a = std::sqrt(dot3(r, r));
        aAll += a;
        bool ok = true;
        for (int k = 0; k < 3 && ok; ++k) {
            const float* o = &g.tri[(size_t)t * 9 + k * 3];
            if (std::fabs(own[0] * o[0] + own[1] * o[1] + own[2] * o[2] - d0) > tol) ok = false;
        }
        if (ok) { inPlane.push_back(t); aIn += a; sum = add3(sum, r, dot3(r, own) < 0 ? -1 : 1); }
    }
    out.flat = aIn >= aAll / 3;
    out.share = aAll > 0 ? aIn / aAll : 1;
    out.tris = out.flat ? inPlane : all;
    out.n = out.flat && std::sqrt(dot3(sum, sum)) > 1e-12 ? unit3(sum) : out.flat ? own : smoothNormalAt(g, tri, local);
    return out;
}

Nearest nearestOnGeo(const SectionGeo& g, const V3& q) {
    Nearest best;
    double bd = 1e300;
    for (size_t t = 0; t < g.nT; ++t) {
        const float* o = &g.tri[t * 9];
        V3 r = closestOnTri(q, {o[0], o[1], o[2]}, {o[3], o[4], o[5]}, {o[6], o[7], o[8]});
        V3 d = sub3(r, q);
        double d2 = dot3(d, d);
        if (d2 < bd) { bd = d2; best.tri = (int)t; best.point = r; }
    }
    best.mm = std::sqrt(std::max(0.0, bd));
    return best;
}
