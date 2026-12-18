/* Prometheus window: mesh work.
   Reads binary STL, joins the triangle soup into a real surface, finds the true
   edges (so the triangle lines of the mesh are never drawn), groups triangles
   into faces that can be clicked, and answers ray hits. No libraries. */
(function () {
  'use strict';
  var PM = window.PM = window.PM || {};

  var CREASE_DEG = 25;                  // sharper than this is a real edge
  var COS_CREASE = Math.cos(CREASE_DEG * Math.PI / 180);
  var COS_FLAT = Math.cos(1.0 * Math.PI / 180);

  PM.parseSTL = function (buf) {
    var dv = new DataView(buf);
    if (buf.byteLength >= 84) {
      var n = dv.getUint32(80, true);
      if (84 + n * 50 <= buf.byteLength && n > 0) {
        var out = new Float32Array(n * 9), o = 96, k = 0;
        for (var i = 0; i < n; i++, o += 50) {
          for (var j = 0; j < 9; j++) out[k++] = dv.getFloat32(o + j * 4, true);
        }
        return out;
      }
    }
    // Text STL, just in case an engine writes one.
    var text = new TextDecoder().decode(buf), re = /vertex\s+(\S+)\s+(\S+)\s+(\S+)/g, m, a = [];
    while ((m = re.exec(text))) a.push(+m[1], +m[2], +m[3]);
    return new Float32Array(a.length - (a.length % 9) === a.length ? a : a.slice(0, a.length - (a.length % 9)));
  };

  function nextPow2(n) { var p = 1; while (p < n) p <<= 1; return p; }

  PM.buildMesh = function (tri) {
    var nT = (tri.length / 9) | 0, nC = nT * 3, i, j, k, t;
    var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (i = 0; i < nC; i++) for (k = 0; k < 3; k++) {
      var c = tri[i * 3 + k]; if (c < lo[k]) lo[k] = c; if (c > hi[k]) hi[k] = c;
    }
    if (!nT) { lo = [0, 0, 0]; hi = [0, 0, 0]; }
    var diag = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) || 1;

    // ---- join corners that sit at the same point
    var q = 1 / Math.max(diag * 2e-6, 1e-6);
    var cap = nextPow2(Math.max(16, nC * 2)), mask = cap - 1;
    var table = new Int32Array(cap).fill(-1);
    var qx = new Int32Array(nC), qy = new Int32Array(nC), qz = new Int32Array(nC);
    var cv = new Int32Array(nC);          // corner -> vertex
    var vFirst = new Int32Array(nC);      // vertex -> first corner
    var nV = 0;
    for (i = 0; i < nC; i++) {
      var ix = Math.round((tri[i * 3] - lo[0]) * q), iy = Math.round((tri[i * 3 + 1] - lo[1]) * q), iz = Math.round((tri[i * 3 + 2] - lo[2]) * q);
      var h = (Math.imul(ix, 73856093) ^ Math.imul(iy, 19349663) ^ Math.imul(iz, 83492791)) & mask;
      for (;;) {
        var e = table[h];
        if (e < 0) { table[h] = nV; qx[nV] = ix; qy[nV] = iy; qz[nV] = iz; vFirst[nV] = i; cv[i] = nV++; break; }
        if (qx[e] === ix && qy[e] === iy && qz[e] === iz) { cv[i] = e; break; }
        h = (h + 1) & mask;
      }
    }

    // ---- triangle normals and areas
    var tn = new Float32Array(nT * 3), ta = new Float32Array(nT), volume = 0;
    for (t = 0; t < nT; t++) {
      var o = t * 9;
      var ax = tri[o], ay = tri[o + 1], az = tri[o + 2];
      var ux = tri[o + 3] - ax, uy = tri[o + 4] - ay, uz = tri[o + 5] - az;
      var vx = tri[o + 6] - ax, vy = tri[o + 7] - ay, vz = tri[o + 8] - az;
      var nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      var l = Math.hypot(nx, ny, nz);
      ta[t] = l * 0.5;
      if (l > 0) { tn[t * 3] = nx / l; tn[t * 3 + 1] = ny / l; tn[t * 3 + 2] = nz / l; }
      volume += (ax * (tri[o + 4] * tri[o + 8] - tri[o + 5] * tri[o + 7])
               - ay * (tri[o + 3] * tri[o + 8] - tri[o + 5] * tri[o + 6])
               + az * (tri[o + 3] * tri[o + 7] - tri[o + 4] * tri[o + 6])) / 6;
    }

    // ---- edges: which two triangles meet at each one
    var emap = new Map(), eA = [], eB = [], eT0 = [], eT1 = [], eN = [];
    var te = new Int32Array(nT * 3);      // triangle side -> edge
    for (t = 0; t < nT; t++) for (k = 0; k < 3; k++) {
      var a = cv[t * 3 + k], b = cv[t * 3 + (k + 1) % 3];
      if (a === b) { te[t * 3 + k] = -1; continue; }
      var key = a < b ? a * nV + b : b * nV + a, id = emap.get(key);
      if (id === undefined) { id = eA.length; emap.set(key, id); eA.push(a); eB.push(b); eT0.push(t); eT1.push(-1); eN.push(1); }
      else { if (eN[id] === 1) eT1[id] = t; eN[id]++; }
      te[t * 3 + k] = id;
    }
    var nE = eA.length;

    // ---- which triangles touch each corner point
    var vCount = new Int32Array(nV + 1);
    for (i = 0; i < nC; i++) vCount[cv[i] + 1]++;
    for (i = 0; i < nV; i++) vCount[i + 1] += vCount[i];
    var vFill = vCount.slice(0, nV), vTri = new Int32Array(nC);
    for (i = 0; i < nC; i++) vTri[vFill[cv[i]]++] = (i / 3) | 0;

    // Needles: long thin triangles whose own normal is noise (their corners were rounded to 32-bit
    // floats). Each takes the plane of a well-shaped neighbour that holds all three of its corners,
    // spreading out from the well-shaped ones; a needle in a curved wall takes its neighbours' average.
    var tol = diag * 1e-4 + 1e-3, known = new Uint8Array(nT), needles = [];
    for (t = 0; t < nT; t++) {
      var o2 = t * 9, L2 = 0;
      for (k = 0; k < 3; k++) {
        var ka = o2 + k * 3, kb = o2 + ((k + 1) % 3) * 3;
        var ll = Math.pow(tri[ka] - tri[kb], 2) + Math.pow(tri[ka + 1] - tri[kb + 1], 2) + Math.pow(tri[ka + 2] - tri[kb + 2], 2);
        if (ll > L2) L2 = ll;
      }
      if (ta[t] > diag * diag * 1e-12 && ta[t] >= 0.02 * L2) known[t] = 1; else needles.push(t);
    }
    function offPlane(t, s) {          // how far the corners of t lie from the plane of s
      var nx = tn[s * 3], ny = tn[s * 3 + 1], nz = tn[s * 3 + 2], p = s * 9, worst = 0;
      for (var c = 0; c < 3; c++) {
        var q = t * 9 + c * 3, d = Math.abs((tri[q] - tri[p]) * nx + (tri[q + 1] - tri[p + 1]) * ny + (tri[q + 2] - tri[p + 2]) * nz);
        if (d > worst) worst = d;
      }
      return worst;
    }
    for (var pass = 0; pass < 12 && needles.length; pass++) {
      var left = [];
      for (var ni = 0; ni < needles.length; ni++) {
        t = needles[ni];
        var best = -1, bestD = tol;
        for (k = 0; k < 3; k++) {
          var vv = cv[t * 3 + k];
          for (j = vCount[vv]; j < vCount[vv + 1]; j++) {
            var s2 = vTri[j]; if (s2 === t || !known[s2]) continue;
            var dd2 = offPlane(t, s2); if (dd2 <= bestD) { bestD = dd2; best = s2; }
          }
        }
        if (best >= 0) { tn[t * 3] = tn[best * 3]; tn[t * 3 + 1] = tn[best * 3 + 1]; tn[t * 3 + 2] = tn[best * 3 + 2]; known[t] = 2; }
        else left.push(t);
      }
      if (left.length === needles.length) break;
      needles = left;
    }
    for (var nj = 0; nj < needles.length; nj++) {     // in a curved wall: the average of the neighbours around it
      t = needles[nj];
      var ax2 = 0, ay2 = 0, az2 = 0;
      for (k = 0; k < 3; k++) { var v3 = cv[t * 3 + k]; for (j = vCount[v3]; j < vCount[v3 + 1]; j++) { var s3 = vTri[j]; if (known[s3]) { ax2 += tn[s3 * 3] * ta[s3]; ay2 += tn[s3 * 3 + 1] * ta[s3]; az2 += tn[s3 * 3 + 2] * ta[s3]; } } }
      var al2 = Math.hypot(ax2, ay2, az2);
      if (al2 > 0 && ax2 * tn[t * 3] + ay2 * tn[t * 3 + 1] + az2 * tn[t * 3 + 2] > -0.5 * al2) { tn[t * 3] = ax2 / al2; tn[t * 3 + 1] = ay2 / al2; tn[t * 3 + 2] = az2 / al2; }
    }

    // ---- edge kind: 2 = sharp, 0 = lies inside a smooth or flat surface
    var eDot = new Float32Array(nE), eKind = new Uint8Array(nE);
    for (i = 0; i < nE; i++) {
      if (eN[i] !== 2) { eDot[i] = -1; eKind[i] = 2; continue; }
      var t0 = eT0[i] * 3, t1 = eT1[i] * 3;
      var d = tn[t0] * tn[t1] + tn[t0 + 1] * tn[t1 + 1] + tn[t0 + 2] * tn[t1 + 2];
      eDot[i] = d; eKind[i] = d < COS_CREASE && d > -0.995 ? 2 : 0;   // a fold back onto itself is a sheet of no thickness, not an edge
    }

    // A side with no partner (a crack where corners were rounded apart) is drawn only where another
    // face, turned away from this one, also holds that side: a real crease. Otherwise it is no edge.
    for (i = 0; i < nE; i++) {
      if (eN[i] === 2) continue;
      var t0c = eT0[i], real = false;
      for (k = 0; k < 2 && !real; k++) {
        var vc = k ? eB[i] : eA[i];
        for (j = vCount[vc]; j < vCount[vc + 1] && !real; j++) {
          var sc = vTri[j]; if (sc === t0c) continue;
          var dc = tn[sc * 3] * tn[t0c * 3] + tn[sc * 3 + 1] * tn[t0c * 3 + 1] + tn[sc * 3 + 2] * tn[t0c * 3 + 2];
          if (dc > COS_CREASE || dc < -0.995) continue;      // the same face, or a sheet folded back on it
          var pS = sc * 9, ok = true;
          for (var m2 = 0; m2 < 2; m2++) {
            var pv = vFirst[m2 ? eB[i] : eA[i]] * 3;
            if (Math.abs((tri[pv] - tri[pS]) * tn[sc * 3] + (tri[pv + 1] - tri[pS + 1]) * tn[sc * 3 + 1] + (tri[pv + 2] - tri[pS + 2]) * tn[sc * 3 + 2]) > tol) ok = false;
          }
          real = ok;
        }
      }
      eKind[i] = real ? 2 : 0;
    }

    // ---- faces. First the flat patches, then decide which of them are real flat
    // faces and which are only one strip of a curved wall, then join the curved ones.
    var par = new Int32Array(nT); for (t = 0; t < nT; t++) par[t] = t;
    function find(x) { while (par[x] !== x) { par[x] = par[par[x]]; x = par[x]; } return x; }
    function join(x, y) { x = find(x); y = find(y); if (x !== y) par[y] = x; }
    for (i = 0; i < nE; i++) if (eN[i] === 2 && eDot[i] > COS_FLAT) join(eT0[i], eT1[i]);
    var gArea = new Float64Array(nT), gBig = new Float64Array(nT);   // area, largest smooth neighbour
    for (t = 0; t < nT; t++) gArea[find(t)] += ta[t];
    for (i = 0; i < nE; i++) {
      if (eN[i] !== 2 || eKind[i] === 2 || eDot[i] > COS_FLAT) continue;
      var g0 = find(eT0[i]), g1 = find(eT1[i]); if (g0 === g1) continue;
      if (gArea[g1] > gBig[g0]) gBig[g0] = gArea[g1];
      if (gArea[g0] > gBig[g1]) gBig[g1] = gArea[g0];
    }
    var flat = new Uint8Array(nT);
    for (t = 0; t < nT; t++) if (par[t] === t) flat[t] = gArea[t] >= 3 * gBig[t] ? 1 : 0;
    var flatOf = new Uint8Array(nT);
    for (t = 0; t < nT; t++) flatOf[t] = flat[find(t)];
    for (i = 0; i < nE; i++) {
      if (eN[i] !== 2 || eKind[i] === 2) continue;
      if (!flatOf[eT0[i]] && !flatOf[eT1[i]]) join(eT0[i], eT1[i]);
    }
    var faceOf = new Int32Array(nT), faceId = new Map(), nF = 0;
    for (t = 0; t < nT; t++) {
      var r = find(t), f = faceId.get(r);
      if (f === undefined) { f = nF++; faceId.set(r, f); }
      faceOf[t] = f;
    }
    // An edge between two faces that meet smoothly is a tangent edge: drawn faint.
    for (i = 0; i < nE; i++) if (eKind[i] === 0 && eN[i] === 2 && faceOf[eT0[i]] !== faceOf[eT1[i]]) eKind[i] = 1;
    /* A sliver face (a nick a few hundredths of the body wide, such as a slider's path grazing a wall) keeps its
       surface but not its dark outline: its edges are drawn only where they are a silhouette, like a smooth wall's.
       A bore cut on a slant through a block comes as dozens of such strips. Width of a face = 2 * area / rim length. */
    var fA = new Float64Array(nF), fP = new Float64Array(nF);
    for (t = 0; t < nT; t++) fA[faceOf[t]] += ta[t];
    var eLen = new Float64Array(nE);
    for (i = 0; i < nE; i++) {
      var pa = vFirst[eA[i]] * 3, pb = vFirst[eB[i]] * 3;
      eLen[i] = Math.hypot(tri[pa] - tri[pb], tri[pa + 1] - tri[pb + 1], tri[pa + 2] - tri[pb + 2]);
      var f0 = faceOf[eT0[i]], f1 = eT1[i] >= 0 ? faceOf[eT1[i]] : -1;
      if (f0 !== f1) { fP[f0] += eLen[i]; if (f1 >= 0) fP[f1] += eLen[i]; }
    }
    var fW = new Float64Array(nF), thin = Math.max(0.05, diag * 0.012), small = Math.pow(diag * 0.03, 2), sliver = new Uint8Array(nF);
    for (i = 0; i < nF; i++) { fW[i] = fP[i] > 0 ? 2 * fA[i] / fP[i] : Infinity; sliver[i] = fW[i] < thin && fA[i] < small ? 1 : 0; }
    var nSliver = 0;
    for (i = 0; i < nE; i++) {
      if (eKind[i] !== 2) continue;
      var g0s = faceOf[eT0[i]], g1s = eT1[i] >= 0 ? faceOf[eT1[i]] : g0s;
      if (sliver[g0s] || sliver[g1s]) { eKind[i] = eN[i] === 2 ? 0 : 1; nSliver++; }      // drawn only where it is a silhouette
    }

    // ---- corner normals: smooth inside a face, crisp across faces
    var cn = new Float32Array(nC * 3);
    for (t = 0; t < nT; t++) {
      var fx = tn[t * 3], fy = tn[t * 3 + 1], fz = tn[t * 3 + 2];
      for (k = 0; k < 3; k++) {
        var sx = 0, sy = 0, sz = 0, v = cv[t * 3 + k];
        if (flatOf[t]) { sx = fx; sy = fy; sz = fz; }
        else for (j = vCount[v]; j < vCount[v + 1]; j++) {
          var s = vTri[j];
          if (faceOf[s] !== faceOf[t]) continue;
          var dd = tn[s * 3] * fx + tn[s * 3 + 1] * fy + tn[s * 3 + 2] * fz;
          if (dd < COS_CREASE) continue;
          var w = ta[s] + 1e-9; sx += tn[s * 3] * w; sy += tn[s * 3 + 1] * w; sz += tn[s * 3 + 2] * w;
        }
        var sl = Math.hypot(sx, sy, sz);
        if (sl < 1e-12) { sx = fx; sy = fy; sz = fz; sl = 1; }
        var co = (t * 3 + k) * 3; cn[co] = sx / sl; cn[co + 1] = sy / sl; cn[co + 2] = sz / sl;
      }
    }

    // A sheet of no thickness (the same three corners twice, facing both ways) is no steel: it is not drawn.
    var twins = new Map(), hidden = new Uint8Array(nT);
    for (t = 0; t < nT; t++) {
      var c0 = cv[t * 3], c1 = cv[t * 3 + 1], c2 = cv[t * 3 + 2], sorted = [c0, c1, c2].sort(function (x, y) { return x - y; }), tk = sorted.join(',');
      var other2 = twins.get(tk);
      if (other2 !== undefined && !hidden[other2]) { hidden[t] = hidden[other2] = 1; twins.delete(tk); } else twins.set(tk, t);
    }

    // ---- buffers for drawing
    var surf = new Float32Array(nC * 6);
    for (i = 0; i < nC; i++) {
      var hv = hidden[(i / 3) | 0] ? (i - (i % 3)) * 3 : i * 3;      // a hidden triangle collapses onto its first corner
      surf[i * 6] = tri[hv]; surf[i * 6 + 1] = tri[hv + 1]; surf[i * 6 + 2] = tri[hv + 2];
      surf[i * 6 + 3] = cn[i * 3]; surf[i * 6 + 4] = cn[i * 3 + 1]; surf[i * 6 + 5] = cn[i * 3 + 2];
    }
    var edges = new Float32Array(nE * 13);
    for (i = 0; i < nE; i++) {
      var p0 = vFirst[eA[i]] * 3, p1 = vFirst[eB[i]] * 3, eo = i * 13;
      edges[eo] = tri[p0]; edges[eo + 1] = tri[p0 + 1]; edges[eo + 2] = tri[p0 + 2];
      edges[eo + 3] = tri[p1]; edges[eo + 4] = tri[p1 + 1]; edges[eo + 5] = tri[p1 + 2];
      var n0 = eT0[i] * 3, n1 = (eT1[i] >= 0 ? eT1[i] : eT0[i]) * 3;
      edges[eo + 6] = tn[n0]; edges[eo + 7] = tn[n0 + 1]; edges[eo + 8] = tn[n0 + 2];
      edges[eo + 9] = tn[n1]; edges[eo + 10] = tn[n1 + 1]; edges[eo + 11] = tn[n1 + 2];
      edges[eo + 12] = eKind[i] === 2 ? 1 : eKind[i] === 1 ? 0.5 : 0;
    }

    var mesh = {
      tri: tri, nT: nT, lo: lo, hi: hi, diag: diag, volume: Math.abs(volume),
      triNormal: tn, triArea: ta, faceOf: faceOf, nFaces: nF, surf: surf, edges: edges, nE: nE, faceWidth: fW, slivers: nSliver
    };

    /* Every place the ray o + t*d goes through the surface, nearest first. */
    mesh.hits = function (o, d) {
      var out = [];
      // box test first
      var tmin = -Infinity, tmax = Infinity;
      for (var a = 0; a < 3; a++) {
        if (Math.abs(d[a]) < 1e-12) { if (o[a] < lo[a] - 1e-6 || o[a] > hi[a] + 1e-6) return out; continue; }
        var x0 = (lo[a] - 1e-6 - o[a]) / d[a], x1 = (hi[a] + 1e-6 - o[a]) / d[a];
        if (x0 > x1) { var tmp = x0; x0 = x1; x1 = tmp; }
        if (x0 > tmin) tmin = x0; if (x1 < tmax) tmax = x1;
        if (tmin > tmax) return out;
      }
      var ox = o[0], oy = o[1], oz = o[2], dx = d[0], dy = d[1], dz = d[2];
      for (var t = 0, p = 0; t < nT; t++, p += 9) {
        var ax = tri[p], ay = tri[p + 1], az = tri[p + 2];
        var e1x = tri[p + 3] - ax, e1y = tri[p + 4] - ay, e1z = tri[p + 5] - az;
        var e2x = tri[p + 6] - ax, e2y = tri[p + 7] - ay, e2z = tri[p + 8] - az;
        var px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
        var det = e1x * px + e1y * py + e1z * pz;
        if (det > -1e-14 && det < 1e-14) continue;
        var inv = 1 / det, sx = ox - ax, sy = oy - ay, sz = oz - az;
        var u = (sx * px + sy * py + sz * pz) * inv; if (u < 0 || u > 1) continue;
        var qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
        var v = (dx * qx + dy * qy + dz * qz) * inv; if (v < 0 || u + v > 1) continue;
        var tt = (e2x * qx + e2y * qy + e2z * qz) * inv;
        out.push({ t: tt, tri: t });
      }
      out.sort(function (a, b) { return a.t - b.t; });
      return out;
    };

    /* The triangle nearest a point, for when an outside agent points at a face. */
    mesh.nearestTri = function (p, n) {
      var best = -1, bd = Infinity;
      for (var t = 0, o = 0; t < nT; t++, o += 9) {
        var cx = (tri[o] + tri[o + 3] + tri[o + 6]) / 3 - p[0], cy = (tri[o + 1] + tri[o + 4] + tri[o + 7]) / 3 - p[1], cz = (tri[o + 2] + tri[o + 5] + tri[o + 8]) / 3 - p[2];
        var d2 = cx * cx + cy * cy + cz * cz;
        if (n) { var al = tn[t * 3] * n[0] + tn[t * 3 + 1] * n[1] + tn[t * 3 + 2] * n[2]; d2 *= 1.5 - 0.5 * al; if (al < 0) d2 += diag * diag; }
        if (d2 < bd) { bd = d2; best = t; }
      }
      return best;
    };
    return mesh;
  };
})();
