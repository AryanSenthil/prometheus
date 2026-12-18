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

    // A sliver with no area has no direction of its own: borrow its neighbour's.
    // Hair-thin triangles count too: they would draw a false edge across a flat face.
    var tiny = diag * diag * 1e-12, sliver = new Uint8Array(nT);
    for (t = 0; t < nT; t++) {
      var o2 = t * 9, L2 = 0;
      for (k = 0; k < 3; k++) {
        var ka = o2 + k * 3, kb = o2 + ((k + 1) % 3) * 3;
        var ll = Math.pow(tri[ka] - tri[kb], 2) + Math.pow(tri[ka + 1] - tri[kb + 1], 2) + Math.pow(tri[ka + 2] - tri[kb + 2], 2);
        if (ll > L2) L2 = ll;
      }
      if (ta[t] <= tiny || ta[t] < 0.004 * L2) sliver[t] = 1;
    }
    for (var pass = 0; pass < 3; pass++) for (t = 0; t < nT; t++) {
      if (!sliver[t]) continue;
      var best = -1, bestA = 0;
      for (k = 0; k < 3; k++) {
        id = te[t * 3 + k]; if (id < 0 || eN[id] !== 2) continue;
        var other = eT0[id] === t ? eT1[id] : eT0[id];
        if (!sliver[other] && ta[other] > bestA) { bestA = ta[other]; best = other; }
      }
      if (best >= 0) { tn[t * 3] = tn[best * 3]; tn[t * 3 + 1] = tn[best * 3 + 1]; tn[t * 3 + 2] = tn[best * 3 + 2]; }
    }

    // ---- edge kind: 2 = sharp, 0 = lies inside a smooth or flat surface
    var eDot = new Float32Array(nE), eKind = new Uint8Array(nE);
    for (i = 0; i < nE; i++) {
      if (eN[i] !== 2) { eDot[i] = -1; eKind[i] = 2; continue; }
      var t0 = eT0[i] * 3, t1 = eT1[i] * 3;
      var d = tn[t0] * tn[t1] + tn[t0 + 1] * tn[t1 + 1] + tn[t0 + 2] * tn[t1 + 2];
      eDot[i] = d; eKind[i] = d < COS_CREASE ? 2 : 0;
    }

    // A crack in the mesh (a T-junction: one long side facing several short ones) is no edge
    // of the part. Open sides that lie along each other and face the same way are hidden.
    var open = [];
    for (i = 0; i < nE; i++) if (eN[i] === 1) open.push(i);
    if (open.length > 0 && open.length * nE < 4e7) {
      var tolD = diag * 2.5e-4;
      for (var oi = 0; oi < open.length; oi++) {
        var ea = open[oi];
        var A0 = vFirst[eA[ea]] * 3, A1 = vFirst[eB[ea]] * 3;
        var ax0 = tri[A0], ay0 = tri[A0 + 1], az0 = tri[A0 + 2], adx = tri[A1] - ax0, ady = tri[A1 + 1] - ay0, adz = tri[A1 + 2] - az0;
        var aL = Math.hypot(adx, ady, adz); if (aL < 1e-9) continue;
        adx /= aL; ady /= aL; adz /= aL;
        for (var eb = 0; eb < nE; eb++) {
          if (eb === ea) continue;
          var B0 = vFirst[eA[eb]] * 3, B1 = vFirst[eB[eb]] * 3, hit = true;
          for (k = 0; k < 2 && hit; k++) {      // both ends of the other side lie on this line, within its length
            var bp = k ? B1 : B0, px2 = tri[bp] - ax0, py2 = tri[bp + 1] - ay0, pz2 = tri[bp + 2] - az0;
            var al = px2 * adx + py2 * ady + pz2 * adz;
            var cx2 = px2 - adx * al, cy2 = py2 - ady * al, cz2 = pz2 - adz * al;
            if (Math.hypot(cx2, cy2, cz2) > tolD || al < -tolD || al > aL + tolD) hit = false;
          }
          if (!hit) continue;
          var na = eT0[ea] * 3, nb = eT0[eb] * 3;
          if (tn[na] * tn[nb] + tn[na + 1] * tn[nb + 1] + tn[na + 2] * tn[nb + 2] > COS_CREASE) { eKind[ea] = 0; if (eN[eb] === 1) eKind[eb] = 0; }
        }
      }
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

    // ---- corner normals: smooth inside a face, crisp across faces
    var vCount = new Int32Array(nV + 1);
    for (i = 0; i < nC; i++) vCount[cv[i] + 1]++;
    for (i = 0; i < nV; i++) vCount[i + 1] += vCount[i];
    var vFill = vCount.slice(0, nV), vTri = new Int32Array(nC);
    for (i = 0; i < nC; i++) vTri[vFill[cv[i]]++] = (i / 3) | 0;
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

    // ---- buffers for drawing
    var surf = new Float32Array(nC * 6);
    for (i = 0; i < nC; i++) {
      surf[i * 6] = tri[i * 3]; surf[i * 6 + 1] = tri[i * 3 + 1]; surf[i * 6 + 2] = tri[i * 3 + 2];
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
      triNormal: tn, triArea: ta, faceOf: faceOf, nFaces: nF, surf: surf, edges: edges, nE: nE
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
