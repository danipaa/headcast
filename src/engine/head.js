// GNM head evaluator. Mesh data © Google LLC, Apache-2.0 (github.com/google/GNM).
const T = { f4: Float32Array, u2: Uint16Array, i2: Int16Array, u1: Uint8Array, i1: Int8Array, u4: Uint32Array };

export const JOINTS = ['neck', 'head', 'left_eye', 'right_eye'];
const PARENT = [-1, 0, 1, 1];

export function rodrigues(x, y, z, m = new Float64Array(9)) {
  const a = Math.hypot(x, y, z);
  if (a < 1e-9) { m.set([1, -z, y, z, 1, -x, -y, x, 1]); return m; }
  const c = Math.cos(a), s = Math.sin(a), k = 1 - c; x /= a; y /= a; z /= a;
  m[0] = c + x * x * k; m[1] = x * y * k - z * s; m[2] = x * z * k + y * s;
  m[3] = y * x * k + z * s; m[4] = c + y * y * k; m[5] = y * z * k - x * s;
  m[6] = z * x * k - y * s; m[7] = z * y * k + x * s; m[8] = c + z * z * k;
  return m;
}
export const mul3 = (a, b) => {
  const o = new Float64Array(9);
  for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) o[i * 3 + j] = a[i * 3] * b[j] + a[i * 3 + 1] * b[3 + j] + a[i * 3 + 2] * b[6 + j];
  return o;
};
export function matToAxis(m) {
  const c = Math.max(-1, Math.min(1, (m[0] + m[4] + m[8] - 1) / 2)), a = Math.acos(c);
  if (a < 1e-6) return [0, 0, 0];
  const s = a / (2 * Math.sin(a));
  return [(m[7] - m[5]) * s, (m[2] - m[6]) * s, (m[3] - m[1]) * s];
}

/** What real heads look like in these numbers: their average, how the numbers vary together, and a pool of plausible people. See tools/prep_people.py. */
async function loadPeople() {
  const [j, b] = await Promise.all([fetch('/figure/people.json').then(r => r.json()), fetch('/figure/people.bin').then(r => r.arrayBuffer())]), n = j.n, mu = new Float32Array(b, 0, n), sc = new Float32Array(b, n * 4, n), T = n * (n + 1) / 2, tri = new Int16Array(b, n * 8, T), raw = new Int16Array(b, n * 8 + T * 2, j.pool * n), P = new Float64Array(n * n); for (let i = 0, k = 0; i < n; i++) for (let c = 0; c <= i; c++, k++) P[i * n + c] = P[c * n + i] = tri[k] * j.ps;
  const get = i => Float32Array.from({ length: n }, (_, k) => raw[i * n + k] * sc[k]);
  /** A new person: two or three neighbours from one group blended, with their own differences kept lively. */
  const fresh = (g = Math.random() * j.groups.length | 0) => { const a = get(g * j.per + (Math.random() * j.per | 0)), c = get(g * j.per + (Math.random() * j.per | 0)), t = .2 + Math.random() * .3, k = 1.12 / Math.hypot(1 - t, t); return { id: a.map((x, i) => mu[i] + ((x - mu[i]) * (1 - t) + (c[i] - mu[i]) * t) * (.55 + .45 * k)), group: j.groups[g] }; };
  return { n, mu, P, get, fresh, groups: j.groups, far: id => { let s = 0; for (let i = 0; i < n; i++) for (let c = 0; c < n; c++) s += (id[i] - mu[i]) * P[i * n + c] * (id[c] - mu[c]); return Math.sqrt(s / n); } };
}
export class HeadModel {
  constructor(meta, buffer) {
    Object.assign(this, { nV: meta.nV, groups: meta.groups, exprNames: meta.expr, identNames: meta.ident, regionNames: meta.regions });
    for (const [k, a] of Object.entries(meta.arrays)) this[k] = new T[a.t](buffer, a.o, a.n);
    this.nE = meta.expr.length; this.nI = meta.ident.length;
    this.exprIndex = Object.fromEntries(meta.expr.map((n, i) => [n, i]));
    this.nR = this.rv.length;
    if (this.fIdx) { const at = new Int32Array(this.nV).fill(-1); this.fIdx.forEach((v, i) => (at[v] = i)); this.fine = { n: this.fScale.length, nv: this.fIdx.length, at, scale: this.fScale, basis: this.fDel }; }
    this.region = (n) => { const i = meta.regions.indexOf(n); return this.regions.subarray(i * this.nV, (i + 1) * this.nV); };
    // triangles over render vertices, plus triangle->quad material groups
    const nQ = this.quads.length / 4, t = new Uint16Array(nQ * 6), tv = new Uint16Array(nQ * 6);
    for (let i = 0; i < nQ; i++) for (const [src, dst] of [[this.quads, t], [this.vquads, tv]]) {
      const a = src[i * 4], b = src[i * 4 + 1], c = src[i * 4 + 2], d = src[i * 4 + 3];
      dst.set([a, b, c, a, c, d], i * 6);
    }
    this.tris = t; this.vtris = tv;
    const seen = new Set(), e = [];
    for (let i = 0; i < nQ; i++) for (let k = 0; k < 4; k++) {
      let a = this.vquads[i * 4 + k], b = this.vquads[i * 4 + (k + 1) % 4]; if (a > b) [a, b] = [b, a];
      const h = a * 65536 + b; if (!seen.has(h)) { seen.add(h); e.push(a, b); }
    }
    this.edges = new Uint16Array(e);
  }
  static async load(base = '/data/', tell) {
    const big = async u => { const r = await fetch(u), all = 10470863; if (!r.ok) throw new Error('head ' + r.status); if (!r.body || !tell) return r.arrayBuffer(); const o = new Uint8Array(all), q = r.body.getReader(); let n = 0; for (;;) { const { done, value } = await q.read(); if (done) break; if (n + value.length > all) throw new Error('head size'); o.set(value, n); n += value.length; tell(n / all); } if (n !== all) throw new Error('head size'); return o.buffer; };
    const [m, b, ao] = await Promise.all([fetch(base + 'head.json?v=2').then(r => r.json()), big(base + 'head.bin?v=2').catch(() => fetch(base + 'head.bin?v=2').then(r => r.arrayBuffer())), fetch('/head_ao.bin?v=1').then(r => r.arrayBuffer())]);
    const h = new HeadModel(m, b); h.ao = new Uint8Array(ao); try { h.people = await loadPeople(); } catch { } try { h.features = await fetch('/figure/features.json').then(r => r.json()); } catch { h.features = {}; } return h;
  }
  /** Neutral shape for identity coefficients; optional per-vertex sculpt offsets. */
  neutral(id, sculpt, out = new Float32Array(this.nV * 3)) {
    out.set(this.base); const n = this.nV * 3;
    if (id) for (let k = 0; k < this.nI; k++) {
      const c = id[k] * this.iScale[k]; if (!c) continue; const o = k * n;
      for (let i = 0; i < n; i++) out[i] += c * this.iDel[o + i];
    }
    if (sculpt) for (let i = 0; i < n; i++) out[i] += sculpt[i];
    return out;
  }
  jointsFor(id) {
    const j = Float64Array.from(this.joints);
    if (id) for (let k = 0; k < this.nI; k++) if (id[k]) for (let i = 0; i < 12; i++) j[i] += id[k] * this.iJoint[k * 12 + i];
    return j;
  }
  addExpr(v, w) {
    for (let k = 0; k < this.nE; k++) {
      const c = w[k] * this.eScale[k]; if (!c) continue;
      for (let i = this.eOff[k], e = this.eOff[k + 1]; i < e; i++) {
        const q = this.eIdx[i] * 3; v[q] += c * this.eDel[i * 3]; v[q + 1] += c * this.eDel[i * 3 + 1]; v[q + 2] += c * this.eDel[i * 3 + 2];
      }
    }
    return v;
  }
  /** Fine expression detail beyond the 68 named shapes. */
  addFine(v, d) {
    const F = this.fine; if (!F || !d) return v;
    for (let k = 0; k < F.n; k++) { const c = d[k] * F.scale[k]; if (Math.abs(c) * 127 < 4e-5) continue; for (let i = 0, o = k * F.nv * 3; i < F.nv; i++, o += 3) { const q = this.fIdx[i] * 3; v[q] += c * F.basis[o]; v[q + 1] += c * F.basis[o + 1]; v[q + 2] += c * F.basis[o + 2]; } }
    return v;
  }
  /** World matrices per joint as {R, t} applied to bind-pose points. */
  pose(joints, rot, trans) {
    const G = [];
    for (let j = 0; j < 4; j++) {
      const L = rodrigues(rot[j * 3], rot[j * 3 + 1], rot[j * 3 + 2]), p = PARENT[j];
      const x = joints[j * 3], y = joints[j * 3 + 1], z = joints[j * 3 + 2];
      if (p < 0) { G.push({ R: L, o: [x + trans[0], y + trans[1], z + trans[2]] }); continue; }
      const P = G[p], dx = x - joints[p * 3], dy = y - joints[p * 3 + 1], dz = z - joints[p * 3 + 2], R = P.R;
      G.push({ R: mul3(R, L), o: [P.o[0] + R[0] * dx + R[1] * dy + R[2] * dz, P.o[1] + R[3] * dx + R[4] * dy + R[5] * dz, P.o[2] + R[6] * dx + R[7] * dy + R[8] * dz] });
    }
    return G.map((g, j) => {
      const x = joints[j * 3], y = joints[j * 3 + 1], z = joints[j * 3 + 2], R = g.R;
      return { R, o: g.o, t: [g.o[0] - (R[0] * x + R[1] * y + R[2] * z), g.o[1] - (R[3] * x + R[4] * y + R[5] * z), g.o[2] - (R[6] * x + R[7] * y + R[8] * z)] };
    });
  }
  skinTo(v, G, out) {
    const M = new Float64Array(12), s = this.skin;
    for (let i = 0; i < this.nV; i++) {
      M.fill(0);
      for (let j = 0; j < 4; j++) {
        const w = s[i * 4 + j] / 255; if (!w) continue; const { R, t } = G[j];
        for (let r = 0; r < 3; r++) { M[r * 4] += w * R[r * 3]; M[r * 4 + 1] += w * R[r * 3 + 1]; M[r * 4 + 2] += w * R[r * 3 + 2]; M[r * 4 + 3] += w * t[r]; }
      }
      const x = v[i * 3], y = v[i * 3 + 1], z = v[i * 3 + 2];
      out[i * 3] = M[0] * x + M[1] * y + M[2] * z + M[3]; out[i * 3 + 1] = M[4] * x + M[5] * y + M[6] * z + M[7]; out[i * 3 + 2] = M[8] * x + M[9] * y + M[10] * z + M[11];
    }
    return out;
  }
  normals(v, out = new Float32Array(this.nV * 3)) {
    out.fill(0); const t = this.vtris;
    for (let i = 0; i < t.length; i += 3) {
      const a = t[i] * 3, b = t[i + 1] * 3, c = t[i + 2] * 3;
      const ux = v[b] - v[a], uy = v[b + 1] - v[a + 1], uz = v[b + 2] - v[a + 2], wx = v[c] - v[a], wy = v[c + 1] - v[a + 1], wz = v[c + 2] - v[a + 2];
      const x = uy * wz - uz * wy, y = uz * wx - ux * wz, z = ux * wy - uy * wx;
      out[a] += x; out[a + 1] += y; out[a + 2] += z; out[b] += x; out[b + 1] += y; out[b + 2] += z; out[c] += x; out[c + 1] += y; out[c + 2] += z;
    }
    for (let i = 0; i < out.length; i += 3) { const l = Math.hypot(out[i], out[i + 1], out[i + 2]) || 1; out[i] /= l; out[i + 1] /= l; out[i + 2] /= l; }
    return out;
  }
}
