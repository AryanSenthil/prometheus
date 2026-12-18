/* Prometheus window (engineering look) - mesh preparation.
   Reads a binary STL and works out what the renderer and the pointer need:
   real edges (not triangle lines), smooth shading, faces you can click, and ray hits. */
'use strict';
(function (root) {
  const CREASE_COS = Math.cos(24 * Math.PI / 180);   // sharper than this between two triangles is a real edge
  const FLAT_COS = Math.cos(0.5 * Math.PI / 180);    // flatter than this is the same plane

  function parseSTL(buffer) {
    if (buffer.byteLength < 84) throw new Error('not a binary STL');
    const view = new DataView(buffer);
    const count = view.getUint32(80, true);
    if (buffer.byteLength !== 84 + 50 * count) throw new Error('not a binary STL');
    const pos = new Float32Array(count * 9);
    let o = 96;
    for (let i = 0; i < count; i++, o += 50) {
      for (let k = 0; k < 9; k++) pos[i * 9 + k] = view.getFloat32(o + k * 4, true) + 0; // "+ 0" turns -0 into 0
    }
    return pos;
  }

  function find(parent, i) {
    while (parent[i] !== i) { parent[i] = parent[parent[i]]; i = parent[i]; }
    return i;
  }

  /* raw: Float32Array, nine numbers per triangle. */
  function build(raw) {
    const rawCount = raw.length / 9;

    // 1. Join corners that sit on exactly the same point.
    const bits = new Uint32Array(raw.buffer, raw.byteOffset, raw.length);
    const seen = new Map();
    const vertIndex = new Int32Array(rawCount * 3);
    let nv = 0;
    for (let i = 0; i < rawCount * 3; i++) {
      const key = bits[i * 3] + '_' + bits[i * 3 + 1] + '_' + bits[i * 3 + 2];
      let id = seen.get(key);
      if (id === undefined) { id = nv++; seen.set(key, id); }
      vertIndex[i] = id;
    }

    // 2. Keep triangles that have a real area.
    const keep = [];
    for (let t = 0; t < rawCount; t++) {
      const a = vertIndex[t * 3], b = vertIndex[t * 3 + 1], c = vertIndex[t * 3 + 2];
      if (a === b || b === c || a === c) continue;
      const p = t * 9;
      const ux = raw[p + 3] - raw[p], uy = raw[p + 4] - raw[p + 1], uz = raw[p + 5] - raw[p + 2];
      const vx = raw[p + 6] - raw[p], vy = raw[p + 7] - raw[p + 1], vz = raw[p + 8] - raw[p + 2];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      const twice = Math.hypot(nx, ny, nz);
      const longest = Math.max(Math.hypot(ux, uy, uz), Math.hypot(vx, vy, vz), Math.hypot(vx - ux, vy - uy, vz - uz));
      if (twice < 1e-7 * longest * longest || twice < 1e-12) continue;
      keep.push(t);
    }
    const n = keep.length;
    const pos = new Float32Array(n * 9);
    const tri = new Int32Array(n * 3);
    const fn = new Float32Array(n * 3);
    const area = new Float32Array(n);
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    let volume = 0, cx = 0, cy = 0, cz = 0;
    for (let i = 0; i < n; i++) {
      const t = keep[i], p = t * 9, q = i * 9;
      for (let k = 0; k < 9; k++) {
        const value = raw[p + k];
        pos[q + k] = value;
        const axis = k % 3;
        if (value < lo[axis]) lo[axis] = value;
        if (value > hi[axis]) hi[axis] = value;
      }
      tri[i * 3] = vertIndex[t * 3]; tri[i * 3 + 1] = vertIndex[t * 3 + 1]; tri[i * 3 + 2] = vertIndex[t * 3 + 2];
      const ux = pos[q + 3] - pos[q], uy = pos[q + 4] - pos[q + 1], uz = pos[q + 5] - pos[q + 2];
      const vx = pos[q + 6] - pos[q], vy = pos[q + 7] - pos[q + 1], vz = pos[q + 8] - pos[q + 2];
      const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      const twice = Math.hypot(nx, ny, nz);
      fn[i * 3] = nx / twice; fn[i * 3 + 1] = ny / twice; fn[i * 3 + 2] = nz / twice;
      area[i] = twice / 2;
      // signed volume and centre of mass, from tetrahedra to the origin
      const v6 = pos[q] * (pos[q + 4] * pos[q + 8] - pos[q + 5] * pos[q + 7])
               - pos[q + 1] * (pos[q + 3] * pos[q + 8] - pos[q + 5] * pos[q + 6])
               + pos[q + 2] * (pos[q + 3] * pos[q + 7] - pos[q + 4] * pos[q + 6]);
      volume += v6 / 6;
      cx += v6 * (pos[q] + pos[q + 3] + pos[q + 6]) / 24;
      cy += v6 * (pos[q + 1] + pos[q + 4] + pos[q + 7]) / 24;
      cz += v6 * (pos[q + 2] + pos[q + 5] + pos[q + 8]) / 24;
    }
    const box = { min: lo, max: hi };
    const boxCentre = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
    let centre = Math.abs(volume) > 1e-9 ? [cx / volume, cy / volume, cz / volume] : boxCentre;
    for (let k = 0; k < 3; k++) if (!(centre[k] >= lo[k] && centre[k] <= hi[k])) centre = boxCentre;

    // 3. Which triangles meet along each edge.
    const edgeOf = new Map();
    const eA = [], eB = [], eV0 = [], eV1 = [], eCount = [];
    for (let t = 0; t < n; t++) {
      for (let k = 0; k < 3; k++) {
        const a = tri[t * 3 + k], b = tri[t * 3 + (k + 1) % 3];
        const key = a < b ? a * nv + b : b * nv + a;
        let e = edgeOf.get(key);
        if (e === undefined) {
          e = eA.length; edgeOf.set(key, e);
          eA.push(t); eB.push(-1); eV0.push(t * 3 + k); eV1.push(t * 3 + (k + 1) % 3); eCount.push(1);
        } else {
          if (eCount[e] === 1) eB[e] = t;
          eCount[e]++;
        }
      }
    }
    const ne = eA.length;
    const eCos = new Float32Array(ne), eLen = new Float32Array(ne);
    for (let e = 0; e < ne; e++) {
      const a = eV0[e] * 3, b = eV1[e] * 3;
      eLen[e] = Math.hypot(pos[a] - pos[b], pos[a + 1] - pos[b + 1], pos[a + 2] - pos[b + 2]);
      if (eCount[e] !== 2) { eCos[e] = -2; continue; }
      const s = eA[e] * 3, u = eB[e] * 3;
      eCos[e] = fn[s] * fn[u] + fn[s + 1] * fn[u + 1] + fn[s + 2] * fn[u + 2];
    }

    // 4. Faces. First the patches that lie in one plane.
    const flatOf = new Int32Array(n);
    for (let t = 0; t < n; t++) flatOf[t] = t;
    for (let e = 0; e < ne; e++) {
      if (eCos[e] > FLAT_COS) {
        const a = find(flatOf, eA[e]), b = find(flatOf, eB[e]);
        if (a !== b) flatOf[a] = b;
      }
    }
    const patchArea = new Float64Array(n), patchRim = new Float64Array(n);
    for (let t = 0; t < n; t++) patchArea[find(flatOf, t)] += area[t];
    for (let e = 0; e < ne; e++) {
      const a = find(flatOf, eA[e]);
      const b = eB[e] >= 0 && eCount[e] === 2 ? find(flatOf, eB[e]) : -1;
      if (a === b) continue;
      patchRim[a] += eLen[e];
      if (b >= 0) patchRim[b] += eLen[e];
    }
    // A plane patch is a face of its own when it is clearly wider than the curved strips it blends into.
    // The strips of a cylinder are each flat too, but no wider than their neighbours, so they stay together.
    const softLen = new Float64Array(n), softWidth = new Float64Array(n);
    const widthOf = (p) => patchRim[p] > 0 ? 2 * patchArea[p] / patchRim[p] : 0;
    for (let e = 0; e < ne; e++) {
      if (eCount[e] !== 2 || eCos[e] < CREASE_COS || eCos[e] > FLAT_COS) continue;
      const a = find(flatOf, eA[e]), b = find(flatOf, eB[e]);
      if (a === b) continue;
      softLen[a] += eLen[e]; softWidth[a] += eLen[e] * widthOf(b);
      softLen[b] += eLen[e]; softWidth[b] += eLen[e] * widthOf(a);
    }
    const isFlat = new Uint8Array(n);
    for (let p = 0; p < n; p++) {
      if (flatOf[p] !== p) continue;
      isFlat[p] = softLen[p] === 0 || widthOf(p) > 2.5 * softWidth[p] / softLen[p] ? 1 : 0;
    }
    // Then the curved patches: strips joined across soft edges.
    const faceOf = new Int32Array(n);
    for (let t = 0; t < n; t++) faceOf[t] = find(flatOf, t);
    for (let e = 0; e < ne; e++) {
      if (eCount[e] !== 2 || eCos[e] < CREASE_COS || eCos[e] > FLAT_COS) continue;
      const a = find(faceOf, eA[e]), b = find(faceOf, eB[e]);
      if (a === b || isFlat[find(flatOf, eA[e])] || isFlat[find(flatOf, eB[e])]) continue;
      faceOf[a] = b;
    }
    const face = new Int32Array(n);
    const faceId = new Map();
    const faces = [];
    const triFlat = new Uint8Array(n);
    for (let t = 0; t < n; t++) {
      const r = find(faceOf, t);
      let id = faceId.get(r);
      if (id === undefined) {
        id = faces.length; faceId.set(r, id);
        faces.push({ area: 0, normal: [0, 0, 0], flat: !!isFlat[find(flatOf, t)], triangles: 0 });
      }
      face[t] = id;
      triFlat[t] = isFlat[find(flatOf, t)];
      const f = faces[id];
      f.area += area[t]; f.triangles++;
      f.normal[0] += fn[t * 3] * area[t]; f.normal[1] += fn[t * 3 + 1] * area[t]; f.normal[2] += fn[t * 3 + 2] * area[t];
    }
    for (const f of faces) {
      const l = Math.hypot(f.normal[0], f.normal[1], f.normal[2]) || 1;
      f.normal = [f.normal[0] / l, f.normal[1] / l, f.normal[2] / l];
    }

    // 5. Shading normals: flat faces stay flat, curved ones are smoothed across soft edges.
    const start = new Int32Array(nv + 1);
    for (let i = 0; i < n * 3; i++) start[tri[i] + 1]++;
    for (let v = 0; v < nv; v++) start[v + 1] += start[v];
    const fill = start.slice(0, nv), around = new Int32Array(n * 3);
    for (let i = 0; i < n * 3; i++) around[fill[tri[i]]++] = i;       // corner indices around each vertex
    const angle = new Float32Array(n * 3);
    for (let t = 0; t < n; t++) {
      for (let k = 0; k < 3; k++) {
        const a = (t * 3 + k) * 3, b = (t * 3 + (k + 1) % 3) * 3, c = (t * 3 + (k + 2) % 3) * 3;
        const ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2];
        const vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
        const d = (ux * vx + uy * vy + uz * vz) / ((Math.hypot(ux, uy, uz) * Math.hypot(vx, vy, vz)) || 1);
        angle[t * 3 + k] = Math.acos(Math.max(-1, Math.min(1, d)));
      }
    }
    const norm = new Float32Array(n * 9);
    for (let t = 0; t < n; t++) {
      const tx = fn[t * 3], ty = fn[t * 3 + 1], tz = fn[t * 3 + 2];
      for (let k = 0; k < 3; k++) {
        let sx = tx, sy = ty, sz = tz;
        if (!triFlat[t]) {
          sx = sy = sz = 0;
          const v = tri[t * 3 + k];
          for (let j = start[v]; j < start[v + 1]; j++) {
            const corner = around[j], s = (corner / 3) | 0;
            const d = fn[s * 3] * tx + fn[s * 3 + 1] * ty + fn[s * 3 + 2] * tz;
            if (d < CREASE_COS) continue;
            const w = angle[corner];
            sx += fn[s * 3] * w; sy += fn[s * 3 + 1] * w; sz += fn[s * 3 + 2] * w;
          }
          const l = Math.hypot(sx, sy, sz);
          if (l > 1e-9) { sx /= l; sy /= l; sz /= l; } else { sx = tx; sy = ty; sz = tz; }
        }
        const o = (t * 3 + k) * 3;
        norm[o] = sx; norm[o + 1] = sy; norm[o + 2] = sz;
      }
    }

    // 6. Edge list for the renderer: two ends, the two face directions, and what kind of edge it is.
    //    2 = real edge, 1 = where a flat face blends into a curved one, 0 = inside a curved face (drawn only as outline).
    const edgeRows = [];
    for (let e = 0; e < ne; e++) {
      if (eCount[e] !== 2) continue;
      const kind = eCos[e] < CREASE_COS ? 2 : (face[eA[e]] !== face[eB[e]] ? 1 : 0);
      if (kind === 0 && eCos[e] > FLAT_COS) continue;                  // inside one plane: can never be an outline
      const a = eV0[e] * 3, b = eV1[e] * 3, s = eA[e] * 3, u = eB[e] * 3;
      edgeRows.push(pos[a], pos[a + 1], pos[a + 2], pos[b], pos[b + 1], pos[b + 2],
        fn[s], fn[s + 1], fn[s + 2], fn[u], fn[u + 1], fn[u + 2], kind);
    }

    return {
      count: n, pos, norm, fn, face, faces, box, centre, volume: Math.abs(volume),
      edges: new Float32Array(edgeRows), edgeCount: edgeRows.length / 13,
    };
  }

  /* Nearest hit of a ray with a mesh, for t in (tMin, tMax). Origin and direction are in the mesh's own space. */
  function raycast(mesh, ox, oy, oz, dx, dy, dz, tMin, tMax) {
    const p = mesh.pos, n = mesh.count;
    let best = tMax, hit = -1;
    for (let t = 0; t < n; t++) {
      const q = t * 9;
      const ax = p[q], ay = p[q + 1], az = p[q + 2];
      const e1x = p[q + 3] - ax, e1y = p[q + 4] - ay, e1z = p[q + 5] - az;
      const e2x = p[q + 6] - ax, e2y = p[q + 7] - ay, e2z = p[q + 8] - az;
      const px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
      const det = e1x * px + e1y * py + e1z * pz;
      if (det > -1e-12 && det < 1e-12) continue;
      const inv = 1 / det;
      const sx = ox - ax, sy = oy - ay, sz = oz - az;
      const u = (sx * px + sy * py + sz * pz) * inv;
      if (u < 0 || u > 1) continue;
      const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
      const v = (dx * qx + dy * qy + dz * qz) * inv;
      if (v < 0 || u + v > 1) continue;
      const d = (e2x * qx + e2y * qy + e2z * qz) * inv;
      if (d > tMin && d < best) { best = d; hit = t; }
    }
    return hit < 0 ? null : { t: best, triangle: hit };
  }

  /* Is the point origin + direction * t inside the closed mesh? Counted by how the ray leaves it. */
  function inside(mesh, ox, oy, oz, dx, dy, dz, t) {
    const p = mesh.pos, n = mesh.count;
    let winding = 0;
    for (let i = 0; i < n; i++) {
      const q = i * 9;
      const ax = p[q], ay = p[q + 1], az = p[q + 2];
      const e1x = p[q + 3] - ax, e1y = p[q + 4] - ay, e1z = p[q + 5] - az;
      const e2x = p[q + 6] - ax, e2y = p[q + 7] - ay, e2z = p[q + 8] - az;
      const px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
      const det = e1x * px + e1y * py + e1z * pz;
      if (det > -1e-12 && det < 1e-12) continue;
      const inv = 1 / det;
      const sx = ox - ax, sy = oy - ay, sz = oz - az;
      const u = (sx * px + sy * py + sz * pz) * inv;
      if (u < 0 || u > 1) continue;
      const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
      const v = (dx * qx + dy * qy + dz * qz) * inv;
      if (v < 0 || u + v > 1) continue;
      const d = (e2x * qx + e2y * qy + e2z * qz) * inv;
      if (d > t) winding += det < 0 ? 1 : -1;      // leaving through a face that looks along the ray
    }
    return winding > 0;
  }

  /* Where a plane (unit normal n, offset d, so that n.p = d) cuts the mesh moved by `off`. Appends edge rows. */
  function slice(mesh, off, nx, ny, nz, d, out) {
    const p = mesh.pos, n = mesh.count;
    const shift = d - (off[0] * nx + off[1] * ny + off[2] * nz);
    for (let t = 0; t < n; t++) {
      const q = t * 9;
      const d0 = p[q] * nx + p[q + 1] * ny + p[q + 2] * nz - shift;
      const d1 = p[q + 3] * nx + p[q + 4] * ny + p[q + 5] * nz - shift;
      const d2 = p[q + 6] * nx + p[q + 7] * ny + p[q + 8] * nz - shift;
      const s0 = d0 > 0, s1 = d1 > 0, s2 = d2 > 0;
      if (s0 === s1 && s1 === s2) continue;
      let count = 0;
      const pts = [0, 0, 0, 0, 0, 0];
      const cut = (a, da, b, db) => {
        if (count > 1) return;
        const f = da / (da - db), i = q + a * 3, j = q + b * 3;
        pts[count * 3] = p[i] + (p[j] - p[i]) * f + off[0];
        pts[count * 3 + 1] = p[i + 1] + (p[j + 1] - p[i + 1]) * f + off[1];
        pts[count * 3 + 2] = p[i + 2] + (p[j + 2] - p[i + 2]) * f + off[2];
        count++;
      };
      if (s0 !== s1) cut(0, d0, 1, d1);
      if (s1 !== s2) cut(1, d1, 2, d2);
      if (s2 !== s0) cut(2, d2, 0, d0);
      if (count === 2) out.push(pts[0], pts[1], pts[2], pts[3], pts[4], pts[5], 0, 0, 1, 0, 0, 1, 2);
    }
  }

  root.PMesh = { parseSTL, build, raycast, inside, slice };
})(window);
